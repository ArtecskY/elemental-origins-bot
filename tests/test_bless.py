"""จำเวลาพรไว้ตอนไอคอนถูกบัฟสกิลบัง"""
import sys, time, types, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from bot import Bot


class T(unittest.TestCase):
    def setUp(self):
        self.b = b = Bot.__new__(Bot)
        self.s = {"bless": None, "buffsHidden": False, "gold": 10**6}
        b.game = types.SimpleNamespace(snap=lambda: self.s)
        b.ctl = types.SimpleNamespace(log=lambda *a: None)
        b.cfg = {"blessing": "town_light", "potions": {"keep_gold": 500000}}
        b.bless_after = b.bless_until = b.bless_blind = 0; b.bless_other = None

    def test_memory(self):
        self.s["bless"] = {"town": "town_light", "left": "19:00"}
        self.assertFalse(self.b.need_blessing())
        self.s.update(bless=None, buffsHidden=True)
        for _ in range(3): self.assertFalse(self.b.need_blessing())
        self.b.bless_until = time.time() - 1; self.s["buffsHidden"] = False
        self.assertTrue(self.b.need_blessing())

    def test_unknown_then_goes(self):
        self.s["buffsHidden"] = True
        self.assertFalse(self.b.need_blessing())
        self.b.bless_blind -= 61
        self.assertTrue(self.b.need_blessing())


unittest.main()
