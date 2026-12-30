"""หน้าต่างควบคุมและหน้าตั้งค่า"""
import json
import re
import subprocess
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk
from urllib.parse import urlencode

import update
from logic import BLESSINGS, BOSS_MAPS, DATA, FARM_MAPS, MAPS, MOBS, RECIPES, TOWNS, boss_map, validate

LEVELS = {"origin": 20, "harbor": 24, "lava": 32, "snow": 45, "jungle": 70, "dark_fog": 90,
          "death_valley": 99, "spirit_lake": 120, "abandoned_mine": 140, "ruined_castle": 150, "astral_isles": 200, "astral_isles#2": 170, "astral_isles#3": 185,
          "origin#m": 14, "harbor#m": 22, "lava#m": 30, "snow#m": 42, "jungle#m": 62, "dark_fog#m": 82, "death_valley#m": 97,
          "spirit_lake#m": 112, "abandoned_mine#m": 134, "ruined_castle#m": 149, "astral_isles#m": 162, "astral_isles#m2": 191}
HP = {"potion_small": "Scarlet (120 HP)", "potion_medium": "Crimson (360 HP)", "potion_large": "Royal (900 HP)",
      "celestial_health_elixir": "Celestial (2,500 HP)"}
MP = {"mana_potion": "Azure (90 MP)", "greater_mana_potion": "Royal (260 MP)", "celestial_mana_elixir": "Celestial (750 MP)"}
PIECES = {"weapon": "อาวุธ", "armor": "เกราะ", "helmet": "หมวก", "gloves": "ถุงมือ", "boots": "รองเท้า",
          "necklace": "สร้อย", "ring": "แหวน", "shield": "โล่"}
FONT = ("Tahoma", 10)


ISSUES = "https://github.com/ArtecskY/testelement-project/issues/new"


LINK = 4000             # ลิงก์ยาวกว่านี้ GitHub ขึ้น error 500 ถ้ายังไม่ได้ล็อกอิน
FULL_LOG = 300          # จำนวนบรรทัดล่าสุดที่ส่งไปกับการแจ้งบั๊ก
PASTE = "**ส่งข้อความเต็มด้วย: คลิกท้ายช่องนี้แล้วกด Ctrl+V** (คัดลอกไว้ให้แล้ว)"
PRIVATE = ((re.compile(r"([A-Za-z]:[\\/]+Users[\\/]+)[^\\/\r\n]+", re.I), r"\1***"),       # ชื่อผู้ใช้ Windows
           (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "***@***"),
           (re.compile(r"(https?://[^\s?#]+)[?#]\S+"), r"\1?***"),
           (re.compile(r"\b(?=[\w-]*\d)[A-Za-z0-9_-]{24,}(?:\.[A-Za-z0-9_-]+)*"), "***"))    # รหัสยาวๆ เช่น token


def clean(text):
    """ตัดข้อมูลส่วนตัวออกก่อนส่ง เพราะหน้า GitHub เป็นสาธารณะ"""
    for rule, new in PRIVATE:
        text = rule.sub(new, text)
    return text.replace("`" * 3, "'" * 3)


