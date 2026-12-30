"""โปรแกรมล่าบอส Elemental Origins"""
import json
import os
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Error as PWError, sync_playwright

import cave
import giant
import temple
import update
from game import INIT, Game, GameError, Interrupted
from logic import (BLESSINGS, BOSS_MAPS, parse_countdown, BOSS_NAMES, DEFAULT, ISLES, MAPS, MATERIALS, FarmWatch, Schedule, best_farm, boss_map,
                   describe, isle_for, isle_of, map_id, missing, needed_bosses, plan_purchase)

HERE = Path(__file__).parent
CENTER = (2600, 1500)                # กลางแมพบอส ทุกแมพขนาดเท่ากัน
BOSS_ONLY = "boss"
VIEW = {"width": 1280, "height": 900}


class Control:
    """สถานะร่วมระหว่างหน้าต่างควบคุมกับบอท"""

    def __init__(self):
        self.stop = threading.Event()
        self.paused = threading.Event()
        self.resume = threading.Event()
        self.reset_screen = threading.Event()
        self.lines = queue.Queue()
        self.status, self.next_boss = "กำลังเปิดเกม", "-"
        self.new_cfg = None
        self.update = None               # รุ่นใหม่ที่รออัปเดต
        self.editing = False             # เปิดหน้าตั้งค่าค้างอยู่
        self.restart = threading.Event()

    def check(self):
        if self.stop.is_set():
            raise Interrupted("stop")
        if self.paused.is_set():
            raise Interrupted("owner")

    def log(self, text, alert=False):
        line = f"{datetime.now():%H:%M:%S}  {text}"
        self.lines.put((line, alert))
        with open(HERE / "log.txt", "a", encoding="utf8") as f:
            f.write(line + "\n")


