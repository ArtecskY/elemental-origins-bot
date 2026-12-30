"""รันบอทจริงกับเกมจำลอง (Chrome แบบไม่แสดงหน้าต่าง)"""
import sys, threading, time, copy, json, tempfile
from pathlib import Path
R = Path(__file__).parents[1]; sys.path.insert(0, str(R))
from playwright.sync_api import sync_playwright
import bot as B
from game import INIT
from logic import DEFAULT
CFG = copy.deepcopy(DEFAULT)
CFG.update(leave_before_seconds=12, owner_idle_seconds=5, stuck_seconds=5)

def case(name, setup, until, check, limit=60, during=None, cfg=None):
    if len(sys.argv) > 1 and not any(x in name for x in sys.argv[1].split(',')): return True
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True); pg = br.new_page(viewport={"width": 1280, "height": 900})
        pg.add_init_script(INIT); pg.goto((R / "tests/mock.html").as_uri()); pg.evaluate(setup)
        B.Bot.RETRY = (2, 3, 4, 5); B.Bot.REST = 5; B.Bot.slot_file = Path(tempfile.mkdtemp()) / 'slot.txt'; B.Bot.kept_file = B.Bot.slot_file.with_name('targets.json'); B.Bot.temple_file = B.Bot.slot_file.with_name('temple.json'); B.Bot.cave_file = B.Bot.slot_file.with_name('cave.json'); ctl = B.Control(); lines = []; ctl.log = lambda t, alert=False: lines.append(t)
        c = copy.deepcopy(cfg or CFG); c["url"] = pg.url; b = B.Bot(c, ctl, pg); t0 = time.time(); orig = pg.wait_for_timeout; st = {}
        def tick(ms):
            orig(ms)
            if during: during(pg, ctl, st, time.time() - t0, lines)
            if time.time() - t0 > limit or pg.evaluate(until): ctl.stop.set()
        pg.wait_for_timeout = tick
        b.run(); g = pg.evaluate("G"); br.close()
    ok = check(g, lines, st, ctl)
    print("PASS" if ok else "FAIL", name, f"{time.time()-t0:.0f}s"); 
    if not ok: print("   ", g, *lines, sep="\n    ")
    return ok

def owner(pg, ctl, st, t, lines):
    if t > 6 and "a" not in st: ctl.paused.set(); st["a"] = 1
    if t > 7.5 and "n" not in st: st["n"] = pg.evaluate("G.log.length+document.querySelector('#modal-layer').childElementCount")
    if t > 12 and "m" not in st: st["m"] = pg.evaluate("G.log.length+document.querySelector('#modal-layer').childElementCount"); ctl.paused.clear(); ctl.resume.set()
def touch(pg, ctl, st, t, lines):
    if t > 6 and "a" not in st: st["a"] = 1; pg.mouse.click(640, 700)
def leave(js):
    """เจ้าของแตะจอ ทิ้งหน้าเกมไว้ในสภาพ js แล้วเดินจากไป"""
    def f(pg, ctl, st, t, lines):
        if t > 6 and "a" not in st: st["a"] = 1; pg.mouse.click(640, 700); pg.evaluate(js)
    return f
def change(pg, ctl, st, t, lines):
    if t > 6 and "a" not in st: st["a"] = 1; ctl.new_cfg = {**CFG, "farm_map": "dark_fog", "bosses": ["snow"]}
RING = {**CFG, "farm_mode": "material", "bosses": ["snow", "dark_fog"]}
C = {"center": {**CFG, "bosses": ["death_valley"], "leave_before_seconds": 30}, "late_spot": {**CFG, "bosses": ["death_valley"]}, "boss_only": {**CFG, "bosses": ["death_valley"]}, "lock_boss": {**CFG, "bosses": ["death_valley"]}, "lock_fails": {**CFG, "bosses": ["death_valley"]}, "menu_hidden": {**CFG, "bosses": ["death_valley"]}, **{k: {**CFG, "blessing": "town_light"} for k in ("bless", "bless_active", "bless_keep", "bless_poor", "bless_touch", "bless_tap", "bless_hidden")},
     **{k: {**CFG, "temple_level": "hard"} for k in ("temple_win", "temple_used", "temple_party", "temple_locked")},
     "mat_fog": {**RING, "craft": ["warlord_ancient_ring"]}, "mat_done": {**RING, "craft": ["warlord_ancient_ring"]},
     "back_mobs": {**CFG, "farm_mobs": ["Gravebone Scorpion"]}, "mobs": {**CFG, "farm_mobs": ["Gravebone Scorpion", "Dread Abyss Knight"]}}
