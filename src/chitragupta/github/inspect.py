"""Bounded, on-demand reading of public source files for a Learn question about a repository.

Only for questions that ask about the code. The default branch is resolved to one exact commit, its file list
is read once (and kept per commit), at most ``MAX_FILES`` files are chosen deterministically (a path named in
the question first, then path words that match the question, then the project's manifest and entry points),
and each is read at that commit. Every read is stored with its path, commit and blob sha, and only those files
are given to the model and listed with its answer. Nothing is cloned, run or followed beyond these requests.
"""
from __future__ import annotations

import base64
import json
import re

from ..storage import now
from . import store
from .client import GitHubFailure
from .sync import repo_url

MAX_FILES = 3
MAX_FILE_BYTES = 100_000          # larger files are not chosen
MAX_FILE_CHARS = 8_000            # what one file contributes to the model's context
MAX_REQUESTS = 2 + MAX_FILES      # commit, tree, files
CODE_QUESTION = re.compile(
    r"\b(code|source|sources|implement\w*|function\w*|class(?:es)?|method\w*|module\w*|files?|folder|director\w*|"
    r"api|endpoints?|architecture|internals?|algorithm\w*|config\w*|install\w*|setup|depend\w*|tests?|cli|"
    r"commands?|struct\w*|interfaces?|types?|schema|database|how (?:does|do|is|are) .* work|where (?:is|are)|"
    r"entry ?point|main|script\w*|build|package\w*)\b", re.I)
PATHLIKE = re.compile(r"[\w.-]+(?:/[\w.-]+)+|[\w-]+\.[A-Za-z0-9]{1,8}\b")
SOURCE_EXT = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".kt", ".swift", ".rb",
              ".php", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".scala", ".ex", ".exs", ".lua", ".sh", ".zig",
              ".dart", ".vue", ".svelte", ".sql", ".toml", ".yaml", ".yml", ".json", ".md", ".mdx", ".txt", ".cfg",
              ".ini", ".gradle", ".mod"}
MANIFESTS = ("pyproject.toml", "package.json", "cargo.toml", "go.mod", "setup.py", "setup.cfg", "pom.xml",
             "build.gradle", "gemfile", "composer.json", "requirements.txt", "dockerfile", "makefile")
ENTRY_NAMES = ("main", "index", "app", "cli", "server", "__main__", "lib", "mod", "core")
SKIP = re.compile(r"(^|/)(node_modules|vendor|dist|build|\.git|third_party|__pycache__|\.venv)/|"
                  r"(\.min\.(js|css)|\.lock|lock\.json|\.map|\.snap)$|(^|/)(package-lock\.json|yarn\.lock|"
                  r"pnpm-lock\.yaml|poetry\.lock|cargo\.lock|go\.sum)$", re.I)
STOP = {"the", "and", "for", "what", "how", "does", "this", "that", "with", "from", "into", "about", "where", "which",
        "code", "file", "files", "repo", "repository", "project", "work", "works", "used", "use", "explain", "show",
        "tell", "there", "they", "have", "are", "can", "you", "its", "their", "when", "why", "who", "implemented",
        "implementation", "source", "function", "class", "method", "module", "please", "src", "lib", "app"}


def wants_code(question: str) -> bool:
    return bool(CODE_QUESTION.search(question) or PATHLIKE.search(question))


def _ext(path: str) -> str:
    name = path.rsplit("/", 1)[-1].lower()
    return name[name.rfind("."):] if "." in name else ""


def _hit(word: str, parts: set[str]) -> bool:
    """A question word matches a path word exactly, or (both 4+ characters) either contains the other:
    "batching" matches batch.py and "cache" matches kv_cache.py."""
    return any(word == p or (len(word) >= 4 and len(p) >= 4 and (word in p or p in word)) for p in parts)


