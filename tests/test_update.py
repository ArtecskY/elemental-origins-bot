import hashlib, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import update as U
sha = lambda b: hashlib.sha256(b).hexdigest()

class T(unittest.TestCase):
    def setUp(self):
        self.h = Path(tempfile.mkdtemp())
        for n, b in (("bot.py", b"old"), ("config.json", b"mine"), ("requirements.txt", b"r")): (self.h / n).write_bytes(b)
        self.old = {"version": "2.1", "files": {"bot.py": sha(b"old"), "requirements.txt": sha(b"r")}}
        (self.h / "version.json").write_text(json.dumps(self.old))
        self.web = {"v2.10/bot.py": b"new", "v2.10/requirements.txt": b"r"}
        U.fetch = lambda p: self.web[p]
    def publish(self, v, files): self.web["main/version.json"] = json.dumps({"version": v, "files": files}).encode()
    def test_new(self):
        self.publish("2.10", {"bot.py": sha(b"new"), "requirements.txt": sha(b"r")})
        self.assertEqual(U.update(self.h), "2.10")
        self.assertEqual(((self.h / "bot.py").read_bytes(), (self.h / "config.json").read_bytes()), (b"new", b"mine"))
        self.assertIsNone(U.update(self.h)); self.assertEqual(list(self.h.glob("*.new")), [])
    def test_older(self): self.publish("2.0", {}); self.assertIsNone(U.update(self.h))
    def test_bad(self):
        for files in ({"bot.py": sha(b"x")}, {"../bot.py": ""}, {"config.json": ""}, {"a.bat": ""}):
            self.publish("2.10", files)
            with self.assertRaises(ValueError): U.update(self.h)
            self.assertEqual((self.h / "bot.py").read_bytes(), b"old")
unittest.main()
