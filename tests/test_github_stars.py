"""GitHub Stars: real in-process HTTP over SQLite, the real GitHub client over a scripted api.github.com.

Invented repositories only; outbound sockets stay blocked (LearningDatabaseCase). The embedding model is the
deterministic fake from the library-map tests and Sarvam is the scripted SSE endpoint from the Learn tests, so
sync, README revisions, unstars, organizing, repository Learn and its source references are exercised exactly.
"""
import base64
import hashlib
import time

import httpx

from chitragupta.github import sync as github_sync
from chitragupta.github.client import GitHubClient
from chitragupta.learning.providers import Secret
from chitragupta.library import LibraryRepository
from tests.test_learn import Script, answer
from tests.test_library_map import MapCase

TOKEN = "ghp_invented_token_0123456789abcdef"
COMMIT = "c0ffee" + "0" * 34


def repo(number, name, *, description="", topics=(), pushed="2026-10-01T00:00:00Z", private=False, language="Python"):
    return {"id": 9000 + number, "name": name, "full_name": f"octo/{name}", "owner": {"login": "octo"},
            "html_url": f"https://github.com/octo/{name}", "description": description, "homepage": None,
            "language": language, "topics": list(topics), "license": {"spdx_id": "MIT"}, "archived": False,
            "fork": False, "default_branch": "main", "created_at": "2025-01-01T00:00:00Z", "pushed_at": pushed,
            "stargazers_count": 10 + number, "forks_count": number, "private": private}


class FakeGitHub:
    """Scripted api.github.com: starred pages (2 per page), READMEs with ETags, commits, trees and contents."""

    def __init__(self):
        self.stars: list[tuple[str, dict]] = []
        self.readmes: dict[str, str | None] = {}
        self.files: dict[str, dict[str, str]] = {}
        self.requests: list[httpx.Request] = []
        self.failures: list[tuple[str, int, dict]] = []     # (path fragment, status, headers), used once each

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.url.host == "api.github.com" and request.headers["authorization"] == "Bearer " + TOKEN
        path = request.url.path
        for index, (fragment, status, headers) in enumerate(self.failures):
            if fragment in path:
                self.failures.pop(index)
                return httpx.Response(status, headers=headers, json={"message": "invented failure"})
        limits = {"x-ratelimit-remaining": "4000", "x-ratelimit-reset": "1893456000"}
        if path == "/user/starred":
            page = int(request.url.params.get("page", "1"))
            body = [{"starred_at": at, "repo": data} for at, data in self.stars[(page - 1) * 2:page * 2]]
            if page * 2 < len(self.stars):
                limits["link"] = f'<https://api.github.com/user/starred?per_page=100&page={page + 1}>; rel="next"'
            return httpx.Response(200, headers=limits, json=body)
        parts = path.split("/")
        full = "/".join(parts[2:4])
        if parts[4:5] == ["readme"]:
            text = self.readmes.get(full)
            if text is None:
                return httpx.Response(404, headers=limits, json={"message": "Not Found"})
            sha = hashlib.sha1(text.encode()).hexdigest()
            if request.headers.get("if-none-match") == f'"{sha}"':
                return httpx.Response(304, headers=limits)
            return httpx.Response(200, headers=limits | {"etag": f'"{sha}"'}, json={
                "path": "README.md", "sha": sha, "encoding": "base64",
                "content": base64.b64encode(text.encode()).decode()})
        if parts[4:5] == ["commits"]:
            return httpx.Response(200, headers=limits, content=COMMIT.encode())
        if parts[4:6] == ["git", "trees"]:
            tree = [{"path": p, "type": "blob", "size": len(t)} for p, t in self.files.get(full, {}).items()]
            return httpx.Response(200, headers=limits, json={"tree": tree, "truncated": False})
        if parts[4:5] == ["contents"]:
            file_path = "/".join(parts[5:])
            text = self.files[full][file_path]
            assert request.url.params["ref"] == COMMIT
            return httpx.Response(200, headers=limits, json={
                "type": "file", "path": file_path, "sha": hashlib.sha1(text.encode()).hexdigest(), "size": len(text),
                "encoding": "base64", "content": base64.b64encode(text.encode()).decode()})
        return httpx.Response(404, json={"message": "Not Found"})

    def paths(self):
        return [r.url.path for r in self.requests]


