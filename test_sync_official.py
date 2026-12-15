import datetime as dt
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import generate
import sync_official as sync

NOTICE = "三、肉孜节：3月10日是肉孜节，3月10日至11日放假。六、古尔邦节：5月17日是古尔邦节，5月17日至19日放假。"

class OfficialSyncTests(unittest.TestCase):
    def run_sync(self, month, year, links, overrides=None):
        today = dt.date(year, month, 1)
        clock = dt.datetime
        class Date(dt.date):
            @classmethod
            def today(cls):
                return today
        class DateTime(clock):
            @classmethod
            def now(cls, tz=None):
                return clock.combine(today, dt.time(), tzinfo=tz)
        def fetch(url):
            if url in sync.LISTS:
                return "".join(f'<a href="{href}">{title}</a>' for title, href in links)
            return NOTICE
        with TemporaryDirectory() as temp:
            path = Path(temp) / "official.json"
            path.write_text(json.dumps({"overrides": overrides or {}}), encoding="utf-8")
            with patch.object(sync, "ROOT", Path(temp)), patch.object(sync, "fetch", fetch), patch.object(sync.dt, "date", Date), patch.object(sync.dt, "datetime", DateTime):
                sync.main()
            return json.loads(path.read_text(encoding="utf-8"))["overrides"]

    def test_late_notice_after_rollover_imports_current_and_next_year(self):
        data = self.run_sync(1, 2027, [
            ("2027年部分节假日放假时间安排", "/a"),
            ("2028年部分节假日放假时间安排", "/b"),
        ])
        self.assertEqual(set(data), {"2027", "2028"})
        self.assertEqual(data["2027"]["rouzi"]["holiday_end"], "2027-03-11")

        class Date(dt.date):
            @classmethod
            def today(cls):
                return dt.date(2027, 1, 1)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "official.json").write_text(json.dumps({"overrides": {"2027": data["2027"]}}), encoding="utf-8")
            with patch.object(generate, "ROOT", root), patch.object(generate.dt, "date", Date):
                generate.main()
            ics = (root / "docs" / "xinjiang.ics").read_bytes().decode("utf-8")
        self.assertIn("UID:2027-rouzi-festival@xinjiang-holidays\r\n", ics)
        self.assertIn("DTSTART;VALUE=DATE:20270310\r\nDTEND;VALUE=DATE:20270312\r\nSUMMARY:肉孜节", ics)
        self.assertIn("DTSTART;VALUE=DATE:20270517\r\nDTEND;VALUE=DATE:20270520\r\nSUMMARY:古尔邦节", ics)

    def test_december_imports_next_year_preserving_previous(self):
        previous = {"2026": {"rouzi": {"date": "2026-03-21"}}}
        data = self.run_sync(12, 2026, [("2027年部分节假日放假时间安排", "/a")], previous)
        self.assertEqual(data["2026"], previous["2026"])
        self.assertIn("2027", data)

    def test_ambiguity_is_scoped_to_one_year(self):
        previous = {"2027": {"rouzi": {"date": "2027-03-09"}}}
        data = self.run_sync(1, 2027, [
            ("2027年部分节假日放假时间安排", "/a"),
            ("2027年部分节假日放假时间安排", "/b"),
            ("2028年部分节假日放假时间安排", "/c"),
        ], previous)
        self.assertEqual(data["2027"], previous["2027"])
        self.assertIn("2028", data)

    def test_missing_notice_does_not_change_data(self):
        previous = {"2027": {"rouzi": {"date": "2027-03-09"}}}
        self.assertEqual(self.run_sync(1, 2027, [], previous), previous)

if __name__ == "__main__":
    unittest.main()
