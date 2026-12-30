"""ส่วนตัดสินใจล้วน ๆ ไม่ยุ่งกับเบราว์เซอร์ จึงทดสอบแยกได้"""
import json
import re
from pathlib import Path

MAPS = {
    "origin": "ทุ่งกำเนิด", "harbor": "ท่าเรือโจรสลัด", "lava": "ปล่องลาวา",
    "snow": "ภูเขาหิมะ", "jungle": "ป่าดงดิบ", "dark_fog": "หมอกมืดมรณะ",
    "death_valley": "หุบเขามรณะ", "spirit_lake": "ทะเลสาบภูติ",
    "abandoned_mine": "เหมืองร้าง", "ruined_castle": "ปราสาทร้าง",
    "capital": "นครหลวงแห่งธาตุ", "town_water": "เมืองวารี", "town_fire": "เมืองอัคนี",
    "town_wind": "เมืองวายุ", "town_dark": "เมืองรัตติกาล", "town_earth": "เมืองปฐพี",
    "town_light": "เมืองประภา", "astral_isles": "หมู่เกาะดาราลอยฟ้า",
}
BOSS_MAPS = {
    "origin": "Elderroot", "harbor": "Kraken", "lava": "Magma Titan", "snow": "Ymir",
    "jungle": "Viridrax", "dark_fog": "Morthane", "death_valley": "Gorath",
    "spirit_lake": "Miralune", "abandoned_mine": "Ferrumax", "ruined_castle": "Vhalzor",
    # รหัสบนกระดานบอส: แมพ, แมพ#2 = บอสตัวที่สองของแมพ, แมพ#m = มินิบอส
    "astral_isles": "Astraeon", "astral_isles#2": "Lunareth", "astral_isles#3": "Solgrave",
    "origin#m": "Mosshorn", "harbor#m": "Barnacle King", "lava#m": "Cinder Salamander", "snow#m": "Glacier Mammoth",
    "jungle#m": "Emerald Fang", "dark_fog#m": "Lantern Widow", "death_valley#m": "Skullhorn Rhino", "spirit_lake#m": "Koi Empress",
    "abandoned_mine#m": "Ironclaw Mole", "ruined_castle#m": "Headless Executioner",
    "astral_isles#m": "Comet Griffin", "astral_isles#m2": "Chrono Minotaur",
}
FARM_MAPS = [b for b in BOSS_MAPS if "#" not in b]

# หมู่เกาะดาราลอยฟ้า: วาร์ปเข้ามาจะอยู่ท่าเรือซึ่งไม่มีมอน ต้องต่อมินิเกท (ฟรี) ไปเกาะที่มอนอยู่
ISLES = ["ท่าเรือเมฆา", "ทุ่งดอกไม้ดารา", "ป่าคริสตัล", "วิหารจันทรา", "ผาอสนีบาต", "เตาหลอมสุริยัน",
         "สุสานมังกรฟ้า", "หอสมุดกาลเวลา", "ธารสุญญะ", "บัลลังก์ดารา"]
ISLE_AT = [(1500, 4680), (3720, 2080), (3640, 7220), (5760, 4640), (8080, 1960), (7980, 7280),
           (10160, 4620), (12420, 2060), (12340, 7220), (14480, 4660)]
ISLE_MOBS = {1: ["Starbloom Stag"], 2: ["Crystal Scarab"], 3: ["Moon Temple Guardian", "Crystal Scarab"], 4: ["Thunder Roc"],
             5: ["Sunforge Centurion"], 6: ["Fallen Sky Drake", "Sunforge Centurion"], 7: ["Hourglass Sage"],
             8: ["Void Manta"], 9: ["Astral Templar", "Void Manta"]}
DATA = json.loads((Path(__file__).parent / "recipes.json").read_text(encoding="utf8"))
MATERIALS, BOSS_NAMES, MOBS = DATA["materials"], DATA["boss_names"], DATA["mobs"]
RECIPES = {r["id"]: r for line in DATA["lines"].values() for r in line["recipes"]}
TOWNS = [m for m in MAPS if m.startswith("town_")]

BLESSINGS = {                        # พรเมือง 30 นาที (ผล, ราคา Gold)
    "town_light": ("Gold +10%", 30000), "town_water": ("EXP +10%", 20000),
    "town_fire": ("ATK/MATK +10%", 25000), "town_wind": ("ความเร็ว +12%", 20000),
    "town_dark": ("คริติคอล +6%", 30000), "town_earth": ("DEF +15%", 25000),
}