def choose(paths: list[tuple[str, int]], question: str, limit: int = MAX_FILES) -> list[str]:
    """Deterministic choice of at most ``limit`` readable files for the question."""
    q = question.casefold()
    candidates = [(p, s) for p, s in paths if s <= MAX_FILE_BYTES and not SKIP.search(p)
                  and (_ext(p) in SOURCE_EXT or p.rsplit("/", 1)[-1].lower() in MANIFESTS)]
    chosen: list[str] = []
    # 1. Paths (or file names) the question names: then only those are read.
    named = {m.group(0).strip("./").casefold() for m in PATHLIKE.finditer(question)}
    for path, _ in sorted(candidates, key=lambda c: (c[0].count("/"), c[0])):
        lower = path.casefold()
        if lower in named or lower.rsplit("/", 1)[-1] in named:
            chosen.append(path)
    if chosen:
        return chosen[:limit]
    # 2. Path words that match words of the question.
    words = {w for w in re.findall(r"[a-z0-9_]{3,}", q) if w not in STOP}
    scored = []
    for path, _ in candidates:
        if path in chosen:
            continue
        parts = set(re.findall(r"[a-z0-9]{3,}", path.casefold().replace("_", " ")))
        name_parts = set(re.findall(r"[a-z0-9]{3,}", path.rsplit("/", 1)[-1].casefold().replace("_", " ")))
        score = sum(2 if _hit(w, name_parts) else 1 for w in words if _hit(w, parts))
        if score:
            source_bonus = 1 if _ext(path) not in (".md", ".mdx", ".txt", ".json", ".yaml", ".yml") else 0
            scored.append((-(score * 2 + source_bonus), path.count("/"), path))
    chosen += [p for _, _, p in sorted(scored)]
    # 3. The manifest and shallow entry points.
    fallback = []
    for path, _ in candidates:
        name = path.rsplit("/", 1)[-1].lower()
        stem = name.rsplit(".", 1)[0]
        if name in MANIFESTS and path.count("/") == 0:
            fallback.append((0, path))
        elif stem in ENTRY_NAMES and _ext(path) in SOURCE_EXT - {".md", ".mdx", ".txt", ".json", ".yaml", ".yml"} \
                and path.count("/") <= 2:
            fallback.append((1 + path.count("/"), path))
    chosen += [p for _, p in sorted(fallback) if p not in chosen]
    return list(dict.fromkeys(chosen))[:limit]


def _tree(client, settings_write, owner, item, full_name, commit):
    cached = settings_write(lambda r: r._batch([("SELECT paths_json, truncated FROM github_trees WHERE owner_id=? "
                                                 "AND item_id=? AND commit_sha=?", (owner, item, commit))])[0])
    if cached:
        return [tuple(p) for p in json.loads(cached[0]["paths_json"])]
    data = client.get(repo_url(full_name, f"git/trees/{commit}"), params={"recursive": "1"}).json()
    entries = data.get("tree") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise GitHubFailure("github_error")
    paths = [(e["path"], int(e.get("size") or 0)) for e in entries
             if isinstance(e, dict) and e.get("type") == "blob" and isinstance(e.get("path"), str)
             and 1 <= len(e["path"]) <= 400][:20_000]
    settings_write(lambda r: r._batch([("INSERT INTO github_trees VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                                        (owner, item, commit, json.dumps(paths), int(bool(data.get("truncated"))),
                                         now()))]))
    return paths


def _commit(client, row) -> str:
    """The default branch resolved to one exact commit (one request)."""
    response = client.get(repo_url(row["full_name"], "commits/" + "/".join(
        _segment(p) for p in row["default_branch"].split("/"))), accept="application/vnd.github.sha")
    commit = response.body.decode("ascii", "ignore").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise GitHubFailure("github_error")
    return commit


TEST_PATH = re.compile(r"(^|/)(tests?|tests_\w+|testing|spec|__tests__)/|(^|/)test_[^/]*$|_test\.\w+$|"
                       r"\.(spec|test)\.\w+$", re.I)


