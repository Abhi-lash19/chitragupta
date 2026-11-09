"""Regenerate ``src/chitragupta/knowledge/common_words.txt`` (D-80).

    python scripts/kq/common_words.py

The list is every whole lowercase word (3+ letters) in the WordPiece vocabulary of the embedding model the app
already uses (BAAI bge-small-en-v1.5, MIT licence; the vocabulary is BERT's uncased one, Apache-2.0). A word in
it is ordinary English ("budget", "default", "harness"); technical names and coinages (kubernetes, sqlite, vLLM,
Karpathy) are not. The knowledge graph uses it so that a single common word is never a concept on its own unless
it is written as a name. The pinned tokenizer file is read from the existing local model cache; nothing is
downloaded.
"""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
TOKENIZER = (ROOT / "tmp" / "phase3-models" / "models--Qdrant--bge-small-en-v1.5-onnx-Q" / "snapshots"
             / "aa8f8b060edb00e03bfdd08813a2949946c8ba55" / "tokenizer.json")
OUT = ROOT / "src" / "chitragupta" / "knowledge" / "common_words.txt"


def main():
    vocab = json.loads(TOKENIZER.read_text(encoding="utf-8"))["model"]["vocab"]
    words = sorted(w for w in vocab if re.fullmatch("[a-z]{3,}", w))
    OUT.write_text("\n".join(words) + "\n", encoding="utf-8", newline="\n")
    print(len(words), "words")


if __name__ == "__main__":
    main()
