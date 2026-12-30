import subprocess, sys, json, tempfile, unittest, threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse
sys.path.insert(0, str(Path(__file__).parents[1]))
import ui
from bot import Control
from logic import DEFAULT, validate
errs = []; ui.messagebox.showerror = lambda t, m, **k: errs.append(m)

def clipboard():
    """อ่านจากอีกโปรแกรม เหมือนตอนวางในเบราว์เซอร์"""
    out = Path(tempfile.mkdtemp()) / "c.txt"
    subprocess.run(["powershell", "-NoProfile", "-Command", f"[IO.File]::WriteAllText('{out}', (Get-Clipboard -Raw), [Text.Encoding]::UTF8)"], check=True)
    return out.read_text(encoding="utf-8-sig").lstrip("\ufeff")      # clip ทิ้ง BOM ล่องหนไว้หน้าข้อความ


class T(unittest.TestCase):
    def test_flow(self):
        d = Path(tempfile.mkdtemp()); path = d / "config.json"; got = []; ctl = Control(); ctl.log = lambda *a: None
        def start(c): got.append(c); t = threading.Thread(target=lambda: None); t.start(); return t
        p = ui.Panel(DEFAULT, ctl, start, path); self.assertEqual(got, [])      # ครั้งแรกต้องตั้งค่าก่อน
        p.open_settings(); s = p.settings
        s.minimum.var.set("abc"); s.submit(); self.assertTrue(errs and "ตัวเลข" in errs[-1]); self.assertFalse(path.exists())
        s.minimum.var.set("1,50"); s.minimum.var.set("150")
        s.none_button.invoke(); self.assertFalse(any(v.get() for v in s.picked.values())); self.assertEqual(validate({**DEFAULT, "bosses": []}), [])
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
        r.text.insert("1.0", "บอทไม่ตีบอส"); r.copy.invoke(); self.assertIn("ติดปัญหาล่าสุด", clipboard())
        r.send.invoke(); q = parse_qs(urlparse(opened[0]).query); self.assertEqual(q["title"], ["[บั๊ก] บอทไม่ตีบอส"]); self.assertIn("ติดปัญหาล่าสุด", q["body"][0]); self.assertLess(len(opened[0]), 4000)
        full = clipboard(); self.assertEqual(full.count("เก่า"), 299); self.assertIn("ติดปัญหาล่าสุด", full); self.assertIn("Ctrl+V", q["body"][0])
        real, ui.to_clip = ui.to_clip, lambda t: (_ for _ in ()).throw(OSError("clip"))
        p.buttons["report"].invoke(); r = p.report; r.text.insert("1.0", "คลิปบอร์ดเสีย"); r.send.invoke(); ui.to_clip = real; self.assertEqual(len(opened), 2)
        p.quit()
        got.clear(); p = ui.Panel(c, Control(), start, path); self.assertEqual(len(got), 1); p.quit()   # เปิดครั้งต่อไปเริ่มเลย

    def test_clip_thai(self):
        text = "\n".join(f"{i:03d} ติดปัญหาล่าสุดบอสเกิดแล้ว" for i in range(300))
        ui.to_clip(text); self.assertEqual(clipboard().replace("\r\n", "\n").rstrip("\n"), text)

    def test_clean(self):
        log = "\n".join([r"12:00:00  ติดปัญหา: C:\Users\Somchai Dee\bot\log.txt", "12:00:01  a.b@mail.com https://x.y/play?token=abc", "12:00:02  eyJhbGciOiJIUzI1NiIsInR5cCI6.abc.def",
                         "12:00:03  พักการทำงาน (ภาพ error-1227-122930.png)", "12:00:04  Vhalzor, The Ruined King: ได้ MVP 4,178,122"])
        title, body, link, full = ui.report("บั๊ก", "ทดสอบ", log)
        for secret in ("Somchai", "Dee", "a.b@", "token", "eyJ"):
            self.assertNotIn(secret, full + body + link)
        for keep in ("error-1227-122930.png", "Vhalzor, The Ruined King: ได้ MVP 4,178,122", "ติดปัญหา", "log.txt"):
            self.assertIn(keep, full)
        self.assertLess(len(ui.report("บั๊ก", "ทดสอบ", ("ข" * 400 + "\n") * 500)[3]), 51000)
        title, body, link, full = ui.report("อยากได้เพิ่ม", "ทดสอบ", log)
        self.assertEqual(full, ""); self.assertNotIn("Ctrl", link); self.assertNotIn("Vhalzor", body)
        for kind in ("บั๊ก", "อยากได้เพิ่ม"):
            text = "ข้อความยาว" * 300; title, body, link, full = ui.report(kind, text, log)   # พิมพ์ยาวเกิน: วางเองทั้งหมด
            self.assertLess(len(link), 4000); self.assertIn(text, full); self.assertIn("Ctrl%2BV", link)


unittest.main()