def research_choice(paths: list[tuple[str, int]], question: str, full_name: str, limit: int) -> list[str]:
    """``choose`` for Research. The repository's own name (often in the question) is not a topic word: it would
    match half the paths. Test files are kept but ranked after the code and docs they cover."""
    for name in {full_name, *full_name.split("/")}:
        words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
        if words:
            question = re.sub(r"\b" + r"[-_\s/]?".join(map(re.escape, words)) + r"\b", " ", question, flags=re.I)
    ranked = choose(paths, question, limit=len(paths))
    return ([p for p in ranked if not TEST_PATH.search(p)] + [p for p in ranked if TEST_PATH.search(p)])[:limit]


def research_files(client, write, owner: str, item_id: str, question: str, limit: int) -> tuple[str, str, list[str]]:
    """For Research: the repository's name, its current commit and up to ``limit`` files chosen for the question
    (at most two requests: the commit, and the file list unless it is already kept for that commit). Nothing is
    read here; Research proposes these as exact, commit-pinned URLs for the owner to approve."""
    row = write(lambda r: store.repo_row(r, owner, item_id))
    if row is None or not row["default_branch"]:
        return "", "", []
    commit = _commit(client, row)
    paths = _tree(client, write, owner, item_id, row["full_name"], commit)
    return row["full_name"], commit, research_choice(paths, question, row["full_name"], limit)


def inspect(client, write, owner: str, item_id: str, question: str) -> list[dict]:
    """Read (or reuse) the files chosen for ``question``. ``write(action)`` runs ``action(repo)`` in a short
    transaction. Returns file reads: id, path, commit_sha, blob_sha, content, truncated."""
    row = write(lambda r: store.repo_row(r, owner, item_id))
    if row is None or not row["default_branch"] or not wants_code(question):
        return []
    full_name = row["full_name"]
    commit = _commit(client, row)
    paths = _tree(client, write, owner, item_id, full_name, commit)
    reads = []
    for path in choose(paths, question):
        found = write(lambda r: r._batch([("SELECT * FROM github_file_reads WHERE owner_id=? AND item_id=? AND "
                                           "commit_sha=? AND path=?", (owner, item_id, commit, path))])[0])
        if found:
            reads.append(dict(found[0]))
            continue
        data = client.get(repo_url(full_name, "contents/" + "/".join(_segment(p) for p in path.split("/"))),
                          params={"ref": commit}).json()
        if not isinstance(data, dict) or data.get("type") != "file" or data.get("encoding") != "base64":
            continue
        try:
            text = base64.b64decode(data.get("content") or "").decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            continue                          # binary or not UTF-8: not readable as text
        if "\x00" in text:
            continue
        read = {"id": store.new_id(), "path": path, "commit_sha": commit, "blob_sha": str(data.get("sha"))[:64],
                "size": int(data.get("size") or len(text)), "content": text[:MAX_FILE_CHARS],
                "truncated": int(len(text) > MAX_FILE_CHARS), "fetched_at": now()}
        stored = write(lambda r: r._batch([
            ("INSERT INTO github_file_reads VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
             (owner, read["id"], item_id, commit, path, read["blob_sha"], read["size"], read["content"],
              read["truncated"], read["fetched_at"])),
            ("SELECT * FROM github_file_reads WHERE owner_id=? AND item_id=? AND commit_sha=? AND path=?",
             (owner, item_id, commit, path))])[1])
        reads.append(dict(stored[0]))         # the stored row (a concurrent identical read wins)
    return reads


def _segment(part: str) -> str:
    from urllib.parse import quote
    return quote(part, safe="")


def reads_by_id(repo, owner, ids: list[str]) -> list[dict]:
    out = []
    for read_id in ids:
        rows = repo._batch([("SELECT * FROM github_file_reads WHERE owner_id=? AND id=?", (owner, read_id))])[0]
        if rows:
            out.append(dict(rows[0]))
    return out
