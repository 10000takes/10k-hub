import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    'collection_health', ROOT / 'scripts' / 'check_collection_health.py')
health = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(health)


class CollectionHealthDateTests(unittest.TestCase):
    def test_evening_in_chicago_uses_same_calendar_day(self):
        run_time = datetime(2026, 12, 8, 1, 9, tzinfo=timezone.utc)
        self.assertEqual(health.collection_day(run_time), '2026-12-07')


if __name__ == '__main__':
    unittest.main()
