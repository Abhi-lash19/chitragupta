import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SENTINEL = "SYNTHETIC_PRIVATE_SENTINEL"


def record(number=1, *, enriched=False, **changes):
    post_id = str(1000000000000000000 + number)
    result = {
        "id": post_id, "url": f"https://x.com/synth_author/status/{post_id}",
        "author": "synth_author", "authorName": "Synthetic Example",
        "authorAvatar": None, "createdAt": "2025-01-01T12:00:00Z",
        "text": f"{SENTINEL}: invented learning note {number}",
        "replies": 0, "retweets": 0, "likes": None, "bookmarks": 1, "views": 2,
        "isRetweet": False, "isReply": False, "promoted": False,
        "media": [], "source": "synthetic", "enriched": enriched,
    }
    if enriched:
        result.update(authorId="1000000000000000100", lang="en", quotes=0,
                      isQuote=False, conversationId=post_id, mediaTypes=[],
                      hashtags=[], mentions=[], links=[])
    result.update(copy.deepcopy(changes))
    return result


def envelope(*rows, **changes):
    result = {"generatedAt": "2025-02-01T00:00:00Z", "owner": "untrusted_owner",
              "folder": None, "count": len(rows), "tweets": list(rows)}
    result.update(changes)
    return result


class OfflineCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        if os.name == "nt":
            from chitragupta.windows_security import protect_private_path
            protect_private_path(self.root)
        for target in ("socket.socket", "socket.create_connection", "socket.getaddrinfo"):
            patched = patch(target, side_effect=AssertionError("Outbound access forbidden"))
            patched.start()
            self.addCleanup(patched.stop)

    def export(self, payload, name="synthetic.json"):
        path = self.root / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path
