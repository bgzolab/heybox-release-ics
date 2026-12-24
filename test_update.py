import tempfile
import unittest
from datetime import date
from pathlib import Path

import update


class UpdateTest(unittest.TestCase):
    def test_sign_path_vector(self):
        hkey, ts, nonce = update.sign_path(
            "game/get_game_list_v3", 1798073483, "2iR4OthtQ2Wwniaio9tRwoVQKBO4V9p3"
        )
        self.assertEqual((hkey, ts, nonce), ("UX3XS24", 1798073483, "2iR4OthtQ2Wwniaio9tRwoVQKBO4V9p3"))

    def test_parse_release_date(self):
        self.assertEqual(update.parse_release_date("2027年01月15日"), date(2027, 1, 15))
        self.assertEqual(update.parse_release_date("Jan15,2027"), date(2027, 1, 15))
        for skipped in ("2027年", "2026年第四季度", "即将宣布", "即将推出"):
            self.assertIsNone(update.parse_release_date(skipped))

    def test_incremental_merge_keeps_history(self):
        first = {
            "steam_appid": 1,
            "name": "Game One",
            "release_date": "2027年01月01日",
            "image": "https://example.com/one.png",
        }
        second = {"steam_appid": 2, "name": "Game Two", "release_date": "2027年02月02日"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "calendar.ics"
            self.assertEqual(update.update_calendar(path, [first]), (1, 0, 1))
            self.assertEqual(update.update_calendar(path, [first, second]), (1, 0, 2))
            self.assertEqual(update.update_calendar(path, [second]), (0, 0, 2))
            content = path.read_text(encoding="utf-8")
            self.assertIn("UID:heybox-1@heybox-release-ics", content)
            self.assertIn("UID:heybox-2@heybox-release-ics", content)
            self.assertIn("IMAGE;VALUE=URI:https://example.com/one.png", content)
            self.assertIn("X-ALT-DESC;FMTTYPE=text/html:", content)
            self.assertEqual(content.count("BEGIN:VEVENT"), 2)


if __name__ == "__main__":
    unittest.main()
