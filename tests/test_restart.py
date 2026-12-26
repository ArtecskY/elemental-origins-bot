"""ปิดเอง อัปเดต เปิดใหม่ โดยไม่แตะเกมจริง"""
import sys, tempfile, threading, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import bot, ui
from logic import DEFAULT


class T(unittest.TestCase):
    def run_with(self, codes, versions):
        calls = []
        def call(cmd, env=None):
            calls.append((Path(cmd[1]).name, (env or {}).get("EB_UPDATE_FAILED")))
            return 0 if cmd[1].endswith("update.py") else codes.pop(0)
        old = bot.subprocess.call, bot.update.current
        bot.subprocess.call = call
        bot.update.current = lambda: {"version": versions.pop(0)}
        try:
            return bot.launch(), calls
        finally:
            bot.subprocess.call, bot.update.current = old

    def test_updated(self):
        code, calls = self.run_with([75, 0], ["2.3", "2.4"])
        self.assertEqual((code, calls), (0, [("bot.py", None), ("update.py", None), ("bot.py", None)]))

    def test_failed_download_waits(self):
        self.assertEqual(self.run_with([75, 0], ["2.3", "2.3"])[1][-1], ("bot.py", "1"))

    def test_title(self):
        self.assertTrue(bot.title({"version": "2.3", "released": "2026-12-27 04:25"}).endswith("v2.3 · อัปเดตล่าสุด 27 ธ.ค. 2026 04:25 น."))
        self.assertTrue(bot.title({"version": "0"}).endswith("v0"))

    def test_plain_exit(self):
        self.assertEqual(self.run_with([1], [])[1], [("bot.py", None)])

    def test_panel_closes(self):
        ctl = bot.Control(); ctl.log = lambda *a: None
        def start(c):
            t = threading.Thread(target=ctl.stop.wait); t.start(); return t
        p = ui.Panel({**DEFAULT, "configured": True}, ctl, start, Path(tempfile.mkdtemp()) / "c.json")
        p.root.after(400, lambda: (ctl.restart.set(), ctl.stop.set()))
        p.root.after(8000, p.root.quit)
        p.root.mainloop()
        with self.assertRaises(Exception):
            p.root.winfo_exists()


unittest.main()
