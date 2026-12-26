import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from logic import *

class T(unittest.TestCase):
    def test_countdown(self):
        self.assertEqual([parse_countdown(x) for x in ("ACTIVE", "SPAWN 10:23", "SPAWN 1:00:05", "SYNCING", None)], [0, 623, 3605, None, None])
    def test_schedule(self):
        s = Schedule(["jungle", "snow"]); s.update({"jungle": "SPAWN 5:00", "snow": "SPAWN 1:00"}, 1000)
        self.assertEqual(s.next(1000), ("snow", 1060)); self.assertIsNone(s.due(1000, 30)); self.assertEqual(s.due(1000, 90), "snow")
        self.assertEqual(s.due(1200, 150), "jungle")          # ชนกัน เลือกตัวสำคัญกว่า
        s.skip("snow", 2000); self.assertEqual(s.next(1000)[0], "jungle")
    def test_watch(self):
        w = FarmWatch(180); w.gold = None
        self.assertIsNone(w.feed(0, 10, [1, 1])); self.assertIsNone(w.feed(170, 10, [2, 1])); self.assertEqual(w.feed(181, 10, [3, 1]), "ทองไม่ขึ้น")
        w.gold = None; w.feed(0, 10, [1, 1]); self.assertEqual(w.feed(181, 20, [1, 1]), "ยืนนิ่ง")
        w.gold = None; w.feed(0, 10, [1, 1]); self.assertIsNone(w.feed(100, 5, [2, 1])); self.assertIsNone(w.feed(150, 8, [3, 1])); self.assertIsNone(w.feed(300, 9, [4, 1]))
    def test_buy(self):
        self.assertEqual(plan_purchase(100, 100, 300, 450, 10**7, 0, 10**7), 0)
        self.assertEqual(plan_purchase(50, 100, 300, 450, 10**7, 0, 90000), 200)
        self.assertEqual(plan_purchase(50, 100, 300, 450, 500100, 500000, 90000), 0)
        self.assertEqual(plan_purchase(50, 100, 300, 450, 100, 500000, 90000), 0)
    def test_map(self):
        self.assertEqual(map_id("หุบเขามรณะ "), "death_valley"); self.assertIsNone(map_id(""))
unittest.main()
