import sys, json, tempfile, unittest, threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse
sys.path.insert(0, str(Path(__file__).parents[1]))
import ui
from bot import Control
from logic import DEFAULT, validate
errs = []; ui.messagebox.showerror = lambda t, m, **k: errs.append(m)

class T(unittest.TestCase):
    def test_flow(self):
        d = Path(tempfile.mkdtemp()); path = d / "config.json"; got = []; ctl = Control(); ctl.log = lambda *a: None
        def start(c): got.append(c); t = threading.Thread(target=lambda: None); t.start(); return t
        p = ui.Panel(DEFAULT, ctl, start, path); self.assertEqual(got, [])      # ครั้งแรกต้องตั้งค่าก่อน
        p.open_settings(); s = p.settings
        s.minimum.var.set("abc"); s.submit(); self.assertTrue(errs and "ตัวเลข" in errs[-1]); self.assertFalse(path.exists())
        s.minimum.var.set("1,50"); s.minimum.var.set("150")
        for v in s.picked.values(): v.set(False)
        s.submit(); self.assertIn("บอส", errs[-1])
        s.picked["snow"].set(True); s.picked["jungle"].set(True)
        while s.order.index("snow"): s.raise_boss(s.order.index("snow"))
        s.mode.set("material"); s.submit(); self.assertIn("คราฟ", errs[-1]); s.mode.set("gold")
        s.farm.box.set("หมอกมืดมรณะ"); s.farm.box.event_generate("<<ComboboxSelected>>"); s.update(); s.mobs["Abyss Veil Cultist"].set(True)
        s.level.box.set("Lv.90"); s.draw_pieces(); s.piece.set(next(k for k in s.options if k.startswith("แหวน"))); s.add_button.invoke(); s.add_button.invoke()
        self.assertEqual((s.mode.get(), s.list.size()), ("material", 1))
        s.bless.box.set(next(v for v in s.bless.box["values"] if v.startswith("Gold")))
        s.budget.var.set("90,000"); s.submit()
        c = json.loads(path.read_text(encoding="utf8"))
        self.assertEqual((c["bosses"], c["potions"]["minimum"], c["potions"]["max_gold_per_trip"], c["configured"]), (["snow", "jungle"], 150, 90000, True))
        self.assertEqual((c["farm_map"], c["farm_mobs"], c["craft"], c["farm_mode"]), ("dark_fog", ["Abyss Veil Cultist"], ["warlord_eternal_ring"], "material"))
        self.assertEqual(c["blessing"], "town_light")
        self.assertEqual(validate(c), []); self.assertEqual(len(got), 1)
        p.open_settings(); p.settings.channel.var.set("2"); p.settings.submit(); self.assertEqual(ctl.new_cfg["channel"], 2); self.assertEqual(len(got), 1)
        p.buttons["pause"].invoke(); self.assertTrue(ctl.paused.is_set()); p.buttons["resume"].invoke(); self.assertFalse(ctl.paused.is_set()); self.assertTrue(ctl.resume.is_set())
        p.buttons["screen"].invoke(); self.assertTrue(ctl.reset_screen.is_set())
        opened = []; ui.webbrowser.open = opened.append; (d / "log.txt").write_text("เก่า\n" * 500 + "ติดปัญหาล่าสุด\n", encoding="utf8")
        p.buttons["report"].invoke(); r = p.report; r.send.invoke(); self.assertEqual(opened, []); self.assertIn("พิมพ์ก่อน", errs[-1])
        r.text.insert("1.0", "บอทไม่ตีบอส"); r.copy.invoke(); self.assertIn("ติดปัญหาล่าสุด", r.clipboard_get())
        r.send.invoke(); q = parse_qs(urlparse(opened[0]).query); self.assertEqual(q["title"], ["[บั๊ก] บอทไม่ตีบอส"]); self.assertIn("ติดปัญหาล่าสุด", q["body"][0]); self.assertLess(len(opened[0]), 7500)
        p.quit()
        got.clear(); p = ui.Panel(c, Control(), start, path); self.assertEqual(len(got), 1); p.quit()   # เปิดครั้งต่อไปเริ่มเลย
unittest.main()