class GitHubCase(MapCase):
    def setUp(self):
        super().setUp()
        self.gh = FakeGitHub()
        self.gh.stars = [
            ("2026-10-03T00:00:00Z", repo(1, "agentkit", description="agentsx planner toolkit", topics=["agents"])),
            ("2026-10-02T00:00:00Z", repo(2, "kubeship", description="kubex deploy helper")),
            ("2026-10-01T00:00:00Z", repo(3, "secret-thing", private=True)),
            ("2026-09-30T00:00:00Z", repo(4, "dbtool", description="dbx apix migrations", language="Go")),
        ]
        self.gh.readmes = {"octo/agentkit": "# AgentKit\n\n![badge](https://x/y.svg)\nagentsx loops that call tools.",
                           "octo/kubeship": None, "octo/dbtool": "# dbtool\nSchema migrations for dbx."}
        self.gh.files = {"octo/agentkit": {"src/planner.py": "def plan(goal):\n    return ['step']\n",
                                           "src/other.py": "SECRET_OTHER = 1\n", "package-lock.json": "{}"}}
        self.token_file = self.root / "github-token.local"
        self.token_file.write_text(f"GITHUB_STARS_TOKEN={TOKEN}\n")

    def github_client(self, script=None, owner="alice"):
        client = self.map_client(script, owner=owner)
        service = client.app.state.service
        sync = service.github
        sync.token_path, sync.auto = self.token_file, False
        transport = httpx.MockTransport(self.gh)
        sync.client_factory = lambda: GitHubClient(Secret(TOKEN), transport=transport, sleep=lambda _s: None)
        sync.learn_client_factory = lambda: GitHubClient(Secret(TOKEN), transport=transport, max_requests=5,
                                                         sleep=lambda _s: None)
        self.addCleanup(self.stop_background, service)
        return client

    @staticmethod
    def stop_background(service):
        """Sync and the organizing it starts must not hold the database while the directory is deleted."""
        service.github.stop_all()
        service.github.join()
        service.organizer.stop_all()
        if service.organizer.thread is not None:
            service.organizer.thread.join(30)

    def sync_now(self, client, timeout=20):
        response = client.post("/api/v1/github/sync")
        self.assertEqual(response.status_code, 200, response.text)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = client.get("/api/v1/github/status").json()
            if status["run"] and status["run"]["state"] not in ("queued", "running"):
                return status
            time.sleep(0.05)
        self.fail("sync did not finish")

    def repo_item(self, repo_id):
        with LibraryRepository(self.path, readonly=True) as db:
            return db.connection.execute("SELECT item_id FROM github_repos WHERE repo_id=?", (repo_id,)).fetchone()[0]

    def revisions(self, item):
        with LibraryRepository(self.path, readonly=True) as db:
            return db.connection.execute("SELECT count(*) FROM github_repo_revisions WHERE item_id=?", (item,)).fetchone()[0]


