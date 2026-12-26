"""อัปเดตโปรแกรมจาก GitHub ตอนเปิด ถ้าโหลดไม่ครบหรือไฟล์ไม่ตรง จะใช้รุ่นเดิมต่อ"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).parent
RAW = "https://raw.githubusercontent.com/ArtecskY/elemental-origins-bot"
SAFE = re.compile(r"[A-Za-z0-9_-]+\.(py|json|txt|md)")
OWN = {"config.json", "targets.json", "slot.txt", "log.txt", "version.json"}     # ไฟล์ของแต่ละเครื่อง ห้ามทับ


def fetch(path):
    req = Request(f"{RAW}/{path}", headers={"User-Agent": "elemental-bot", "Cache-Control": "no-cache"})
    with urlopen(req, timeout=10) as r:
        return r.read()


def number(v):
    return tuple(int(x) for x in v.split("."))


def current(home=HERE):
    try:
        return json.loads((home / "version.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {"version": "0", "files": {}}


def latest():
    return json.loads(fetch("main/version.json"))


def update(home=HERE):
    """คืนเลขรุ่นใหม่ถ้าอัปเดตแล้ว ไม่มีรุ่นใหม่คืน None"""
    old, new = current(home), latest()
    if number(new["version"]) <= number(old["version"]):
        return None
    data = {}
    for name, digest in new["files"].items():
        if not SAFE.fullmatch(name) or name in OWN:
            raise ValueError(f"ชื่อไฟล์ไม่ถูกต้อง {name}")
        data[name] = fetch(f"v{new['version']}/{name}")
        if hashlib.sha256(data[name]).hexdigest() != digest:
            raise ValueError(f"ไฟล์ {name} โหลดมาไม่ตรง")
    data["version.json"] = json.dumps(new, ensure_ascii=False, indent=1).encode("utf8")
    for name, body in data.items():
        (home / (name + ".new")).write_bytes(body)
    if old["files"].get("requirements.txt") != new["files"].get("requirements.txt"):
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(home / "requirements.txt.new")], check=True)
    for name in data:                 # version.json อยู่ท้ายสุด ถ้าดับกลางคันจะโหลดใหม่รอบหน้า
        os.replace(home / (name + ".new"), home / name)
    return new["version"]


if __name__ == "__main__":
    try:
        done = update()
        print(f"Updated to v{done}" if done else f"v{current()['version']} is up to date")
    except Exception as e:
        print(f"Update skipped, using v{current()['version']} ({type(e).__name__})")