class Bot:
    REST = 300                       # วินาทีที่พักก่อนลองใหม่ เมื่อแก้เองไม่สำเร็จ
    RETRY = (20, 60, 120, 300)       # วินาทีก่อนโหลดหน้าเกมใหม่แต่ละครั้ง
    kept_file = HERE / "targets.json"
    temple_file = HERE / "temple.json"
    cave_file = HERE / "cave.json"
    slot_file = HERE / "slot.txt"    # ช่องตัวละครที่เล่นล่าสุด ไม่มีข้อมูลล็อกอิน

    def __init__(self, cfg, ctl, page):
        self.ctl, self.page = ctl, page
        self.trouble = self.fails = 0
        self.cdp = page.context.new_cdp_session(page)
        self.home = self.window()["bounds"]      # ขนาดหน้าต่างตอนเปิดโปรแกรม
        self.apply(cfg)

    def window(self):
        return self.cdp.send("Browser.getWindowForTarget")

    def check(self):
        self.fix_screen()
        self.ctl.check()

    def fix_screen(self):
        """ปุ่มรีหน้าจอ: คืนขนาดหน้าต่างเกมเหมือนตอนเปิดโปรแกรม ใช้ได้แม้บอทพักอยู่"""
        if not self.ctl.reset_screen.is_set():
            return
        self.ctl.reset_screen.clear()
        try:
            i = self.window()["windowId"]
            self.cdp.send("Browser.setWindowBounds", {"windowId": i, "bounds": {"windowState": "normal"}})
            self.cdp.send("Browser.setWindowBounds", {"windowId": i, "bounds": {k: self.home[k] for k in ("left", "top", "width", "height")}})
            self.page.set_viewport_size(VIEW)
            self.page.bring_to_front()
            self.ctl.log("คืนขนาดหน้าจอเริ่มต้นแล้ว")
        except PWError as e:
            self.ctl.log(f"คืนขนาดหน้าจอไม่ได้: {str(e).splitlines()[0][:120]}", True)

    def apply(self, cfg):
        """เริ่มใช้การตั้งค่า และล้างสิ่งที่จำไว้จากค่าเดิม"""
        self.cfg = cfg
        self.game = Game(self.page, self.check, self.ctl.log, cfg["owner_idle_seconds"])
        self.sched = Schedule(cfg["bosses"])
        self.watch = FarmWatch(cfg["stuck_seconds"])
        self.shop_after = self.bless_after = self.temple_after = self.giant_after = self.cave_after = 0
        self.temple_day = temple.Day(self.temple_file)
        self.cave_day = temple.Day(self.cave_file, 2)
        self.bless_other = self.stamina_told = None
        self.bless_until = self.bless_blind = 0      # พรหมดเมื่อไหร่ / เริ่มมองไม่เห็นไอคอนเมื่อไหร่
        self.farm_map, self.mobs = cfg["farm_map"], tuple(cfg["farm_mobs"])
        self.bag_at, self.told = 0, None
        self.targets = {}            # แมพ -> เป้าหมาย AUTO ที่ตั้งแล้ว
        self.kept = self.load_kept()
        self.on_channel = self.warned = False        # เคยอยู่แชแนลที่ตั้งไว้แล้ว / เตือนเรื่องแชแนลแล้ว

    # ---------- วงหลัก ----------
    def run(self):
        while not self.ctl.stop.is_set():
            try:
                self.ctl.check()
                if self.ctl.new_cfg:
                    cfg, self.ctl.new_cfg = self.ctl.new_cfg, None
                    self.apply(cfg)
                    self.ctl.log("ใช้การตั้งค่าใหม่แล้ว")
                if self.ensure_ready():
                    self.tick()
                    self.fails = 0
                self.ctl.resume.clear()      # กดทำต่อตอนที่บอททำอยู่แล้ว ไม่ให้ค้างไปข้ามการพักรอบหน้า
            except Interrupted as e:
                if str(e) == "stop":
                    break
                self.wait_owner()
            except (GameError, PWError) as e:
                if self.page.is_closed():
                    self.ctl.log("หน้าต่างเกมถูกปิด โปรแกรมหยุดแล้ว", True)
                    break
                try:
                    self.recover(e)
                except Interrupted:
                    if not self.ctl.stop.is_set():
                        self.wait_owner()
        self.ctl.status = "หยุดแล้ว"

    def wait_owner(self):
        self.ctl.log("พักให้เจ้าของใช้จอ")
        broken = 0
        while not self.ctl.stop.is_set():
            self.fix_screen()
            if self.ctl.resume.is_set():
                self.ctl.resume.clear()
                self.game.forget_owner()
                break
            if self.ctl.paused.is_set():
                self.ctl.status = "พักอยู่ กด 'ให้บอททำต่อ' เมื่อใช้จอเสร็จ"
            else:
                try:
                    left = self.cfg["owner_idle_seconds"] - self.game.snap()["idle"]
                    if left <= 0:
                        break
                    self.ctl.status, broken = f"เจ้าของใช้จออยู่ จะทำต่อใน {left + 1:.0f} วินาที", 0
                except PWError:
                    if self.page.is_closed():
                        return
                    broken += 1
                    if broken > 30:          # หน้าเกมค้างหรือกำลังโหลดนาน ให้วงหลักพาเข้าเกมใหม่
                        break
            self.page.wait_for_timeout(300)
        # เจ้าของอาจเปลี่ยนอะไรไว้ จึงเริ่มนับปัญหาใหม่ อ่านกระดานใหม่ และตั้งเป้าหมาย AUTO ใหม่
        self.watch.gold, self.sched.read_at = None, 0
        self.fails = self.trouble = 0
        self.targets = {}
        self.game.stubborn = False
        if not self.ctl.stop.is_set():
            self.ctl.log("ทำต่อ")

    def recover(self, err):
        self.fails += 1
        self.ctl.log(f"ติดปัญหา: {str(err).splitlines()[0][:160]}")
        try:
            self.game.close()
        except (GameError, PWError, Interrupted):
            pass
        if self.fails == 3:
            self.reload("แก้เองไม่สำเร็จ 3 ครั้ง")
        elif self.fails >= 5:
            self.rest("โหลดเกมใหม่แล้วยังไม่หาย")

    def reload(self, why):
        self.ctl.log(f"{why} โหลดเกมใหม่")
        try:
            self.game.load(self.cfg["url"])
        except PWError:
            self.ctl.log("เปิดหน้าเกมไม่ได้ จะลองใหม่")
        except Interrupted:
            pass                     # วงหลักจะพักให้เจ้าของเอง

    def snapshot(self):
        name = f"error-{datetime.now():%m%d-%H%M%S}.png"
        try:
            self.page.screenshot(path=str(HERE / name))
        except PWError:
            name = "-"
        return name

    def rest(self, why):
        """แก้เองไม่สำเร็จ: พักแล้วกลับมาลองใหม่เอง ไม่หยุดถาวร"""
        self.ctl.log(f"พักการทำงาน: {why} (ภาพ {self.snapshot()}) จะลองใหม่เองใน {self.REST // 60} นาที หรือกด 'ให้บอททำต่อ'", True)
        self.fails = self.trouble = 0
        end = time.time() + self.REST
        while time.time() < end and not self.ctl.resume.is_set():
            self.check()
            self.ctl.status = f"พัก จะลองใหม่ใน {end - time.time():.0f} วินาที"
            self.page.wait_for_timeout(500)
        self.ctl.resume.clear()
        self.watch.gold = None
        self.ctl.log("ลองทำต่อ")

    def halt(self, why):
        self.ctl.log(f"พักการทำงาน: {why} (ภาพ {self.snapshot()}) กด 'ให้บอททำต่อ' เมื่อพร้อม", True)
        self.fails = self.trouble = 0
        self.ctl.paused.set()

    def ensure_ready(self):
        s = self.game.snap()
        if s["replaced"]:
            self.halt("ไอดีนี้ถูกเปิดจากหน้าจออื่น")
            return False
        if s["ready"]:
            # ในดันเจี้ยนหรือพื้นที่ส่วนตัวเกมไม่บอกแชแนล (None) ถือว่ายังไม่ผิด
            if s["channel"] not in (None, self.cfg["channel"]):
                return self.fix_channel(s["channel"])
            self.on_channel = self.on_channel or s["channel"] is not None
            self.warned = False
            if s["slot"] and s["slot"] != self.saved_slot():
                self.slot_file.write_text(s["slot"], encoding="utf8")
            return True
        self.reconnect()
        return False

    def fix_channel(self, now):
        """เจ้าของย้ายแชแนลไประหว่างใช้จอ: พากลับแชแนลเดิม
        แต่ถ้าเปิดบอทมาแล้วยังไม่เคยตรงเลย จะรอให้เจ้าของเลือกเอง เพราะแชแนล 3 เป็นเขต PK"""
        want = self.cfg["channel"]
        if self.on_channel:
            self.ctl.log(f"อยู่แชแนล {now} พากลับแชแนล {want}")
            self.game.to_channel(want)
            self.sched.read_at = 0
            return False
        self.ctl.status = f"รอให้ย้ายไปแชแนล {want}"
        if not self.warned:
            self.warned = True
            self.ctl.log(f"อยู่แชแนล {now} แต่ตั้งไว้ {want} ช่วยเปลี่ยนในเกมให้ตรง แล้วบอทจะเริ่มเอง", True)
        self.game.pause(1)
        return False

    def saved_slot(self):
        return self.slot_file.read_text(encoding="utf8").strip() if self.slot_file.exists() else ""

    def reconnect(self):
        """พาเข้าเกมใหม่จนกว่าจะเข้าได้ ไม่แตะช่องรหัสผ่าน"""
        g, tries, told = self.game, 0, set()

        def tell(text, alert=False):
            if text not in told:
                told.add(text)
                self.ctl.log(text, alert)

        self.ctl.status = "กำลังเข้าเกม"
        tell("ยังไม่อยู่ในเกม กำลังพาเข้า")
        due = time.time() + self.RETRY[0]
        while True:
            self.check()
            try:
                s = g.snap()
                if s["ready"]:
                    g.pause(3)
                    self.watch.gold, self.sched.read_at = None, 0
                    self.ctl.log("เข้าเกมแล้ว")
                    return
                if s["replaced"]:
                    return self.halt("ไอดีนี้ถูกเปิดจากหน้าจออื่น")
                slot = self.saved_slot()
                if s["hall"] and slot not in s["hall"]:
                    tell("เลือกตัวละครแล้วกดเข้าเกมเอง 1 ครั้ง บอทจะจำไว้ใช้รอบหน้า", True)
                elif s["hall"]:
                    self.ctl.log("กดเข้าเกมด้วยตัวละครเดิม")
                    g.enter(slot)
                    g.wait(lambda s: s["ready"], 60, 0.5)
                    continue
                elif s["login"]:
                    self.ctl.status = "รอให้ล็อกอิน"
                    tell("อยู่หน้าล็อกอิน ถ้าบอทเข้าให้เองไม่ได้ เจ้าของต้องล็อกอินเอง", True)
                if time.time() >= due and not s["hall"] and not s["typed"]:
                    tries += 1
                    due = time.time() + self.RETRY[min(tries, len(self.RETRY) - 1)]
                    self.ctl.log(f"โหลดหน้าเกมใหม่ ครั้งที่ {tries}")
                    g.load(self.cfg["url"])
            except PWError:
                if self.page.is_closed():
                    raise
                tell("ติดต่อเกมไม่ได้ จะลองใหม่เป็นระยะ", True)
            self.page.wait_for_timeout(1000)

    def tick(self):
        if temple.inside(self.game.snap()):      # เจ้าของพาเข้าไปเองหรือกับเพื่อน ช่วยเล่นต่อจนจบ
            return self.temple()
        if cave.inside(self.game.snap()):
            return self.cave()
        self.game.tidy()
        if self.cfg["giant_boss"] and time.time() >= self.giant_after and giant.due(giant.read(self.game)):
            return self.giant()
        now, lead = time.time(), self.cfg["leave_before_seconds"]
        if self.cfg["bosses"] and now - self.sched.read_at > 300:
            self.read_board()
        target = self.sched.due(time.time(), lead)
        if target:
            return self.hunt(target)
        nxt = self.sched.next(time.time())
        free = nxt[1] - time.time() - lead if nxt else 999
        if self.ctl.update and free > 120 and not self.ctl.editing:
            self.ctl.log(f"กำลังอัปเดตเป็นรุ่น {self.ctl.update} แล้วเปิดกลับมาเอง")
            self.ctl.restart.set()
            self.ctl.stop.set()
            return
        if self.need_potions(free):
            return self.buy_potions()
        if self.cfg["blessing"] and time.time() >= self.bless_after and free > 90 and self.need_blessing():
            return self.get_blessing()
        if self.cfg["temple_level"] and time.time() >= self.temple_after and free > 60 and self.temple_day.open() \
                and not (self.cfg["giant_boss"] and giant.until_slot() < 1800):
            return self.go_temple()
        if self.cfg["cave_level"] and time.time() >= self.cave_after and free > 60 and self.cave_day.open() \
                and not (self.cfg["giant_boss"] and giant.until_slot() < 900):
            return self.go_cave()
        self.farm()

    def read_board(self):
        s = self.game.board()
        self.sched.update(s["board"], time.time())
        self.game.close()
        self.show_next()
        return s

    def show_next(self):
        n = self.sched.next(time.time())
        self.ctl.next_boss = f"{BOSS_MAPS[n[0]]} {datetime.fromtimestamp(n[1]):%H:%M:%S}" if n else "-"

    # ---------- บอสยักษ์ ----------
    def giant(self):
        def status(text):
            self.ctl.status = text
        if giant.read(self.game)["phase"] == "warn" and self.need_potions(999):
            self.buy_potions()
        self.ctl.log("ไปตีบอสยักษ์")
        result = giant.play(self.game, self.ctl.log, status)
        self.ctl.log(f"บอสยักษ์จบ: {result} · ของรางวัลอยู่ในจดหมาย ต้องกดรับเอง" if result else "บอสยักษ์จบแล้ว แต่ไม่เห็นแผงสรุป")
        self.giant_after = time.time() + 60
        self.watch.gold, self.sched.read_at = None, 0

    # ---------- วิหารสี่ธาตุ ----------
    def go_temple(self):
        level = self.cfg["temple_level"]
        self.temple_after = time.time() + 1800   # เข้าไม่ได้ค่อยลองใหม่ ไม่วนซ้ำ
        self.ctl.status = "ไปวิหารสี่ธาตุ"
        self.ctl.log(f"ไปลงวิหารสี่ธาตุ ระดับ{temple.LEVELS[level]}")
        if temple.enter(self.game, level, self.temple_day, self.ctl.log):
            self.temple_day.set(tries=self.temple_day.get()["tries"] + 1)
            self.temple()

    def temple(self):
        def status(text):
            self.ctl.status = text
        result = temple.play(self.game, self.ctl.log, status)
        if result == "won":
            self.temple_day.set(done=True)
        elif self.cfg["temple_level"] and not self.temple_day.open():
            self.ctl.log("วันนี้ไม่ลงวิหารเองแล้ว")
        self.temple_after = time.time() + 60
        self.watch.gold, self.sched.read_at = None, 0

    # ---------- ถ้ำเขาวงกต ----------
    def go_cave(self):
        level = self.cfg["cave_level"]
        self.cave_after = time.time() + 1800     # เข้าไม่ได้ค่อยลองใหม่ ไม่วนซ้ำ
        self.ctl.status = "ไปถ้ำเขาวงกต"
        self.ctl.log(f"ไปลงถ้ำเขาวงกต ระดับ{cave.LEVELS[level]}")
        if cave.enter(self.game, level, self.cave_day, self.ctl.log):
            self.cave_day.set(tries=self.cave_day.get()["tries"] + 1)
            self.cave()

    def cave(self):
        def status(text):
            self.ctl.status = text
        cave.play(self.game, self.ctl.log, status)
        self.cave_after = time.time() + 5
        self.watch.gold, self.sched.read_at = None, 0

    # ---------- ล่าบอส ----------
    def hunt(self, m):
        g, name, place = self.game, BOSS_MAPS[m], boss_map(m)
        self.ctl.status = f"ไปรอ {name}"
        self.ctl.log(f"ออกไปรอ {name} ที่{MAPS[place]}")
        try:
            g.warp(place)
        except GameError as e:
            self.sched.skip(m, time.time() + 1500)
            raise GameError(f"ข้าม {name} รอบนี้: {e}")
        self.aim_boss(m)
        bag = g.bag()
        self.sched.update(g.board()["board"], time.time())
        g.close()
        if self.sched.spawn[m] - time.time() > self.cfg["leave_before_seconds"] + 60:
            self.ctl.log(f"{name} ถูกตีไปก่อนแล้ว")
            return
        # เดินไปกลางแมพจนเหลือ 5 วิ บอสสุ่มจุดเกิด ยืนกลางจะไปถึงได้ใกล้สุดโดยเฉลี่ย
        limit = self.sched.spawn[m] - 5
        if place != "astral_isles" and limit > time.time() and not g.walk_to(*CENTER, 150, limit):     # หมู่เกาะไม่มีพื้นกลางแมพ
            self.ctl.log("ยังเดินไม่ถึงกลางแมพ แต่บอสใกล้เกิดแล้ว รอตรงนี้")
        self.sched.update(g.board()["board"], time.time())
        self.ctl.status = f"รอ {name} เกิด"
        limit = max(10, self.sched.spawn[m] - time.time() + 45)
        if not g.wait(lambda s: "ACTIVE" in s["board"].get(m, ""), limit, 0.1):
            g.close()
            self.sched.read_at = 0
            self.sched.skip(m, time.time() + 60)
            self.ctl.log(f"{name} ยังไม่เกิดตามเวลา")
            return
        g.pause(0.2)
        self.ctl.status = f"ตี {name}"
        if not g.run_to_boss(m):
            self.ctl.log(f"{name} เกิดแล้วแต่เกมยังไม่บอกพิกัด จะลองใหม่")
        won = self.fight(m)
        g.pause(5)                       # รอเก็บของ
        after = g.bag()
        loot = [f"{k} +{n - bag.get(k, 0)}" for k, n in after.items()
                if n > bag.get(k, 0) and ("Chest" in k or "Sigil" in k or "Scale" in k)]
        result = {True: "ได้ MVP", False: "ตีจบแล้ว" if "#m" in m else "ไม่ได้ MVP", None: "ตีไม่จบในเวลา"}[won]
        self.ctl.log(f"{name}: {result}" + (" · ได้ " + ", ".join(loot) if loot else ""))
        if won is None:
            self.sched.skip(m, time.time() + 300)
        self.bag_at = 0                  # ให้คิดของที่ขาดใหม่
        self.read_board()
        self.watch.gold = None

    def aim(self, m, mobs=()):
        """ตั้งเป้าหมาย AUTO สำหรับฟาร์ม ถ้าไม่ได้เลือกมอนไว้ จะคืนตัวที่เจ้าของติ๊กไว้ก่อนล่าบอส"""
        old = self.kept.get(m, ())
        if m in self.targets and mobs in ((), self.targets[m]) and not old:
            return
        try:
            # บอสหมู่เกาะอยู่คนละเกาะ AUTO จะเดินฝ่ามอนไปหา ส่วนคนที่ไม่ล่าบอสเลยก็ไม่ต้องติ๊กบอสให้
            boss = "" if m == "astral_isles" or not self.cfg["bosses"] else BOSS_NAMES[m]
            self.game.set_targets(boss, mobs or old)
            self.keep(m, None)
        except (GameError, PWError) as e:
            self.aim_failed(m, e)
        self.targets[m] = mobs

    def aim_boss(self, m):
        """ให้ AUTO ตีบอสอย่างเดียว ไม่อย่างนั้นจะเดินไปหามอนที่อยู่ใกล้กว่า
        ตั้งแต่แพตช์ 30 ธ.ค. บอสแต่ละตัวรวมมินิบอสมีช่องติ๊กแยก ตัวที่ไม่ได้ติ๊ก AUTO จะยืนเฉย"""
        place, want = boss_map(m), (BOSS_ONLY, m)
        if self.targets.get(place) == want:
            return
        try:
            before = [n for n in self.game.set_targets(BOSS_NAMES[m], alone=True) if n not in BOSS_NAMES.values()]
            if before:
                self.keep(place, before)
        except (GameError, PWError) as e:
            self.aim_failed(place, e)
        self.targets[place] = want

    def aim_failed(self, m, e):
        self.ctl.log(f"ตั้งเป้าหมาย AUTO ที่{MAPS[m]}ไม่ได้ ให้ตั้งเองในเกม ({str(e).splitlines()[0][:80]})", True)

    def keep(self, m, mobs):
        """จำลงไฟล์ เผื่อโปรแกรมปิดก่อนได้คืนค่า"""
        if mobs:
            self.kept[m] = mobs
        elif self.kept.pop(m, None) is None:
            return
        self.kept_file.write_text(json.dumps(self.kept, ensure_ascii=False), encoding="utf8")

    def load_kept(self):
        try:
            return json.loads(self.kept_file.read_text(encoding="utf8"))
        except (OSError, ValueError):
            return {}

    def fight(self, m, limit=120):
        """คืน True ได้ MVP, False บอสตายแต่ไม่ได้, None หมดเวลา (บอสเลือดเยอะ ถ้ายังตีโดนอยู่จะตีต่อได้ถึง 10 นาที)"""
        g, name, place = self.game, BOSS_NAMES[m], boss_map(m)
        start = pressed = seen = time.time()
        weak_at, rested = 0, "#m" in m           # มินิบอสไม่โดนดีบัฟ
        misses = looks = 0                       # คลิกล็อกบอสไม่ติดกี่ครั้ง ครบ 3 ปล่อยให้ AUTO เลือกเอง
        while time.time() - start < limit or (time.time() - seen < 10 and time.time() - start < 600):
            s, now = g.snap(), time.time()
            if s["dead"]:
                g.pause(0.5)
                return g.snap()["iWon"]
            if map_id(s["map"]) != place:
                self.ctl.log("ตายระหว่างตีบอส กลับเข้าไปใหม่")
                g.warp(place)
                pressed = 0
            elif name in s["target"]:
                seen = now                       # กำลังตีบอสอยู่ ห้ามกดวิ่งซ้ำ จะเดินออกจากบอส
                if s["rest"] and not rested:
                    weak_at = weak_at or now
                    if now - weak_at > 6 and s["targetHp"] > 60:     # บอสที่ตายไวอยู่แล้วตีต่อเลย ไม่ต้องถอย
                        rested = True
                        start += self.sit_out(m, s["rest"])
                        seen = pressed = 0
                        continue
                if not s["auto"] and not s["modal"]:
                    g.set_auto(True)
            elif not g.spot and looks < 3:
                looks += 1
                g.find_spot(m)
                continue
            elif misses < 3 and pressed and (locked := g.lock_boss(name)) is not None:
                if locked:
                    self.ctl.log(f"ล็อกเป้า {BOSS_MAPS[m]} แล้ว")
                    seen = time.time()
                else:
                    misses += 1
                    pressed = 0                  # บอสขยับไปแล้ว อ่านพิกัดใหม่แล้ววิ่งไปอีกรอบ
                g.set_auto(True)
                continue
            # ถึงแล้ว (AUTO เปิด) แต่ไม่ได้ตีบอสเกิน 3 วิ หรือยังวิ่งไม่ถึงใน 20 วิ: วิ่งไปจุดล่าสุดของบอสใหม่
            lost = now - max(seen, pressed) > (3 if s["auto"] else 20)
            if not pressed or lost:
                b = g.board()["board"].get(m, "")
                if "ACTIVE" not in b:
                    g.close()
                    return False
                g.run_to_boss(m)
                pressed = time.time()
            g.pause(0.2)
        return None

    def sit_out(self, m, left):
        """ดาเมจ −40% เริ่มนับแล้วเพราะตีบอสไปหนึ่งที ถอยไปฟาร์มจนหมด แล้วกลับไปตีเต็มดาเมจ คืนเวลาที่ใช้"""
        start = time.time()
        self.ctl.log(f"ดาเมจ −40% อีก {left} วินาที ถอยไปฟาร์มรอให้หมด แล้วค่อยกลับไปตี {BOSS_MAPS[m]}")
        while time.time() < start + left:
            self.farm()
            self.game.pause(min(1, max(0.1, start + left - time.time())))
        self.ctl.status = f"ตี {BOSS_MAPS[m]}"
        self.game.warp(boss_map(m))
        self.aim_boss(m)
        return time.time() - start

    # ---------- ฟาร์ม ----------
    def plan_farm(self):
        """โหมดวัตถุดิบ: เทียบกระเป๋ากับสูตร แล้วเลือกแมพ มอน และบอสที่ควรไปก่อน"""
        if self.cfg["farm_mode"] != "material" or time.time() - self.bag_at < 600:
            return
        short = missing(self.cfg["craft"], self.game.bag())
        self.bag_at = time.time()
        plan, need = best_farm(short, self.cfg["max_mob_level"]), needed_bosses(short)
        self.farm_map, self.mobs = (plan[0], (plan[1],)) if plan else (self.cfg["farm_map"], tuple(self.cfg["farm_mobs"]))
        self.sched.order = sorted(self.cfg["bosses"], key=lambda m: m not in need)
        self.watch.gold = None
        if short == self.told:
            return
        self.told = short
        if not short:
            return self.ctl.log("วัตถุดิบครบแล้ว ไปหลอมได้เลย ระหว่างนี้บอทฟาร์มทองต่อ", True)
        self.ctl.log("ยังขาด " + describe(short))
        self.ctl.log(f"ฟาร์ม {MATERIALS[plan[2]]['name']} จาก {plan[1]} ที่{MAPS[self.farm_map]}" if plan
                     else "ของที่เหลือไม่มีมอนที่ฟาร์มได้ตามเลเวลที่ตั้ง จึงฟาร์มทองระหว่างรอบ")
        skipped = [BOSS_MAPS[m] for m in BOSS_MAPS if m in need and m not in self.cfg["bosses"]]
        if skipped:
            self.ctl.log(f"ต้องใช้ของจาก {', '.join(skipped)} แต่ยังไม่ได้ติ๊กบอสนี้ในหน้าตั้งค่า", True)
        manual = {m: n for m, n in short.items() if not MATERIALS[m]["sources"]}
        if manual:
            self.ctl.log("ไม่มีข้อมูลแหล่งดรอป ต้องหาเอง: " + describe(manual), True)

    def farm(self):
        g = self.game
        g.wake()
        g.close()
        self.plan_farm()
        m = self.farm_map
        if map_id(g.snap()["map"]) != m:
            self.ctl.log(f"กลับไปฟาร์มที่{MAPS[m]}")
            g.warp(m)
            self.watch.gold = None
        self.aim(m, self.mobs)
        where = MAPS[m]
        if m == "astral_isles":
            isle = isle_for(self.mobs)
            where = f"เกาะ{ISLES[isle]}"
            if isle_of(g.snap()["pos"]) != isle:
                self.ctl.log(f"ต่อมินิเกทไป{where}")
                g.to_isle(isle)
                self.watch.gold = None
        g.set_auto(True)
        self.ctl.status = f"ฟาร์มที่{where}"
        self.tell_stamina(g.snap()["stamina"])
        self.show_next()
        s = g.snap()
        why = self.watch.feed(time.time(), s["gold"] or 0, s["pos"])
        if why:
            self.unstick(why)
        elif self.watch.healthy:
            self.trouble = 0
        g.pause(3)

    def tell_stamina(self, left):
        """หมดแล้วมอนไม่ให้ EXP และให้ทองน้อยลงจนถึงเที่ยงคืน บอกครั้งเดียวต่อวัน"""
        today = f"{datetime.now():%Y-%m-%d}"
        if left == "0:00" and self.stamina_told != today:
            self.stamina_told = today
            self.ctl.log("สตามิน่าวันนี้หมดแล้ว มอนไม่ให้ EXP และทองลดลงจนถึง 00:00 (มียาฟื้นสตามิน่าให้กดใช้เองในกระเป๋า)", True)

    def unstick(self, why):
        self.trouble += 1
        g = self.game
        self.watch.gold = None
        if self.trouble == 1:
            self.ctl.log(f"ไม่ได้ฟาร์มจริง ({why}) เปิด AUTO ใหม่")
            g.set_auto(False)
            g.pause(1)
            g.set_auto(True)
        elif self.trouble == 2:
            self.ctl.log(f"ยังไม่หาย ({why}) วาร์ปกลับจุดฟาร์มใหม่")
            g.warp(self.cfg["potions"]["town"])
            g.warp(self.farm_map)
        elif self.trouble == 3:
            self.reload(f"ยังไม่ได้ฟาร์ม ({why})")
        else:
            self.rest(f"ฟาร์มไม่ได้ ({why})")

    # ---------- ยา ----------
    def need_potions(self, free):
        p, s = self.cfg["potions"], self.game.snap()
        if not p["auto_buy"] or time.time() < self.shop_after:
            return False
        have = [x for x in (s["hpPotions"], s["mpPotions"]) if x is not None]
        if not have:
            return False
        return min(have) == 0 or (min(have) < p["minimum"] and free > 120)

    def buy_potions(self):
        g, p = self.game, self.cfg["potions"]
        self.shop_after = time.time() + 1200     # กันวนกลับมาซื้อถี่เกินไป
        self.ctl.status = "ไปซื้อยา"
        self.ctl.log("ยาใกล้หมด ไปซื้อยา")
        g.warp(p["town"])
        g.open_shop()
        left = p["max_gold_per_trip"]
        for item, key, label in ((p["hp_item"], "hpPotions", "ยาเลือด"), (p["mp_item"], "mpPotions", "ยามานา")):
            s = g.snap()
            if (s[key] or 0) >= p["minimum"]:
                continue
            price = g.potion_price(item)
            n = plan_purchase(s[key] or 0, p["minimum"], p["amount"], price, s["gold"], p["keep_gold"], left)
            if n:
                g.buy_potion(item, n, key)
                left -= n * price
                self.ctl.log(f"ซื้อ{label} {n} ขวด {n * price:,} G")
            else:
                self.ctl.log(f"ไม่ได้ซื้อ{label} เพราะทองไม่พอหรือเกินเพดานที่ตั้งไว้", True)
        g.close()


    # ---------- บัฟเมือง ----------
    def need_blessing(self):
        """ดูไอคอนบัฟบนจอก่อน จะไปเมืองเฉพาะตอนที่ไม่มีพรเมืองและทองพอ"""
        s, town, now = self.game.snap(), self.cfg["blessing"], time.time()
        what, price = BLESSINGS[town]
        if s["bless"]:
            left, have = parse_countdown(s["bless"]["left"]) or 60, s["bless"]["town"]
            self.bless_until, self.bless_blind = now + left, 0
            self.bless_after = now + min(left + 1, 60)
            if have != town and self.bless_other != have:
                self.bless_other = have
                self.ctl.log(f"ยังมีบัฟ {BLESSINGS.get(have, (have,))[0]} เหลือ {left // 60} นาที หมดแล้วจะไปรับ {what}")
            return False
        if now < self.bless_until:               # ไอคอนถูกบัฟสกิลเบียดไปซ่อน แต่เคยเห็นเวลาแล้ว
            self.bless_after = min(self.bless_until + 1, now + 60)
            return False
        if s["buffsHidden"]:                     # ยังไม่รู้ว่ามีพรไหม รอบัฟสกิลหมดก่อน ไม่เกิน 1 นาที
            self.bless_blind = self.bless_blind or now
            if now - self.bless_blind < 60:
                self.bless_after = now + 2
                return False
        self.bless_other, self.bless_blind = None, 0
        keep = self.cfg["potions"]["keep_gold"]
        if s["gold"] is not None and s["gold"] - price < keep:
            self.bless_after = now + 600
            self.ctl.log(f"ยังไม่ไปรับบัฟ {what} ราคา {price:,} G เพราะตั้งให้เหลือทอง {keep:,} G", True)
            return False
        return True

    def get_blessing(self):
        g, town = self.game, self.cfg["blessing"]
        what, price = BLESSINGS[town]
        self.ctl.status = "ไปรับบัฟเมือง"
        self.ctl.log(f"ไปรับบัฟ {what} ที่{MAPS[town]}")
        try:                                     # ถ้าเจ้าของแตะจอระหว่างนี้ จะกลับมารับต่อทันทีที่ว่าง
            g.warp(town)
            g.open_blessing()
            left = g.blessing_left()
            if left > 0:
                self.ctl.log(f"ยังมีพรเมืองเหลือ {left // 60} นาที รอหมดก่อนค่อยรับใหม่")
            else:
                g.buy_blessing()
                left = 1800
                self.ctl.log(f"รับบัฟ {what} แล้ว จ่าย {price:,} G")
            self.bless_until = time.time() + left
            self.bless_after = time.time() + min(left + 1, 60)
        except (GameError, PWError):
            self.bless_after = time.time() + 180
            raise
        g.close()


