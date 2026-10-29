"""M4 My Memory API: real in-process HTTP over SQLite, invented data and the offline fake provider only."""
from tests.test_lesson_api import OTHER_ID, LessonApiCase

ALL_ON = {"extraction": True, "storage": True, "use_in_context": True, "disclosure": True}


class MemoryApiTests(LessonApiCase):
    def remembered(self, client):
        """Three explicit "show example" requests let the fake provider infer one preference."""
        self.assertEqual(client.get("/api/v1/memory").json(), {"entries": [], "inferred_limit": 100})
        settings = client.put("/api/v1/memory/settings", headers={"If-Match": '"0"'}, json=ALL_ON)
        self.assertEqual(settings.status_code, 200, settings.text)
        base = f"/api/v1/lessons/{self.generated(client)['id']}"
        for n in range(3):
            asked = client.post(f"{base}/messages", json={"turn_key": f"memory-turn-{n}", "action": "show_example",
                                                          "text": "Show me an example"})
            self.assertEqual(asked.status_code, 200, asked.text)
        self.work()
        [entry] = client.get("/api/v1/memory").json()["entries"]
        return entry

    def test_settings_default_off_and_updates_need_csrf_and_current_version(self):
        client = self.ready()
        self.assertEqual(client.get("/api/v1/memory/settings").json(),
                         {"extraction": False, "storage": False, "use_in_context": False, "disclosure": False,
                          "version": 0, "generation": 0})
        csrf = client.headers.pop("X-CSRF-Token")
        self.error(client.put("/api/v1/memory/settings", headers={"If-Match": '"0"'}, json=ALL_ON), 403, "csrf_failed")
        client.headers["X-CSRF-Token"] = csrf
        self.error(client.put("/api/v1/memory/settings", json=ALL_ON), 400, "invalid_request")       # If-Match
        self.error(client.put("/api/v1/memory/settings", headers={"If-Match": '"0"'},
                              json=ALL_ON | {"extra": True}), 400, "invalid_request")
        self.assertEqual(client.put("/api/v1/memory/settings", headers={"If-Match": '"0"'}, json=ALL_ON).json()["version"], 1)
        self.error(client.put("/api/v1/memory/settings", headers={"If-Match": '"0"'}, json=ALL_ON), 412, "version_mismatch")
        self.assertEqual(self.client("bob").get("/api/v1/memory/settings").json()["version"], 0)   # owner-scoped

    def test_user_authority_confirm_edit_reject_and_clear(self):
        client = self.ready()
        entry = self.remembered(client)
        self.assertEqual((entry["state"], entry["origin"], entry["support_count"], entry["stale"]),
                         ("inferred", "inferred", 3, False))
        path = f"/api/v1/memory/{entry['id']}"
        self.error(client.put(path, headers={"If-Match": '"9"'}, json={"action": "confirm"}), 412, "version_mismatch")
        confirmed = client.put(path, headers={"If-Match": f'"{entry["version"]}"'}, json={"action": "confirm"})
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        self.assertEqual(confirmed.json()["entry"]["state"], "confirmed")
        version = confirmed.json()["entry"]["version"]
        self.error(client.put(path, headers={"If-Match": f'"{version}"'},
                              json={"action": "edit", "text": "Prefers examples about their health"}),
                   400, "invalid_request")                                   # sensitive edits are refused
        edited = client.put(path, headers={"If-Match": f'"{version}"'},
                            json={"action": "edit", "text": "Likes short code examples"}).json()["entry"]
        self.assertEqual((edited["text"], edited["origin"]), ("Likes short code examples", "user"))
        self.assertEqual(self.client("bob").get("/api/v1/memory").json()["entries"], [])
        self.error(self.client("bob").delete(path), 404, "not_found")
        rejected = client.put(path, headers={"If-Match": f'"{edited["version"]}"'}, json={"action": "reject"})
        self.assertEqual(rejected.json(), {"entry": None})
        self.assertEqual(client.get("/api/v1/memory").json()["entries"], [])
        self.error(client.delete(f"/api/v1/memory/{OTHER_ID}"), 404, "not_found")
        self.error(client.post("/api/v1/memory/clear", json={"confirmation": "yes"}), 422, "confirmation_mismatch")
        cleared = client.post("/api/v1/memory/clear", json={"confirmation": "clear my memory"})
        self.assertEqual((cleared.status_code, cleared.content), (204, b""))
        self.assertEqual(client.get("/api/v1/memory/settings").json()["generation"], 1)