def report(kind, text, log):
    """ข้อความแจ้งปัญหา คืน (หัวข้อ, เนื้อหา, ลิงก์, log เต็ม) ไม่มีไฟล์ตั้งค่าหรือข้อมูลล็อกอิน
    ลิงก์ GitHub ยาวได้จำกัด จึงใส่แค่ log ท้ายๆ ส่วน log เต็มให้วางเอง"""
    title = f"[{kind}] {text.splitlines()[0][:80]}"
    head = f"{text}\n\nรุ่น {update.current()['version']}\n"
    lines = clean("\n".join(log.splitlines()[-FULL_LOG:]))[-50000:].splitlines() if kind == "บั๊ก" else []

    def block(part):
        return "\n```\n" + "\n".join(part) + "\n```\n" if part else ""

    full = f"\n<details><summary>log {len(lines)} บรรทัดล่าสุด</summary>\n{block(lines)}\n</details>\n" if lines else ""
    short, start, clip = lines[-40:], head, full
    while True:
        body = start + block(short) + (f"\n{PASTE}\n" if clip else "")
        link = f"{ISSUES}?{urlencode({'title': title, 'body': body})}"
        if len(link) < LINK:
            return title, head + full, link, clip
        if short:
            short = short[1:]
        else:                                   # ข้อความที่พิมพ์เองยาวเกิน ให้วางทั้งหมดแทน
            text = text[:len(text) * 3 // 4]
            start, clip = f"{text}...\n\n", head + full


def to_clip(text):
    """คัดลอกผ่าน clip ของ Windows เพราะคลิปบอร์ดของ Tk 9 แครชได้ในบางจังหวะ"""
    subprocess.run("clip", input=text.encode("utf-16"), check=True, timeout=10, creationflags=0x08000000)


class Report(tk.Toplevel):
    def __init__(self, root, log):
        super().__init__(root)
        self.log = log
        self.title("แจ้งปัญหา / อยากได้อะไรเพิ่ม")
        self.attributes("-topmost", True)
        self.kind = tk.StringVar(self, "บั๊ก")
        row = tk.Frame(self)
        row.pack(anchor="w", padx=12, pady=(10, 0))
        for k in ("บั๊ก", "อยากได้เพิ่ม"):
            tk.Radiobutton(row, text=k, variable=self.kind, value=k, font=FONT).pack(side="left")
        self.text = tk.Text(self, width=52, height=8, font=FONT)
        self.text.pack(padx=12, pady=6)
        tk.Label(self, font=("Tahoma", 8), justify="left", text="กดส่งแล้วเบราว์เซอร์จะเปิดหน้า GitHub ที่กรอกไว้ให้ ต้องล็อกอินแล้วกด Create เอง ถึงจะส่งจริง\n"
                 "แจ้งบั๊ก: log ล่าสุดคัดลอกไว้ให้แล้ว กด Ctrl+V ท้ายช่องข้อความในหน้านั้นด้วย\n"
                 "ทุกคนเห็นข้อความนี้ได้ อย่าใส่รหัสผ่าน (ใน log ตัดชื่อเครื่อง อีเมล และรหัสออกให้)\n"
                 "ไม่มีบัญชี GitHub: กดคัดลอก แล้วส่งให้คนที่ให้โปรแกรมมา").pack(anchor="w", padx=12)
        row = tk.Frame(self)
        row.pack(pady=10)
        self.send = tk.Button(row, text="ส่ง", bg="#7fc97f", width=12, font=FONT, command=self.submit)
        self.send.pack(side="left", padx=5)
        self.copy = tk.Button(row, text="คัดลอก", width=12, font=FONT, command=self.to_clipboard)
        self.copy.pack(side="left", padx=5)

    def make(self):
        text = self.text.get("1.0", "end").strip()
        if not text:
            messagebox.showerror("แจ้งปัญหา", "พิมพ์ก่อนว่าเจออะไร หรืออยากได้อะไร", parent=self)
            return None
        log = self.log.read_text(encoding="utf8", errors="replace") if self.log.exists() else ""
        return report(self.kind.get(), text, log)

    def submit(self):
        made = self.make()
        if made:
            try:
                if made[3]:
                    to_clip(made[3])
            except (OSError, subprocess.SubprocessError):
                pass                 # คัดลอกไม่ได้ก็ยังมี log ท้ายๆ ในลิงก์
            webbrowser.open(made[2])
            self.destroy()

    def to_clipboard(self):
        made = self.make()
        if made:
            to_clip(made[0] + "\n" + made[1])
            self.copy.config(text="คัดลอกแล้ว")


def save(path, cfg):
    """เขียนไฟล์ใหม่ให้เสร็จก่อนค่อยแทนของเดิม กันไฟล์เสียถ้าดับกลางคัน"""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


class Settings(tk.Toplevel):
    def __init__(self, root, cfg, on_save):
        super().__init__(root)
        self.title("ตั้งค่าบอท")
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.cfg, self.on_save = cfg, on_save
        p = cfg["potions"]
        cols = tk.Frame(self)
        cols.pack()
        left, right = tk.Frame(cols), tk.Frame(cols)
        left.pack(side="left", anchor="n")
        right.pack(side="left", anchor="n")

        self.order = [m for m in cfg["bosses"] if m in BOSS_MAPS]
        self.order += [m for m in BOSS_MAPS if m not in self.order]
        self.order.sort(key=lambda m: "#m" in m)
        self.picked = {m: tk.BooleanVar(self, m in cfg["bosses"]) for m in BOSS_MAPS}
        self.boss_box = self.group(left, "บอสที่จะล่า (ตัวบนมาก่อน · ไม่ติ๊กเลย = ฟาร์มอย่างเดียว)")
        self.draw_bosses()

        f = self.group(left, "บอสยักษ์บุกเมือง (ปกติ 13:00 และ 21:00)")
        self.giant = tk.BooleanVar(self, cfg["giant_boss"])
        tk.Checkbutton(f, text="ไปตีทุกรอบ ที่แมพตามเลเวลของตัวละคร", variable=self.giant).grid(row=0, column=0, columnspan=2, sticky="w")

        f = self.group(left, "เวลาและแชแนล")
        self.channel = self.number(f, 1, "แชแนล", cfg["channel"])
        self.lead = self.number(f, 2, "ออกไปรอก่อนบอสเกิด (วินาที)", cfg["leave_before_seconds"])
        self.idle = self.number(f, 3, "ทำต่อเมื่อไม่มีคนกดจอ (วินาที)", cfg["owner_idle_seconds"])
        self.stuck = self.number(f, 4, "ถือว่าไม่ได้ฟาร์มเมื่อนิ่งครบ (วินาที)", cfg["stuck_seconds"])

        f = self.group(left, "บัฟเมือง (30 นาที หมดแล้วไปรับใหม่เอง)")
        self.bless = self.choice(f, 0, "บัฟที่จะรับ", {"": "ไม่รับ", **{
            t: f"{w} · {MAPS[t]} · {c:,} G" for t, (w, c) in BLESSINGS.items()}}, cfg["blessing"])
        self.bless.box.config(width=36)

        f = self.group(left, "ดันเจี้ยน (ลงคนเดียว ระหว่างลงจะไม่ได้ไปบอส)")
        self.cave = self.choice(f, 1, "ถ้ำเขาวงกต (วันละ 2 รอบ)", {"": "ไม่ลงเอง", "easy": "ง่าย", "normal": "ปกติ", "hard": "ยาก"}, cfg["cave_level"])
        self.temple = self.choice(f, 0, "วิหารสี่ธาตุ (วันละครั้ง)", {"": "ไม่ลงเอง", "easy": "ง่าย", "normal": "ปกติ", "hard": "ยาก"}, cfg["temple_level"])

        f = self.group(right, "ฟาร์มระหว่างรอบบอส")
        self.mode = tk.StringVar(self, cfg["farm_mode"])
        for i, (k, t) in enumerate((("gold", "ฟาร์มทอง"), ("material", "ฟาร์มวัตถุดิบ"))):
            tk.Radiobutton(f, text=t, variable=self.mode, value=k, font=FONT).grid(row=0, column=i, sticky="w")
        self.farm = self.choice(f, 1, "แมพฟาร์มทอง / EXP", {m: MAPS[m] for m in FARM_MAPS}, cfg["farm_map"])
        self.farm.box.bind("<<ComboboxSelected>>", lambda e: self.draw_mobs([]))
        self.mob_box = tk.Frame(f)
        self.mob_box.grid(row=2, column=0, columnspan=2, sticky="w")
        self.draw_mobs(cfg["farm_mobs"])

        f = self.group(right, "วัตถุดิบ: เลือกชิ้นที่อยากคราฟ บอทหาของที่ขาดให้")
        self.craft = [i for i in cfg["craft"] if i in RECIPES]
        self.line = self.choice(f, 0, "สาย", {k: v["th"] for k, v in DATA["lines"].items()}, "warlord")
        self.level = self.choice(f, 1, "ขั้น", {n: f"Lv.{n}" for n in (60, 70, 80, 90, 100)}, 80)
        tk.Label(f, text="ชิ้น", font=FONT).grid(row=2, column=0, sticky="w")
        self.piece = ttk.Combobox(f, state="readonly", width=36, font=FONT)
        self.piece.grid(row=2, column=1, padx=8)
        for c in (self.line, self.level):
            c.box.bind("<<ComboboxSelected>>", lambda e: self.draw_pieces())
        self.draw_pieces()
        row = tk.Frame(f)
        row.grid(row=3, column=1, sticky="e", padx=8, pady=2)
        self.add_button = tk.Button(row, text="เพิ่ม", font=FONT, width=8, command=self.add_craft)
        self.add_button.pack(side="left", padx=4)
        tk.Button(row, text="ลบที่เลือก", font=FONT, command=self.drop_craft).pack(side="left")
        self.list = tk.Listbox(f, height=4, width=62, font=FONT, exportselection=False)
        self.list.grid(row=4, column=0, columnspan=2, pady=2)
        self.draw_craft()
        self.mob_level = self.number(f, 5, "เลเวลมอนสูงสุดที่ตีไหว", cfg["max_mob_level"])

        f = self.group(right, "ซื้อยาเอง (ใช้ Gold เท่านั้น)")
        self.buy = tk.BooleanVar(self, p["auto_buy"])
        tk.Checkbutton(f, text="เปิดใช้", variable=self.buy, font=FONT).grid(row=0, column=0, sticky="w")
        self.hp = self.choice(f, 1, "ยาเลือด (ต้องตรงกับในช่อง)", HP, p["hp_item"])
        self.mp = self.choice(f, 2, "ยามานา (ต้องตรงกับในช่อง)", MP, p["mp_item"])
        self.town = self.choice(f, 3, "ซื้อที่เมือง", {m: MAPS[m] for m in TOWNS}, p["town"])
        self.minimum = self.number(f, 4, "ซื้อเมื่อเหลือต่ำกว่า (ขวด)", p["minimum"])
        self.amount = self.number(f, 5, "ซื้อครั้งละ (ขวด)", p["amount"])
        self.budget = self.number(f, 6, "ใช้ทองไม่เกินต่อรอบ", p["max_gold_per_trip"])
        self.keep = self.number(f, 7, "ทองที่ต้องเหลือไว้ (รวมบัฟ)", p["keep_gold"])

        row = tk.Frame(self)
        row.pack(pady=10)
        tk.Button(row, text="บันทึก", bg="#7fc97f", width=14, font=FONT, command=self.submit).pack(side="left", padx=5)
        tk.Button(row, text="ยกเลิก", width=10, font=FONT, command=self.destroy).pack(side="left", padx=5)

    def group(self, parent, title):
        f = tk.LabelFrame(parent, text=title, font=("Tahoma", 10, "bold"), padx=8, pady=4)
        f.pack(fill="x", padx=12, pady=(8, 0))
        return f

    def choice(self, f, row, label, names, value):
        tk.Label(f, text=label, font=FONT).grid(row=row, column=0, sticky="w", pady=1)
        box = ttk.Combobox(f, values=list(names.values()), state="readonly", width=24, font=FONT)
        box.set(names.get(value, next(iter(names.values()))))
        box.grid(row=row, column=1, padx=8)

        def read():
            return next(k for k, v in names.items() if v == box.get())
        read.box = box
        return read

    def number(self, f, row, label, value):
        tk.Label(f, text=label, font=FONT).grid(row=row, column=0, sticky="w", pady=1)
        var = tk.StringVar(self, f"{value:,}")
        tk.Entry(f, textvariable=var, width=26, font=FONT, justify="right").grid(row=row, column=1, padx=8)

        def read():
            text = var.get().replace(",", "").strip()
            if not text.isdigit():
                raise ValueError(f"{label}: ใส่ตัวเลขเท่านั้น")
            return int(text)
        read.var = var
        return read

    def draw_mobs(self, picked):
        for w in self.mob_box.winfo_children():
            w.destroy()
        tk.Label(self.mob_box, text="มอนที่จะตี (ไม่ติ๊กเลย = ใช้ตามที่ตั้งไว้ในเกม)", font=FONT).pack(anchor="w")
        self.mobs = {}
        for x in MOBS[self.farm()]:
            v = self.mobs[x["name"]] = tk.BooleanVar(self, x["name"] in picked)
            tk.Checkbutton(self.mob_box, text=f"{x['name']} Lv.{x['level']}", variable=v, font=FONT).pack(anchor="w")

    def draw_pieces(self):
        self.options = {f"{PIECES[r['piece']]} · {r['name']}": r["id"]
                        for r in DATA["lines"][self.line()]["recipes"] if r["level"] == self.level()}
        self.piece.config(values=list(self.options))
        self.piece.set(next(iter(self.options), "ไม่มีชิ้นในขั้นนี้"))

    def draw_craft(self):
        self.list.delete(0, "end")
        for i in self.craft:
            r = RECIPES[i]
            self.list.insert("end", f"Lv.{r['level']} {PIECES[r['piece']]} · {r['name']}")

    def add_craft(self):
        i = self.options.get(self.piece.get())
        if i and i not in self.craft:
            self.craft.append(i)
            self.mode.set("material")
            self.draw_craft()

    def drop_craft(self):
        for n in reversed(self.list.curselection()):
            del self.craft[n]
        self.draw_craft()

    def draw_bosses(self):
        for w in self.boss_box.winfo_children():
            w.destroy()
        for col, mini in ((0, False), (2, True)):            # มินิบอสแยกคอลัมน์ขวา ไม่อย่างนั้นหน้าต่างสูงล้นจอ
            tk.Label(self.boss_box, text="มินิบอส (เกิดทุก 15 นาที)" if mini else "บอสใหญ่ (เกิดทุก 30 นาที)", font=FONT).grid(row=0, column=col, sticky="w")
            for i, m in enumerate(self.kind(mini)):
                place = MAPS[boss_map(m)]
                tk.Checkbutton(self.boss_box, variable=self.picked[m], font=FONT,
                               text=f"{BOSS_MAPS[m]} Lv.{LEVELS[m]} · {place}").grid(row=i + 1, column=col, sticky="w")
                tk.Button(self.boss_box, text="▲", font=("Tahoma", 7), state="normal" if i else "disabled",
                          command=lambda i=i, mini=mini: self.raise_boss(i, mini)).grid(row=i + 1, column=col + 1, padx=6)

        self.none_button = tk.Button(self.boss_box, text="เอาติ๊กออกทั้งหมด (ฟาร์มอย่างเดียว)", font=("Tahoma", 8),
                                     command=lambda: [v.set(False) for v in self.picked.values()])
        self.none_button.grid(row=len(self.kind(True)) + 1, column=2, sticky="w")

    def kind(self, mini):
        return [m for m in self.order if ("#m" in m) == mini]

    def raise_boss(self, i, mini=False):
        """เลื่อนขึ้นภายในกลุ่มเดียวกัน บอสใหญ่มาก่อนมินิบอสเสมอ"""
        big, small = self.kind(False), self.kind(True)
        part = small if mini else big
        part[i - 1], part[i] = part[i], part[i - 1]
        self.order = big + small
        self.draw_bosses()

    def read(self):
        return {**self.cfg, "configured": True,
                "bosses": [m for m in self.order if self.picked[m].get()], "farm_map": self.farm(),
                "farm_mode": self.mode.get(), "farm_mobs": [n for n, v in self.mobs.items() if v.get()],
                "craft": list(self.craft), "max_mob_level": self.mob_level(), "blessing": self.bless(), "temple_level": self.temple(), "cave_level": self.cave(), "giant_boss": self.giant.get(),
                "channel": self.channel(), "leave_before_seconds": self.lead(),
                "owner_idle_seconds": self.idle(), "stuck_seconds": self.stuck(),
                "potions": {"auto_buy": self.buy.get(), "town": self.town(), "hp_item": self.hp(), "mp_item": self.mp(),
                            "minimum": self.minimum(), "amount": self.amount(),
                            "max_gold_per_trip": self.budget(), "keep_gold": self.keep()}}

    def submit(self):
        try:
            cfg = self.read()
            errors = validate(cfg)
        except ValueError as e:
            errors = [str(e)]
        if errors:
            return messagebox.showerror("ยังบันทึกไม่ได้", "\n".join(errors), parent=self)
        self.on_save(cfg)
        self.destroy()


class Panel:
    def __init__(self, cfg, ctl, start, path):
        """start(cfg) เริ่มบอทและคืนเธรดของบอท"""
        self.cfg, self.ctl, self.start, self.path = cfg, ctl, start, path
        self.worker = self.settings = self.report = None
        r = self.root = tk.Tk()
        r.title("บอทล่าบอส Elemental Origins")
        r.attributes("-topmost", True)
        self.status, self.next = tk.StringVar(r), tk.StringVar(r)
        tk.Label(r, textvariable=self.status, font=("Tahoma", 12, "bold")).pack(padx=12, pady=(10, 2))
        tk.Label(r, textvariable=self.next, font=FONT).pack()
        row = tk.Frame(r)
        row.pack(pady=8)
        self.buttons = {}
        for name, text, cmd, color in (("pause", "ฉันจะใช้จอ", ctl.paused.set, "#f3c14b"),
                                       ("resume", "ให้บอททำต่อ", self.resume, "#7fc97f"),
                                       ("settings", "ตั้งค่า", self.open_settings, "#a9c7e8"),
                                       ("screen", "รีหน้าจอ", ctl.reset_screen.set, "#d5c4e8"),
                                       ("report", "แจ้งปัญหา", self.open_report, "#f0b48a"),
                                       ("stop", "หยุด", ctl.stop.set, "#e57373")):
            b = self.buttons[name] = tk.Button(row, text=text, command=cmd, bg=color, width=10, height=2)
            b.pack(side="left", padx=4)
        self.box = tk.Text(r, width=64, height=14, font=("Tahoma", 9), state="disabled")
        self.box.pack(padx=10, pady=(0, 10))
        r.protocol("WM_DELETE_WINDOW", self.quit)
        if cfg.get("configured") and not validate(cfg):
            self.worker = start(cfg)
        else:
            ctl.status = "ตั้งค่าแล้วกดบันทึกเพื่อเริ่ม"
            r.after(200, self.open_settings)
        self.refresh()

    def resume(self):
        self.ctl.paused.clear()
        self.ctl.resume.set()

    def open_report(self):
        if self.report and self.report.winfo_exists():
            return self.report.lift()
        self.report = Report(self.root, self.path.with_name("log.txt"))

    def open_settings(self):
        if self.settings and self.settings.winfo_exists():
            return self.settings.lift()
        self.settings = Settings(self.root, self.cfg, self.saved)

    def saved(self, cfg):
        save(self.path, cfg)
        self.cfg = cfg
        if self.worker:
            self.ctl.new_cfg = cfg          # บอทหยิบไปใช้เองในรอบถัดไป
            self.ctl.log("บันทึกการตั้งค่าแล้ว จะใช้ในรอบถัดไป")
        else:
            self.worker = self.start(cfg)

    def refresh(self):
        self.ctl.editing = any(w and w.winfo_exists() for w in (self.settings, self.report))
        if self.ctl.restart.is_set() and not (self.worker and self.worker.is_alive()):
            return self.root.destroy()           # ตัวเปิดโปรแกรมจะอัปเดตแล้วเปิดใหม่
        self.status.set(self.ctl.status)
        self.next.set(f"บอสถัดไป: {self.ctl.next_boss}")
        while not self.ctl.lines.empty():
            line, alert = self.ctl.lines.get()
            self.box.config(state="normal")
            self.box.insert("end", ("[!] " if alert else "") + line + "\n")
            self.box.see("end")
            self.box.config(state="disabled")
            if alert:
                self.root.bell()
        self.root.after(300, self.refresh)

    def quit(self):
        self.ctl.stop.set()
        if self.worker:
            self.worker.join(5)
        self.root.destroy()