def work(cfg, ctl):
    try:
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(HERE / "profile"), channel="chrome", headless=False,
                viewport=VIEW,
                args=["--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                      "--disable-backgrounding-occluded-windows"])
            ctx.add_init_script(INIT)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                page.goto(cfg["url"], wait_until="domcontentloaded")
            except PWError:
                ctl.log("เปิดหน้าเกมไม่ได้ จะลองใหม่เป็นระยะ", True)
            Bot(cfg, ctl, page).run()
            ctx.close()
    except Exception as e:
        ctl.log(f"โปรแกรมหยุด: {str(e).splitlines()[0][:200] if str(e) else type(e).__name__}", True)
        ctl.status = "หยุดแล้ว"


def watch_updates(ctl, every=300):
    """เจอรุ่นใหม่แล้วแจ้งบอท บอทจะเปิดใหม่เองตอนว่างจากบอสและเจ้าของไม่ได้ใช้จอ"""
    seen = update.current()["version"]
    if os.environ.get("EB_UPDATE_FAILED") and ctl.stop.wait(3600):      # เพิ่งโหลดไม่สำเร็จ เว้น 1 ชั่วโมง
        return
    while not ctl.stop.wait(every):
        try:
            new = update.latest()["version"]
            if update.number(new) > update.number(seen):
                seen = new
                ctl.update = new
                ctl.log(f"มีรุ่นใหม่ {new} จะอัปเดตเองตอนว่างจากบอส")
        except Exception:
            pass                     # เน็ตหลุดหรืออ่านไม่ได้ ค่อยเช็กรอบหน้า


def title(info):
    """ชื่อหน้าต่าง: รุ่นและเวลาที่ปล่อยรุ่นนั้น (เวลาไทย)"""
    text = f"บอทล่าบอส Elemental Origins v{info['version']}"
    try:
        t = datetime.strptime(info["released"], "%Y-%m-%d %H:%M")
    except (KeyError, ValueError):
        return text
    month = "ม.ค. ก.พ. มี.ค. เม.ย. พ.ค. มิ.ย. ก.ค. ส.ค. ก.ย. ต.ค. พ.ย. ธ.ค.".split()[t.month - 1]
    return f"{text} · อัปเดตล่าสุด {t.day} {month} {t.year} {t:%H:%M} น."


def main():
    from ui import Panel
    path = HERE / "config.json"
    try:
        cfg = json.loads(path.read_text(encoding="utf8"))
    except (OSError, ValueError):
        cfg = {}
    cfg = {**DEFAULT, **cfg, "potions": {**DEFAULT["potions"], **cfg.get("potions", {})}}
    ctl = Control()

    def start(c):
        ctl.status = "กำลังเปิดเกม"
        t = threading.Thread(target=work, args=(c, ctl), daemon=True)
        t.start()
        return t

    threading.Thread(target=watch_updates, args=(ctl,), daemon=True).start()
    panel = Panel(cfg, ctl, start, path)
    panel.root.title(title(update.current()))
    panel.root.mainloop()
    return RESTART if ctl.restart.is_set() else 0


RESTART = 75


def launch():
    """เปิดบอทเป็นโปรแกรมย่อย ถ้าจบด้วยรหัส RESTART ให้อัปเดตแล้วเปิดใหม่"""
    env = dict(os.environ)
    while True:
        code = subprocess.call([sys.executable, str(HERE / "bot.py"), "--child"], env=env)
        if code != RESTART:
            return code
        before = update.current()["version"]
        subprocess.call([sys.executable, str(HERE / "update.py")])
        env.pop("EB_UPDATE_FAILED", None)
        if update.current()["version"] == before:
            env["EB_UPDATE_FAILED"] = "1"


if __name__ == "__main__":
    sys.exit(main() if "--child" in sys.argv else launch())