def at(sec, js):
    def f(pg, ctl, st, t, lines):
        if t > sec and "a" not in st: st["a"] = 1; pg.evaluate(js)
    return f
def resize(pg, ctl, st, t, lines):
    def win(**b):
        c = st["c"]; w = c.send("Browser.getWindowForTarget")
        if b: c.send("Browser.setWindowBounds", {"windowId": w["windowId"], "bounds": b})
        return c.send("Browser.getWindowForTarget")["bounds"]
    if "c" not in st: st["c"] = pg.context.new_cdp_session(pg); st["home"] = win()
    if t > 5 and "a" not in st: st["small"] = win(width=700, height=500, left=200, top=100); st["a"] = 1; ctl.reset_screen.set()
    if t > 8 and "b" not in st: st["r1"] = win(); st["b"] = 1; ctl.paused.set(); win(windowState="minimized")
    if t > 9 and "d" not in st: st["d"] = 1; st["min"] = win(); ctl.reset_screen.set()
    if t > 11 and "r2" not in st: st["r2"] = win()
BACK = "G.spawn.jungle=Date.now()+30e3"
came_back = lambda g, l, s, c: g["chest"] == 1 and "ทำต่อ" in l and not any("ติดปัญหา" in x or "พักการทำงาน" in x for x in l)
CASES = [
 ("back_window", BACK, "G.chest>0", came_back, 50),
 ("back_chat", BACK, "G.chest>0", lambda *a: came_back(*a) and a[2]["chat"] == "hi", 50),
 ("back_channel", BACK, "G.chest>0", lambda g, *a: came_back(g, *a) and g["log"].count("ch 3") == 1, 50),
 ("back_dungeon", BACK, "G.chest>0", came_back, 50),
 ("back_mobs", "0", "false", lambda g, l, s, c: "ทำต่อ" in l and "Gravebone Scorpion" in g["targets"]["death_valley"], 22),
 ("rest_retry", "sessionStorage.frozen=1", "G.gold>1003000", lambda g, l, s, c: any("พักการทำงาน" in x for x in l) and not c.paused.is_set(), 75),
 ("bless", "0", "G.bless&&G.map==='death_valley'&&G.auto&&G.gold>971000", lambda g, l, s, c: g["log"].count("bless town_light") == 1 and any("รับบัฟ Gold +10%" in x for x in l), 35),
 ("bless_active", "G.bless=Date.now()+9e3;G.blessTown='fire'", "G.bless>Date.now()+1e6&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("bless town_light") == 1 and any("ยังมีบัฟ ATK" in x for x in l), 45),
 ("bless_keep", "G.bless=Date.now()+1200e3", "false", lambda g, l, s, c: "go town_light" not in g["log"], 14),
 ("bless_poor", "G.gold=520000", "false", lambda g, l, s, c: "go town_light" not in g["log"] and any("ยังไม่ไปรับบัฟ" in x for x in l), 14),
 ("auto_update", "0", "false", lambda g, l, s, c: c.restart.is_set() and any("กำลังอัปเดตเป็นรุ่น 9.9" in x for x in l), 25),
 ("lock_boss", "G.blind=1;G.bx=3000;G.by=1500;G.spawn={death_valley:Date.now()+20e3}", "G.chest>0&&G.gold>1016000", lambda g, l, s, c: g["hits"] == 1 and g["log"].count("route death_valley") == 1 and any("ล็อกเป้า" in x for x in l) and any("ได้ MVP" in x for x in l), 45),
 ("lock_fails", "G.blind=1;G.immune=1;G.bx=3000;G.by=1500;G.spawn={death_valley:Date.now()+20e3}", "false", lambda g, l, s, c: g["hits"] >= 3 and g["log"].count("route death_valley") >= 4 and not any("ติดปัญหา" in x for x in l), 75),
 ("boss_only", "G.targets.death_valley=['Bloodwing Gargoyle'];G.spawn={death_valley:Date.now()+20e3};G.drift=1", "false", lambda g, l, s, c: not g.get("stray") and g["log"].count("route death_valley") == 2 and g["targets"]["death_valley"] == ["Bloodwing Gargoyle", "Gorath, Doom Colossus"] and not B.Bot.kept_file.read_text(encoding="utf8").strip("{}"), 42),
 ("center", "G.spawn={death_valley:Date.now()+24e3};let o=W.boss;W.boss=()=>{if(cd('death_valley')!=='ACTIVE')G.at=[G.x,G.y];o()}", "G.chest>0", lambda g, l, s, c: abs(g["at"][0] - 2600) < 200 and abs(g["at"][1] - 1500) < 200 and g["chest"] == 1, 45),
 ("late_spot", "G.nospot=5;G.spawn={death_valley:Date.now()+15e3}", "G.chest>0", lambda g, l, s, c: g["early"] == 5 and g["chest"] == 1 and not any("ติดปัญหา" in x for x in l), 32),
 ("menu_hidden", "document.querySelector('[data-window=inventory]').style.display='none';G.spawn={death_valley:Date.now()+20e3}", "G.chest>0", lambda g, l, s, c: g["chest"] == 1 and not any("ติดปัญหา" in x for x in l), 45),
 ("bless_tap", "G.tap=2", "G.bless&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("bless town_light") == 1 and not any("ติดปัญหา" in x for x in l), 25),
 ("bless_hidden", "G.bless=Date.now()+1200e3;G.hide=1;setTimeout(()=>G.hide=0,8e3)", "false", lambda g, l, s, c: "go town_light" not in g["log"], 18),
 ("bless_touch", "G.touch=1;G.lag=1", "G.bless&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("bless town_light") == 1 and "ทำต่อ" in l, 55),
 ("reset_screen", "0", "false", lambda g, l, s, c: s["small"]["width"] == 700 and s["min"]["windowState"] == "minimized" and s["r1"] == s["home"] == s["r2"] and g["loads"] == 0 and sum("คืนขนาดหน้าจอเริ่มต้น" in x for x in l) == 2, 13),
 ("mat_fog", "0", "G.map==='dark_fog'&&G.auto&&G.gold>1002000", lambda g, l, s, c: g["targets"]["dark_fog"] == ["Abyss Veil Cultist", "Morthane, Nocturne Reaper"] and any("ยังขาด" in x for x in l) and any("Viridrax แต่ยังไม่ได้ติ๊ก" in x for x in l) and any("ต้องหาเอง: Ring Forge Stone" in x for x in l), 25),
 ("mat_done", "G.bag={'ผลึกหมอกรัตติกาล':9,'ดวงวิญญาณภูตหมอก':3,'Glacial Sigil':1,'Ring Forge Stone':2};G.chest=1", "G.map==='death_valley'&&G.auto&&G.gold>1002000", lambda g, l, s, c: any("วัตถุดิบครบ" in x for x in l), 20),
 ("mobs", "0", "G.auto&&G.gold>1002000", lambda g, l, s, c: g["targets"]["death_valley"] == ["Gravebone Scorpion", "Dread Abyss Knight", "Gorath, Doom Colossus"], 20),
 ("keep_targets", "0", "G.auto&&G.gold>1002000", lambda g, l, s, c: g["targets"]["death_valley"] == ["Bloodwing Gargoyle", "Gorath, Doom Colossus"], 20),
 ("re_restart", "0", "G.enters>0&&G.auto", lambda g, l, s, c: g["enters"] == 1 and "DELETE" not in g["log"] and "เข้าเกมแล้ว" in l, 40),
 ("re_other_screen", "0", "false", lambda g, l, s, c: c.paused.is_set() and g["loads"] == 0 and any("หน้าจออื่น" in x for x in l), 14),
 ("re_password", "0", "false", lambda g, l, s, c: g["enters"] == 0 and g["loads"] >= 1 and any("ล็อกอินเอง" in x for x in l) and not c.paused.is_set(), 18),
 ("new_settings", "0", "G.map==='dark_fog'&&G.auto", lambda g, l, s, c: "ใช้การตั้งค่าใหม่แล้ว" in l and g["map"] == "dark_fog", 30),
 ("boss_win", "G.spawn.jungle=Date.now()+20e3", "G.chest>0&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("route jungle") == 1 and "early" not in g["log"] and any("ได้ MVP" in x and "Viridrax Relic Chest +1" in x for x in l)),
 ("boss_lose_travel", "G.win=false;G.premium=false;G.spawn.snow=Date.now()+15e3", "G.log.includes('route snow')&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: any("ไม่ได้ MVP" in x for x in l)),
 ("potions", "G.hp=20;G.mp=30", "G.buys.length>1&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["buys"] == [["potion_large", 300], ["greater_mana_potion", 300]] and g["spendOther"] == 0),
 ("potions_poor", "G.hp=20;G.gold=100000", "G.log.includes('go town_dark')&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["buys"] == [] and any("ไม่ได้ซื้อ" in x for x in l)),
 ("stuck_then_halt", "sessionStorage.frozen=1", "false", lambda g, l, s, c: any("เปิด AUTO ใหม่" in x for x in l) and any("วาร์ปกลับ" in x for x in l) and any("โหลดเกมใหม่" in x for x in l) and any("พักการทำงาน" in x for x in l) and not c.paused.is_set(), 50),
 ("owner_button", "G.spawn.jungle=Date.now()+18e3", "G.chest>0", lambda g, l, s, c: s["n"] == s["m"] and "ทำต่อ" in l),
 ("owner_touch", "0", "false", lambda g, l, s, c: "พักให้เจ้าของใช้จอ" in l and "ทำต่อ" in l, 16),
 ("wrong_channel", "document.querySelector('#map-channel').textContent='CH 1'", "false", lambda g, l, s, c: any("แชแนล" in x for x in l) and g["log"] == [], 4),
]
day = lambda: json.loads(B.Bot.temple_file.read_text(encoding="utf8")) if B.Bot.temple_file.exists() else {}
CASES += [
 ("temple_win", "templeMock()", "G.T.entered&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["T"]["entered"] == 1 and g["T"]["level"] == "hard" and g["T"]["hits"] == 0 and g["T"]["door"] == "calm" and g["T"]["auto"] and day()["done"] and day()["tries"] == 1 and not any("ติดปัญหา" in x for x in l), 60),
 ("temple_used", "templeMock({used:1})", "false", lambda g, l, s, c: g["T"]["entered"] == 0 and day()["done"] and g["log"].count("go capital") == 1 and g["map"] == "death_valley", 25),
 ("temple_party", "templeMock({party:1})", "false", lambda g, l, s, c: g["T"]["entered"] == 0 and not day().get("done") and g["log"].count("go capital") == 1 and g["map"] == "death_valley", 25),
 ("temple_locked", "templeMock({why:{hard:'ต้อง Lv.100'}})", "false", lambda g, l, s, c: g["T"]["entered"] == 0 and any("ต้อง Lv.100" in x for x in l) and g["map"] == "death_valley", 25),
 ("temple_friends", "templeMock({inside:1})", "G.T.door&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["T"]["entered"] == 0 and g["T"]["hits"] == 0 and any("ชนะ" in x for x in l) and not any("ติดปัญหา" in x for x in l), 45),
]
CASES += [
 ("giant_win", "giantMock({fold:1})", "G.N.closed&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: (n := g["N"]) and n["locks"] >= 3 and n["early"] < n["locks"] and n["broke"] == 0 and n["pots"] > 0 and any("บอสยักษ์จบ: เราทำดาเมจ" in x and "ตาย 1 ครั้ง" in x for x in l) and not any("ติดปัญหา" in x for x in l), 90),
 ("giant_early", "giantMock({wait:900})", "false", lambda g, l, s, c: "go snow" not in g["log"] and not any("บอสยักษ์" in x for x in l), 14),
 ("giant_off", "giantMock({wait:5})", "false", lambda g, l, s, c: "go snow" not in g["log"], 14),
]
C["giant_off"] = {**CFG, "giant_boss": False}
CASES += [
 ("cave_win", "caveMock()", "G.C.runs===2&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["C"]["opened"] == 2 and g.get("bossOn") and g["C"]["level"] == "hard" and g["C"]["hits"] == 0 and sum("ถ้ำเขาวงกต: ชนะ" in x for x in l) == 2 and not any("ติดปัญหา" in x for x in l), 90),
 ("cave_used", "caveMock({left:0})", "false", lambda g, l, s, c: g["C"]["runs"] == 0 and g["log"].count("go origin") == 1 and g["map"] == "death_valley" and any("หมดแล้ว" in x for x in l), 25),
 ("cave_party", "caveMock({party:3})", "false", lambda g, l, s, c: g["C"]["runs"] == 0 and g["log"].count("go origin") == 1 and g["map"] == "death_valley", 25),
]
C.update({k: {**CFG, "cave_level": "hard"} for k in ("cave_win", "cave_used", "cave_party")})
CASES += [
 ("mini_boss", "G.spawn={'snow#m':Date.now()+15e3}", "G.chest>0&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("route snow#m") == 1 and g["targets"]["snow"] == ["Glacier Mammoth"] and not g.get("stray") and any("Glacier Mammoth" in x and "ออกไปรอ" in x for x in l) and not any("ติดปัญหา" in x for x in l), 45),
 ("isle_boss", "G.spawn={'astral_isles#2':Date.now()+15e3}", "G.chest>0&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("route astral_isles#2") == 1 and g["targets"]["astral_isles"] == ["Lunareth, Nine-Tailed Moon"] and not any("ติดปัญหา" in x for x in l), 45),
 ("two_bosses", "G.spawn={snow:Date.now()+15e3,'snow#m':Date.now()+15e3}", "G.chest>1&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("route snow") == 1 and g["log"].count("route snow#m") == 1 and not g.get("stray"), 60),
 ("isle_farm", "0", "G.auto&&G.gold>1003000&&G.map==='astral_isles'", lambda g, l, s, c: g["log"].count("isle 9") == 1 and "gate 0" in g["log"] and g["targets"]["astral_isles"] == ["Void Manta", "Astral Templar"] and not any("ติดปัญหา" in x for x in l), 40),
]
C.update({"mini_boss": {**CFG, "bosses": ["snow#m"]}, "isle_boss": {**CFG, "bosses": ["astral_isles#2"]}, "two_bosses": {**CFG, "bosses": ["snow", "snow#m"]},
          "isle_farm": {**CFG, "farm_map": "astral_isles", "farm_mobs": ["Void Manta", "Astral Templar"]}})
CASES += [
 ("weak_wait", "G.spawn={snow:Date.now()+15e3};G.rest=20", "G.chest>0&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("route snow") == 2 and g["log"].count("left snow") == 1 and g["log"].count("go death_valley") >= 2 and sum("ถอยไปฟาร์มรอให้หมด" in x for x in l) == 1 and not g.get("stray") and not any("ติดปัญหา" in x for x in l), 75),
 ("weak_short", "G.spawn={snow:Date.now()+15e3};G.rest=4", "G.chest>0&&G.map==='death_valley'&&G.auto", lambda g, l, s, c: g["log"].count("route snow") == 1 and not any("ถอยไปฟาร์มรอ" in x for x in l), 50),
]
C.update({k: {**CFG, "bosses": ["snow"]} for k in ("weak_wait", "weak_short")})
CASES += [("farm_only", "G.spawn={death_valley:Date.now()-1e3,snow:Date.now()+5e3}", "G.auto&&G.gold>1004000&&G.map==='death_valley'",
           lambda g, l, s, c: not any(x.startswith("route") for x in g["log"]) and "Gorath" not in str(g["targets"].get("death_valley")) and not any("ติดปัญหา" in x or "ออกไปรอ" in x for x in l), 40)]
C["farm_only"] = {**CFG, "bosses": []}
if __name__ == "__main__":
    def chat(pg, ctl, st, t, lines):
        leave("W.boss();document.querySelector('#chat-input').focus();document.querySelector('#chat-input').value='hi'")(pg, ctl, st, t, lines)
        st["chat"] = pg.evaluate("document.querySelector('#chat-input').value")
    def thaw(pg, ctl, st, t, lines):
        if any("พักการทำงาน" in x for x in lines): pg.evaluate("sessionStorage.frozen=''")
    D = {"back_window": leave("mail()"), "back_chat": chat, "back_channel": leave("document.querySelector('#map-channel').textContent='CH 1'"),
         "back_dungeon": leave("document.querySelector('#map-channel').textContent=''"), "back_mobs": leave("G.targets.death_valley=['Bloodwing Gargoyle']"),
         "rest_retry": thaw, "owner_button": owner, "owner_touch": touch, "new_settings": change, "reset_screen": resize,
         "auto_update": lambda pg, ctl, st, t, lines: setattr(ctl, "update", "9.9") if t > 6 else None,
         "re_restart": at(6, "kick('เซิร์ฟเวอร์รีสตาร์ทแล้ว · เข้าเกมใหม่ได้เลย','hall')"),
         "re_other_screen": at(6, "kick('บัญชีนี้เข้าสู่ระบบจากหน้าจอใหม่ · หน้าจอเดิมถูกออกจากเกมแล้ว','hall')"),
         "re_password": at(6, "kick('เซิร์ฟเวอร์รีสตาร์ทแล้ว','login')")}
    r = [case(n, s, u, c, *(rest or [60]), during=D.get(n), cfg=C.get(n)) for n, s, u, c, *rest in CASES]
    sys.exit(0 if all(r) else 1)