DEFAULT = {'url': 'https://eleorigins.online/play',
 'channel': 3,
 'bosses': ['jungle', 'death_valley', 'dark_fog', 'snow'],
 'farm_mode': 'gold',
 'farm_map': 'death_valley',
 'farm_mobs': [],
 'craft': [],
 'max_mob_level': 99,
 'blessing': '',
 'temple_level': '',
 'giant_boss': True,
 'cave_level': '',
 'leave_before_seconds': 150,
 'owner_idle_seconds': 30,
 'stuck_seconds': 180,
 'potions': {'auto_buy': True,
             'town': 'town_dark',
             'hp_item': 'potion_large',
             'mp_item': 'greater_mana_potion',
             'minimum': 100,
             'amount': 300,
             'max_gold_per_trip': 250000,
             'keep_gold': 500000}}


def boss_map(boss):
    """รหัสบอสบนกระดาน -> แมพที่ต้องวาร์ปไป"""
    return boss.split("#")[0]


def isle_of(pos):
    """เกาะที่ยืนอยู่"""
    return min(range(len(ISLE_AT)), key=lambda i: (pos[0] - ISLE_AT[i][0]) ** 2 + (pos[1] - ISLE_AT[i][1]) ** 2)


def isle_for(mobs):
    """เกาะที่มีมอนที่เลือกมากที่สุด เท่ากันเอาเกาะที่ไม่มีมอนอื่นปน ไม่ได้เลือกมอนเลย = เกาะที่ง่ายที่สุด"""
    return max(ISLE_MOBS, key=lambda i: (len(set(mobs) & set(ISLE_MOBS[i])), -len(ISLE_MOBS[i]), -i))


def map_id(name):
    name = (name or "").strip()
    return next((k for k, v in MAPS.items() if name and name.startswith(v)), None)


def parse_countdown(text):
    """'ACTIVE' -> 0, 'SPAWN 10:23' -> 623, อ่านไม่ออก -> None"""
    text = text or ""
    if "ACTIVE" in text:
        return 0
    m = re.search(r"(?:(\d+):)?(\d+):(\d\d)", text)
    return int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3]) if m else None


class Schedule:
    """จำเวลาเกิดของบอสจากกระดาน แล้วเลือกตัวที่ควรไป"""

    def __init__(self, order):
        self.order = list(order)     # ตัวหน้าสำคัญกว่า
        self.spawn = {}              # map -> เวลาเกิด (วินาที epoch)
        self.skip_until = {}
        self.read_at = 0

    def update(self, board, now):
        got = False
        for m in self.order:
            s = parse_countdown(board.get(m))
            if s is not None:
                self.spawn[m] = now + s
                got = True
        if got:
            self.read_at = now

    def skip(self, m, until):
        self.skip_until[m] = until

    def next(self, now):
        c = [(self.spawn[m], m) for m in self.order
             if m in self.spawn and self.skip_until.get(m, 0) <= now]
        return min(c)[::-1] if c else None

    def due(self, now, lead):
        """บอสที่ต้องออกไปตอนนี้ ถ้าชนกันเลือกตามลำดับความสำคัญ"""
        for m in self.order:
            if m in self.spawn and self.skip_until.get(m, 0) <= now and self.spawn[m] - now <= lead:
                return m
        return None


class FarmWatch:
    """ทองไม่ขึ้นหรือยืนนิ่งครบเวลาที่ตั้ง = ไม่ได้ฟาร์ม"""

    def __init__(self, limit):
        self.limit = limit
        self.reset(0, None, None)

    def reset(self, now, gold, pos):
        self.gold, self.gold_at = gold, now
        self.pos, self.pos_at = pos, now
        self.healthy = False         # True เมื่อเห็นทองขึ้นจริงแล้ว

    def feed(self, now, gold, pos):
        if self.gold is None:
            self.reset(now, gold, pos)
            return None
        if gold > self.gold:
            self.gold_at, self.healthy = now, True
        self.gold = gold
        if pos != self.pos:
            self.pos, self.pos_at = pos, now
        if now - self.gold_at >= self.limit:
            return "ทองไม่ขึ้น"
        if now - self.pos_at >= self.limit:
            return "ยืนนิ่ง"
        return None


