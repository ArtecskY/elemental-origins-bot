"""สร้าง version.json ก่อนปล่อยรุ่น: python tools/release.py 2.1"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

HOME = Path(__file__).parents[1]
FILES = ["bot.py", "game.py", "logic.py", "ui.py", "temple.py", "giant.py", "cave.py", "update.py", "recipes.json", "requirements.txt", "README.md"]
json.dump({"version": sys.argv[1], "released": f"{datetime.now():%Y-%m-%d %H:%M}", "files": {f: hashlib.sha256((HOME / f).read_bytes()).hexdigest() for f in FILES}},
          open(HOME / "version.json", "w", encoding="utf8"), indent=1)