class SyncTests(GitHubCase):
    def test_sync_imports_public_stars_readme_first_and_organizes_them(self):
        client = self.github_client()
        posts_before = client.get("/api/v1/items").json()["total"]
        status = self.sync_now(client)
        run = status["run"]
        self.assertEqual((run["state"], run["pages"], run["seen"], run["added"], run["skipped_private"]),
                         ("done", 2, 3, 3, 1))
        self.assertEqual((run["readmes_fetched"], run["unstarred"]), (3, 0))
        self.assertEqual(status["counts"], {"total": 3, "starred": 3, "unstarred": 0, "with_readme": 2})
        self.assertNotIn("/repos/octo/secret-thing/readme", self.gh.paths())      # private: never fetched
        agentkit = client.get(f"/api/v1/github/repos/{self.repo_item(9001)}").json()
        self.assertEqual(agentkit["readme"]["text"], self.gh.readmes["octo/agentkit"])     # original, unchanged
        self.assertEqual((agentkit["readme"]["state"], agentkit["readme"]["path"], agentkit["starred"]),
                         ("present", "README.md", True))
        self.assertEqual((agentkit["full_name"], agentkit["language"], agentkit["topics"]), ("octo/agentkit", "Python", ["agents"]))
        kubeship = client.get(f"/api/v1/github/repos/{self.repo_item(9002)}").json()
        self.assertEqual((kubeship["readme"]["state"], kubeship["readme"]["text"]), ("missing", ""))
        # Organized like posts: every repository under GitHub, and under its technical topic.
        self.settle(client)
        tree = client.get("/api/v1/library-map").json()
        self.assertEqual(self.node(tree, "GitHub")["item_count"], 3)
        agents = self.node(tree, "AI & Machine Learning", "AI Agents")
        page = client.get(f"/api/v1/library-map/nodes/{agents['id']}").json()
        repos = [i["item"] for i in page["items"] if i["item"]["source"] == "github"]
        self.assertEqual([(r["author_label"], r["repo"]["language"], r["repo"]["starred"]) for r in repos],
                         [("octo/agentkit", "Python", True)])
        found = client.get("/api/v1/library-map/search", params={"q": "migrations"}).json()
        self.assertIn(self.repo_item(9004), [i["item"]["id"] for i in found["items"] if "words" in i["matched"]])
        # Saved › GitHub Stars: the read-only list pages through every repository, newest star first.
        first = client.get("/api/v1/github/repos", params={"limit": 2}).json()
        self.assertEqual((first["total"], len(first["items"])), (3, 2))
        rest = client.get("/api/v1/github/repos", params={"limit": 2, "cursor": first["next_cursor"]}).json()
        self.assertEqual((len(rest["items"]), rest["next_cursor"]), (1, None))
        listed = first["items"] + rest["items"]
        self.assertEqual({i["id"] for i in listed}, {self.repo_item(r) for r in (9001, 9002, 9004)})
        self.assertTrue(all(i["source"] == "github" and i["repo"]["starred"] for i in listed))
        stars = [i["repo"]["starred_at"] or "" for i in listed]
        self.assertEqual(stars, sorted(stars, reverse=True))
        self.error(client.get("/api/v1/github/repos", params={"cursor": "bm90LWEtY3Vyc29y"}), 400, "invalid_request")
        # X posts are untouched, and the token is stored nowhere.
        self.assertEqual(client.get("/api/v1/items").json()["total"], posts_before)
        self.assertNotIn(TOKEN.encode(), self.path.read_bytes())

    def test_incremental_sync_renames_readme_changes_unstars_and_restars(self):
        client = self.github_client()
        self.sync_now(client)
        agentkit, kubeship, dbtool = self.repo_item(9001), self.repo_item(9002), self.repo_item(9004)
        # Nothing changed: only the listing is requested, no README is downloaded and no revision is added.
        before = len(self.gh.requests)
        run = self.sync_now(client)["run"]
        self.assertEqual([p for p in self.gh.paths()[before:] if p != "/user/starred"], [])
        self.assertEqual((run["added"], run["updated"], run["readmes_fetched"], run["readmes_unchanged"]), (0, 0, 0, 0))
        self.assertEqual(self.revisions(agentkit), 1)
        # Renamed and pushed (README the same: a 304), dbtool's README edited, kubeship unstarred.
        renamed = repo(1, "agent-kit", description="agentsx planner toolkit", topics=["agents"], pushed="2026-10-05T00:00:00Z")
        self.gh.stars[0] = (self.gh.stars[0][0], renamed)
        self.gh.readmes["octo/agent-kit"] = self.gh.readmes["octo/agentkit"]
        self.gh.stars[3] = (self.gh.stars[3][0], repo(4, "dbtool", description="dbx apix migrations", language="Go",
                                                     pushed="2026-10-06T00:00:00Z"))
        self.gh.readmes["octo/dbtool"] = "# dbtool\nSchema migrations for dbx, now with rollbacks."
        removed = self.gh.stars.pop(1)
        run = self.sync_now(client)["run"]
        self.assertEqual((run["seen"], run["updated"], run["readmes_unchanged"], run["readmes_fetched"], run["unstarred"]),
                         (2, 1, 1, 1, 1))
        view = client.get(f"/api/v1/github/repos/{agentkit}").json()
        self.assertEqual((view["id"], view["full_name"], view["html_url"]), (agentkit, "octo/agent-kit",
                                                                            "https://github.com/octo/agent-kit"))
        self.assertEqual(self.revisions(agentkit), 2)            # the earlier name's revision is kept
        self.assertIn("rollbacks", client.get(f"/api/v1/github/repos/{dbtool}").json()["readme"]["text"])
        gone = client.get(f"/api/v1/github/repos/{kubeship}").json()
        self.assertEqual((gone["starred"], gone["unstarred_at"] is not None), (False, True))    # kept, marked
        self.settle(client)
        self.assertEqual(self.node(client.get("/api/v1/library-map").json(), "GitHub")["item_count"], 3)
        # Starred again: the same item, no longer marked.
        self.gh.stars.insert(1, removed)
        run = self.sync_now(client)["run"]
        self.assertEqual((run["restarred"], run["added"]), (1, 0))
        self.assertTrue(client.get(f"/api/v1/github/repos/{kubeship}").json()["starred"])

    def test_failures_stop_cleanly_retry_transient_errors_and_never_unstar_from_a_partial_listing(self):
        client = self.github_client()
        self.sync_now(client)
        # A transient 502 is retried; the run completes.
        self.gh.failures = [("/user/starred", 502, {})]
        self.assertEqual(self.sync_now(client)["run"]["state"], "done")
        # Page 2 keeps failing: the run fails and nothing from page 2 is marked unstarred.
        original = self.gh.__call__

        def page_two_down(request):
            if request.url.path == "/user/starred" and request.url.params.get("page") == "2":
                self.gh.requests.append(request)
                return httpx.Response(500, json={"message": "invented"})
            return original(request)
        client.app.state.service.github.client_factory = lambda: GitHubClient(
            Secret(TOKEN), transport=httpx.MockTransport(page_two_down), sleep=lambda _s: None)
        status = self.sync_now(client)
        self.assertEqual((status["run"]["state"], status["run"]["error"]), ("failed", "github_error"))
        self.assertEqual(status["counts"]["unstarred"], 0)
        # A rate limit stops the run; the next automatic run waits for the reset.
        client.app.state.service.github.client_factory = lambda: GitHubClient(
            Secret(TOKEN), transport=httpx.MockTransport(self.gh), sleep=lambda _s: None)
        self.gh.failures = [("/user/starred", 403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1893456000"})]
        run = self.sync_now(client)["run"]
        self.assertEqual((run["state"], run["error"], run["rate_limit_reset"]),
                         ("failed", "github_rate_limited", "2030-01-01T00:00:00Z"))
        sync = client.app.state.service.github
        sync.auto = True
        self.assertEqual(github_sync._iso(sync.next_auto_at(run)), "2030-01-01T00:00:00.000000Z")
        sync.auto = False
        # An invalid token: a fixed code, nothing else.
        self.gh.failures = [("/user/starred", 401, {})]
        run = self.sync_now(client)["run"]
        self.assertEqual((run["state"], run["error"]), ("failed", "github_auth_failed"))

    def test_an_interrupted_sync_resumes_when_the_server_starts_again(self):
        client = self.github_client()
        with LibraryRepository(self.path) as db:
            db.connection.execute("INSERT INTO github_sync_runs (owner_id, id, trigger, state, created_at, updated_at) "
                                  "VALUES ('alice', ?, 'manual', 'running', '2026-11-01T00:00:00Z', '2026-11-01T00:00:00Z')",
                                  ("a" * 32,))
            db.connection.commit()
        client.app.state.service.github.start()          # what the server does when it starts
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            run = client.get("/api/v1/github/status").json()["run"]
            if run["state"] == "done":
                break
            time.sleep(0.05)
        self.assertEqual((run["id"], run["state"], run["added"]), ("a" * 32, "done", 3))

    def test_setup_refusals_and_erasure(self):
        client = self.github_client()
        client.app.state.service.github.token_path = self.root / "missing-token"
        status = client.get("/api/v1/github/status").json()
        self.assertEqual((status["configured"], status["issue"], status["run"]), (False, "github_token_missing", None))
        self.error(client.post("/api/v1/github/sync"), 409, "github_token_missing")
        self.assertEqual(self.gh.requests, [])
        client.app.state.service.github.token_path = self.token_file
        self.sync_now(client)
        response = client.post("/api/v1/erasure", json={"confirmation": "erase my library"})
        self.assertEqual(response.status_code, 200, response.text)
        with LibraryRepository(self.path, readonly=True) as db:
            for table in ("github_repos", "github_repo_revisions", "github_sync_runs", "github_file_reads", "items"):
                self.assertEqual(db.connection.execute(f"SELECT count(*) FROM {table} WHERE owner_id='alice'")
                                 .fetchone()[0], 0, table)


class RepositoryLearnTests(GitHubCase):
    def test_learn_uses_the_readme_and_only_the_source_files_it_read_with_exact_references(self):
        script = Script(answer("In src/planner.py, plan returns one step."), answer("The README says it loops."),
                        answer("In src/planner.py it returns a list."))
        client = self.github_client(script)
        self.sync_now(client)
        item = self.repo_item(9001)
        before = len(self.gh.requests)
        _, events = self.ask(client, "How does the planner in src/planner.py work?", item=item)
        done = events[-1]["answer"]
        self.assertEqual(done["state"], "complete")
        self.assertEqual([(s["kind"], s["path"]) for s in done["sources"]], [("readme", "README.md"), ("file", "src/planner.py")])
        self.assertEqual(done["sources"][1]["ref"], COMMIT)
        self.assertEqual(done["sources"][1]["blob_sha"], hashlib.sha1(self.gh.files["octo/agentkit"]["src/planner.py"].encode()).hexdigest())
        system = script.body(0)["messages"][0]["content"]
        self.assertIn("<saved_repository>", system)
        self.assertIn("def plan(goal)", system)
        self.assertIn(COMMIT, system)
        self.assertIn("agentsx loops that call tools", system)
        self.assertNotIn("SECRET_OTHER", system)                # files that were not read are never sent
        self.assertIn("Never claim to have read", system)
        self.assertEqual([p.rsplit("/", 1)[-1] if "/contents/" not in p else p.split("/contents/")[1]
                          for p in self.gh.paths()[before:]], ["main", COMMIT, "src/planner.py"])
        # A general question reads no code; its sources say README only and the prompt says so.
        before = len(self.gh.requests)
        _, events = self.ask(client, "Why would someone star this?", item=item)
        self.assertEqual(self.gh.paths()[before:], [])
        self.assertEqual([s["kind"] for s in events[-1]["answer"]["sources"]], ["readme"])
        self.assertIn("No source files were read for this question.", script.body(1)["messages"][0]["content"])
        # The same file again at the same commit is reused (one commit lookup, no tree or file download).
        before = len(self.gh.requests)
        self.ask(client, "Explain src/planner.py again", item=item)
        self.assertEqual(len(self.gh.requests) - before, 1)
        history = self.state(client, item)
        self.assertEqual([len(m["sources"]) for m in history["messages"] if m["role"] == "assistant"], [2, 1, 2])
        self.assertEqual(history["current_revision_id"], client.get(f"/api/v1/github/repos/{item}").json()["current_revision_id"])