def missing(craft, bag):
    """ของที่ยังขาดของทุกชิ้นที่เลือกรวมกัน {รหัสวัตถุดิบ: จำนวน}"""
    need = {}
    for i in craft:
        for m, n in RECIPES[i]["items"].items():
            need[m] = need.get(m, 0) + n
    short = {m: n - bag.get(MATERIALS[m]["name"], 0) for m, n in need.items()}
    return {m: n for m, n in short.items() if n > 0}


def best_farm(short, max_level):
    """เลือกมอนที่ดรอปของซึ่งต้องฆ่านานที่สุดก่อน คืน (แมพ, มอน, รหัสวัตถุดิบ) หรือ None"""
    plan = None
    for m, n in short.items():
        src = [s for s in MATERIALS[m]["sources"] if not s["boss"] and s["level"] <= max_level]
        if src:
            s = max(src, key=lambda s: s["rate"])
            if plan is None or n / s["rate"] > plan[0]:
                plan = (n / s["rate"], s["map"], s["monster"], m)
    return plan[1:] if plan else None


def needed_bosses(short):
    """แมพบอสที่ดรอปของซึ่งหาจากมอนทั่วไปไม่ได้"""
    return {s["map"] for m in short for s in MATERIALS[m]["sources"]
            if all(x["boss"] for x in MATERIALS[m]["sources"])}


def describe(short):
    return " · ".join(f"{MATERIALS[m]['name']} ×{n}" for m, n in short.items())


def plan_purchase(have, minimum, amount, price, gold, keep, budget):
    """คืนจำนวนขวดที่ซื้อได้จริง (0 = ไม่ซื้อ)"""
    if have >= minimum or price <= 0:
        return 0
    money = min(budget, gold - keep)
    return max(0, min(amount, 999, money // price))


def validate(cfg):
    e = []
    b = cfg.get("bosses") or []
    if not b:
        e.append("ต้องเลือกบอสอย่างน้อย 1 ตัว (bosses)")
    e += [f"ไม่รู้จักแมพบอส: {m}" for m in b if m not in BOSS_MAPS]
    if cfg.get("farm_map") not in FARM_MAPS:
        e.append(f"ไม่รู้จักแมพฟาร์ม: {cfg.get('farm_map')}")
    if cfg.get("farm_mode") not in ("gold", "material"):
        e.append("ต้องเลือกว่าจะฟาร์มทองหรือวัตถุดิบ")
    names = {x["name"] for x in MOBS.get(cfg.get("farm_map"), [])}
    e += [f"แมพฟาร์มนี้ไม่มี {n}" for n in cfg.get("farm_mobs") or [] if n not in names]
    craft = cfg.get("craft") or []
    if cfg.get("farm_mode") == "material" and not craft:
        e.append("ฟาร์มวัตถุดิบต้องเลือกชิ้นที่อยากคราฟอย่างน้อย 1 ชิ้น")
    e += [f"ไม่รู้จักสูตร: {i}" for i in craft if i not in RECIPES]
    if not isinstance(cfg.get("max_mob_level"), int) or cfg["max_mob_level"] < 1:
        e.append("เลเวลมอนสูงสุดต้องเป็นตัวเลขตั้งแต่ 1 ขึ้นไป")
    if cfg.get("blessing") and cfg["blessing"] not in BLESSINGS:
        e.append(f"ไม่รู้จักเมืองรับบัฟ: {cfg['blessing']}")
    if cfg.get("temple_level") not in (None, "", "easy", "normal", "hard"):
        e.append(f"ไม่รู้จักระดับวิหาร: {cfg['temple_level']}")
    if cfg.get("cave_level") not in (None, "", "easy", "normal", "hard"):
        e.append(f"ไม่รู้จักระดับถ้ำเขาวงกต: {cfg['cave_level']}")
    p = cfg.get("potions", {})
    if p.get("town") not in TOWNS:
        e.append(f"ไม่รู้จักเมืองซื้อยา: {p.get('town')}")
    for k in ("minimum", "amount", "max_gold_per_trip", "keep_gold"):
        if not isinstance(p.get(k), int) or p[k] < 0:
            e.append(f"potions.{k} ต้องเป็นจำนวนเต็มไม่ติดลบ")
    if not isinstance(cfg.get("channel"), int):
        e.append("channel ต้องเป็นตัวเลข")
    for k in ("leave_before_seconds", "owner_idle_seconds", "stuck_seconds"):
        if not isinstance(cfg.get(k), int) or cfg[k] < 5:
            e.append(f"{k} ต้องเป็นตัวเลขตั้งแต่ 5 ขึ้นไป")
    return e
