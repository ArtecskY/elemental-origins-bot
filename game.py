"""อ่านหน้าเกมและกดปุ่มผ่านหน้าจอ ทุกการกดผ่าน _act() เพื่อเคารพปุ่ม 'เจ้าของใช้จอ'"""
import math
import time
from playwright.sync_api import Error as PWError
from logic import ISLES, MAPS, isle_of, map_id, parse_countdown

INIT = """
(() => { if (window.__eb) return;
  window.__eb = {bot: 0, ownerAt: 0};
  const mark = e => { if (e.isTrusted && !window.__eb.bot) window.__eb.ownerAt = Date.now(); };
  for (const t of ['pointerdown','keydown','wheel']) window.addEventListener(t, mark, {capture:true, passive:true});
})()
"""

SNAP = r"""
() => {
  const $ = s => document.querySelector(s), t = s => ($(s)?.textContent || '').trim();
  const num = s => { const v = t(s).replace(/[^\d]/g,''); return v ? +v : null; };
  const on = s => !!$(s)?.classList.contains('active');
  const slot = n => { const e = $(`[data-action="skill-${n}"][data-potion-pick]`) || $(`.skill.s${n}[data-qty]`); return e ? +e.dataset.qty : null; };
  const board = {}, mvp = {}, spots = {};
  document.querySelectorAll('#modal-layer [data-boss-countdown]').forEach(e => board[e.dataset.bossCountdown] = e.textContent.trim());
  document.querySelectorAll('#modal-layer [data-boss-mvp]').forEach(e => mvp[e.dataset.bossMvp] = e.textContent.trim());
  document.querySelectorAll('#modal-layer [data-boss-countdown]').forEach(e => {      // มินิบอสไม่มีบรรทัด MVP และแท็บที่ซ่อนอยู่อ่าน innerText ไม่ได้
    const p = (e.parentElement?.textContent || '').match(/X:\s*(\d+)\s*Y:\s*(\d+)/); if (p) spots[e.dataset.bossCountdown] = [+p[1], +p[2]]; });
  const pos = t('#coords').match(/X:(\d+) Y:(\d+)/), ch = t('#map-channel').match(/CH\s*(\d+)/), body = document.body.innerText;
  return { ready: !!$('#gold') && !!$('#auto-battle') && !!pos && $('#auto-battle').getClientRects().length > 0,
    map: t('#map-name'), pos: pos ? [+pos[1], +pos[2]] : null, channel: ch ? +ch[1] : null,
    gold: num('#gold'), hp: t('#hp-text'), hpPotions: slot(4), mpPotions: slot(5),
    auto: on('#auto-battle'), autoPotion: on('#auto-potion'), autoLoot: on('#auto-loot'),
    modal: ($('#modal-layer')?.childElementCount || 0) > 0, asleep: document.body.classList.contains('eo-power-save'),
    // หน้าต่างที่เกมวางไว้นอก #modal-layer เช่น ตลาด จดหมาย กิจกรรม ดันเจี้ยน เลือกแชแนล
    cover: [...document.querySelectorAll('[aria-modal="true"],.chw-root,.ch3-card-root')].some(e => !e.closest('#modal-layer') && e.getClientRects().length > 0),
    board, mvp, spots, dead: /FIELD BOSS DEFEATED/.test(body), replaced: /เกมเปิดอยู่บนหน้าจออื่น|เข้าสู่ระบบจากหน้าจอใหม่/.test(body),
    login: !!$('#login-form'), typed: !!($('#login-username')?.value || $('#login-password')?.value),
    hall: [...document.querySelectorAll('[data-enter-character]')].map(e => e.dataset.enterCharacter), retry: !!$('#retry-character-server'),
    slot: (() => { try { return sessionStorage.getItem('eo_hall_pick') || ''; } catch { return ''; } })(),
    iWon: /คุณคือ MVP/.test(body),
    target: $('#target-panel')?.classList.contains('hidden') ? '' : t('#target-name'),
    // ดาเมจใส่บอสใหญ่ −40% หลังชนะบอส: เกมเริ่มนับ 1 นาทีเมื่อตีบอสใหญ่ตัวถัดไปครั้งแรก ก่อนนั้นป้ายไม่มีเวลา
    rest: (() => { const m = t('.target-rest:not([hidden]) > span:last-child').match(/(\d+):(\d\d)/) || [];
      return m[1] ? +m[1] * 60 + +m[2] : 0; })(),
    targetHp: parseFloat($('#target-hp')?.style.width) || 0,
    buffsHidden: !!$('#active-buffs .bb-more'),
    bless: (() => { const e = $('#active-buffs [data-buff^="town-"]');
      return e ? {town: 'town_' + e.dataset.buff.slice(5), left: e.querySelector('.bb-time')?.textContent || ''} : null; })(),
    stamina: t('#stamina-chip b'), bossTimer: t('#boss-timer'), idle: window.__eb ? (Date.now() - window.__eb.ownerAt) / 1000 : 1e9 };
}
"""

BAG = """() => { const o = {}; document.querySelectorAll('#modal-layer article.item-slot').forEach(e => {
  const n = (e.getAttribute('aria-label') || '').trim(); if (!n) return;
  const q = (e.innerText.match(/^[\\d,]+$/m) || ['1'])[0]; o[n] = (o[n] || 0) + +q.replace(/,/g, ''); }); return o; }"""


class Interrupted(Exception):
    """เจ้าของใช้จอ หรือกดหยุด"""


class GameError(Exception):
    """ทำขั้นตอนไม่สำเร็จ"""


class Game:
    ZOOM = 0.88                                 # ขนาดฉากบนจอที่เกมใช้เมื่อหน้าต่างกว้างกว่า 1200

    def __init__(self, page, allowed, log=print, owner_idle=30):
        self.page, self._allowed, self.log, self.owner_idle = page, allowed, log, owner_idle
        self.stubborn = False
        self.spot = None                        # พิกัดบอสล่าสุดจากกระดาน

    def allowed(self):
        """หยุดทันทีถ้ากดปุ่มใช้จอ หรือเพิ่งมีคนคลิกในหน้าเกมเอง"""
        self._allowed()
        if self.page.evaluate("() => window.__eb ? (Date.now() - window.__eb.ownerAt) / 1000 : 1e9") < self.owner_idle:
            raise Interrupted("owner")

    def forget_owner(self):
        self.page.evaluate("() => { window.__eb && (window.__eb.ownerAt = 0) }")

    # ---------- พื้นฐาน ----------
    def snap(self):
        return self.page.evaluate(SNAP)

    def pause(self, sec):
        end = time.time() + sec
        while True:
            self.allowed()
            left = end - time.time()
            if left <= 0:
                return
            self.page.wait_for_timeout(min(left, 0.25) * 1000)

    def _act(self, fn):
        self.allowed()
        self.page.evaluate("() => { window.__eb && (window.__eb.bot = 1) }")
        try:
            return fn()
        finally:
            self.page.evaluate("() => { window.__eb && (window.__eb.bot = 0) }")

    def click(self, selector, timeout=4000, force=False):
        loc = self.page.locator(selector).locator("visible=true").first
        try:
            self._act(lambda: loc.click(timeout=timeout, force=force))
        except PWError as e:
            if self.page.is_closed():
                raise
            raise GameError(f"กดปุ่ม {selector} ไม่ได้ ({str(e).splitlines()[0][:60]})")

    def key(self, k):
        # ถ้าช่องแชทหรือช่องกรอกยังถูกเลือกค้างอยู่ ปุ่มลัดจะกลายเป็นตัวพิมพ์และเกมไม่รับ
        self.page.evaluate("() => { const e = document.activeElement; if (e && /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName)) e.blur(); }")
        self._act(lambda: self.page.keyboard.press(k))

    def wait(self, test, timeout, every=0.15):
        end = time.time() + timeout
        while time.time() < end:
            s = self.snap()
            if test(s):
                return s
            self.pause(every)
        return None

    # ---------- หน้าต่างในเกม ----------
    def wake(self):
        if self.snap()["asleep"]:
            self.click(".power-save", force=True)
            self.pause(0.5)

    def tidy(self):
        """เก็บหน้าจอที่เจ้าของทิ้งไว้ให้พร้อมทำงาน: แท็บ โหมดพักจอ และหน้าต่างที่เปิดค้าง"""
        if self.page.evaluate("() => document.hidden"):
            self.page.bring_to_front()
        self.wake()
        self.close()

    def close(self):
        for _ in range(5):                      # ช่องยืนยันกับหน้าต่างหลักปิดทีละชั้น
            s = self.snap()
            if not s["modal"] and (self.stubborn or not s["cover"]):
                return
            self.key("Escape")
            self.pause(0.4)
        s = self.snap()
        if s["modal"]:
            raise GameError("ปิดหน้าต่างในเกมไม่ได้")
        if s["cover"]:
            self.stubborn = True                # ไม่ใช่หน้าต่างที่ปิดด้วย Escape ได้ ทำงานต่อโดยไม่สนใจมัน
            self.log("มีหน้าต่างในเกมที่บอทปิดให้ไม่ได้ ถ้าบอทกดปุ่มไม่ติดช่วยปิดให้ด้วย")

    def to_channel(self, n):
        self.tidy()
        self.click("#map-channel")
        self.click(f'.chw-root [data-chw-move="{n}"]')
        if self.wait(lambda s: self.page.locator(".ch3-go").count() or s["channel"] == n, 4) and self.page.locator(".ch3-go").count():
            self.click(".ch3-go")
        done = self.wait(lambda s: s["ready"] and s["channel"] == n, 30, 0.5)
        self.close()
        if not done:
            raise GameError(f"ย้ายกลับแชแนล {n} ไม่สำเร็จ")
        self.pause(2)

    KEYS = {"map": "m", "boss": "f", "inventory": "bi"}

    def open(self, window, proof):
        self.wake()
        if self.page.locator(proof).count():
            return
        self.close()
        button = f'[data-window="{window}"]'
        try:                                    # ปุ่มกระเป๋าหายไปเมื่อผู้เล่นกด "ซ่อนเมนู" จึงใช้ปุ่มลัดแทน
            if not self.page.locator(button).locator("visible=true").count():
                raise GameError(f"ไม่มีปุ่ม {button} บนจอ")
            self.click(button, 1500)
        except GameError:
            if window not in self.KEYS:
                raise
            for k in self.KEYS[window]:
                self.key(k)
                if self.appears(proof, 2500):
                    return
        self.page.wait_for_selector(proof, state="attached", timeout=5000)

    def appears(self, proof, ms):
        try:
            self.page.wait_for_selector(proof, state="attached", timeout=ms)
            return True
        except PWError:
            return False

    def board(self):
        self.open("boss", "#modal-layer [data-boss-countdown]")
        s = self.wait(lambda s: s["board"] and not all("SYNC" in v for v in s["board"].values()), 5)
        if not s:
            raise GameError("อ่านกระดานบอสไม่ได้")
        return s

    def bag(self):
        self.open("inventory", "#modal-layer article.item-slot")
        items = self.page.evaluate(BAG)
        self.close()
        return items

    def set_auto(self, on):
        for _ in range(3):
            if self.snap()["auto"] == on:
                return
            self.click("#auto-battle")
            if self.wait(lambda s: s["auto"] == on, 2):
                return
        raise GameError("สลับ AUTO ไม่ได้")

    def set_targets(self, boss, only=(), alone=False):
        """ติ๊กเป้าหมาย AUTO ของแมพที่ยืนอยู่ only=รายชื่อมอนที่จะตี ถ้าไม่ใส่จะแค่เพิ่มบอสให้
        alone=ตีบอสอย่างเดียว คืนรายชื่อมอนที่ติ๊กไว้ก่อนเปลี่ยน"""
        self.open("settings", '[data-settings-tab="combat"]')
        self.click('[data-settings-tab="combat"]')
        self.pause(0.4)
        read = """() => Object.fromEntries([...document.querySelectorAll('[data-auto-monster]')].map(e => [e.value, e.checked]))"""
        now = self.page.evaluate(read)
        lost = [n for n in only if n not in now]
        if lost or not now:
            self.close()
            raise GameError(f"ไม่มี {', '.join(lost) or 'รายชื่อมอน'} ในหน้าเป้าหมาย AUTO")
        want = {n: n in only or n == boss if only or alone else (on or n == boss) for n, on in now.items()}
        for name, on in want.items():
            if now[name] != on:
                box = self.page.locator(f'label:has([data-auto-monster][value="{name}"])').first
                self._act(lambda: box.click(timeout=3000))
                self.pause(0.2)
        self.tick_boss()
        done = self.page.evaluate(read)
        self.close()
        if done != want:
            raise GameError("ตั้งเป้าหมาย AUTO ไม่สำเร็จ")
        return [n for n, on in now.items() if on and n != boss]

    def tick_boss(self):
        toggle = self.page.locator("#auto-target-boss")
        if toggle.count() and not toggle.is_checked():
            self.click("label:has(#auto-target-boss)")
            self.pause(0.2)

    def allow_bosses(self):
        """เปิดสวิตช์ให้ AUTO ตีบอสและมินิบอส ถ้าปิดอยู่ AUTO จะไม่ตีบอสในดันเจี้ยน"""
        self.open("settings", '[data-settings-tab="combat"]')
        self.click('[data-settings-tab="combat"]')
        self.pause(0.4)
        self.tick_boss()
        self.close()

    # ---------- เข้าเกม ----------
    def enter(self, slot):
        self.click(f'[data-pick-slot="{slot}"]')
        self.pause(0.5)
        self.click(f'[data-enter-character="{slot}"]')

    def load(self, url):
        self._act(lambda: self.page.goto(url, wait_until="domcontentloaded", timeout=30000))

    # ---------- เดินทาง ----------
    def warp(self, target):
        if map_id(self.snap()["map"]) == target:
            return
        self.set_auto(False)
        for attempt in range(2):
            self.open("map", f'[data-atlas-node="{target}"]')
            warp, travel = f'[data-map-warp="{target}"]', f'[data-map-travel="{target}"]'
            node = self.page.locator(f'[data-atlas-node="{target}"]').first
            self._act(lambda: node.click(force=True, timeout=4000))
            self.pause(0.5)
            if not self.page.locator(f"{warp}, {travel}").count():
                self._act(lambda: node.press("Enter", timeout=4000))
                self.pause(0.5)
            if self.page.locator(warp).count():
                self.click(warp)
                limit = 25
            elif self.page.locator(travel).count():
                self.log(f"วาร์ปตรงไป{MAPS[target]}ไม่ได้ (ต้องมี Premium) จึงเดินไปแทน")
                self.click(travel)
                limit = 240
            else:
                self.close()
                raise GameError(f"ไปแมพ{MAPS[target]}ไม่ได้ ตัวละครอาจยังไม่ปลดล็อก")
            if self.wait(lambda s: s["ready"] and map_id(s["map"]) == target, limit, 0.3):
                self.pause(1.5)
                self.close()
                return
            self.close()
        raise GameError(f"วาร์ปไป{MAPS[target]}ไม่สำเร็จ")

    def step(self, dx, dy, radius):
        """คลิกพื้นรอบตัวละคร โดยเลี่ยงจุดที่มีเมนูบัง"""
        vp = self.page.viewport_size
        cx, cy = vp["width"] / 2, vp["height"] / 2
        for r in (radius, radius * .75, radius * .5):
            x, y = cx + dx * r, cy + dy * r
            if self.page.evaluate("([x,y]) => document.elementFromPoint(x,y)?.tagName === 'CANVAS'", [x, y]):
                self._act(lambda: self.page.mouse.click(x, y))
                return True
        return False

    def walk_to(self, x, y, near, deadline, goal=None):
        """เดินไปหาพิกัด ถ้าติดสิ่งกีดขวางจะลองเบี่ยงซ้ายขวา คลิกโดน NPC จนหน้าต่าง goal เปิดก็ถือว่าถึงแล้ว"""
        turns, stuck, last = (0, -35, 35, -70, 70, -110, 110), 0, None
        while time.time() < deadline:
            s = self.snap()
            pos = s["pos"]
            if not pos:
                raise GameError("อ่านพิกัดไม่ได้")
            if s["modal"]:
                if goal and self.page.locator(goal).count():
                    return True
                self.close()
            d = math.hypot(x - pos[0], y - pos[1])
            if d <= near:
                return True
            stuck = stuck + 1 if last and math.dist(pos, last) < 25 else max(0, stuck - 1)
            last = pos
            a = math.atan2(y - pos[1], x - pos[0]) + math.radians(turns[stuck % len(turns)])
            self.step(math.cos(a), math.sin(a), max(60, min(300, d * .7)))
            self.pause(0.8 if d < 400 else 1.6)
        return False

    def walk_local(self, mark):
        """เปิดแผนที่ของแมพที่ยืนอยู่ แล้วกดจุดบนนั้นให้เกมเดินไปเอง รอจนหยุดเดิน"""
        self.open("map", '[data-atlas-tab="local"]')
        self.click('[data-atlas-tab="local"]')
        if not self.appears("#modal-layer .am-map", 4000):
            raise GameError("เปิดแผนที่ของแมพนี้ไม่ได้")
        self.click(f'#modal-layer [data-am-go="{mark}"]', force=True)
        self.pause(0.8)
        self.close()
        still, last, end = 0, None, time.time() + 45
        while still < 4 and time.time() < end:
            pos = self.snap()["pos"]
            still = still + 1 if pos == last else 0
            last = pos
            self.pause(0.4)

    def to_isle(self, isle):
        """หมู่เกาะดาราลอยฟ้า: เดินไปมินิเกทของเกาะที่ยืนอยู่ กด E แล้วเลือกเกาะปลายทาง"""
        self.set_auto(False)                    # AUTO แย่งเดินไปหามอน
        for _ in range(3):
            here = isle_of(self.snap()["pos"])
            if here == isle:
                return
            self.walk_local(f"mark:g{here}")
            self.key("e")
            if not self.appears(".sg-card", 2500):
                self.close()
                continue
            self.click(f'.sg-card .sg-pin[data-gate="{isle}"]', force=True)
            if self.wait(lambda s: s["pos"] and isle_of(s["pos"]) == isle, 8, 0.3):
                self.pause(1.5)
                self.close()
                return
            self.close()
        raise GameError(f"ไปเกาะ{ISLES[isle]}ไม่สำเร็จ")

    # ---------- บอส ----------
    def run_to_boss(self, target, limit=15):
        """กดวิ่งหาบอสบนกระดานที่เปิดอยู่ ซ้ำจนหน้าต่างปิด
        กระดานขึ้น ACTIVE ก่อนเกมรู้พิกัดบอสได้ ช่วงนั้นกดแล้วเกมไม่ทำอะไรและหน้าต่างค้าง"""
        end = time.time() + limit
        while time.time() < end:
            self.spot = self.snap()["spots"].get(target)
            if "#m" in target:                  # มินิบอสอยู่ในแท็บที่ซ่อนไว้
                self.click('[data-boss-tab="mini"]')
            self.click(f'[data-boss-route="{target}"]')
            self.pause(0.25)
            if not self.snap()["modal"]:
                return True
        self.close()
        return False

    def find_spot(self, target):
        """อ่านพิกัดบอสใหม่ กระดานที่เปิดค้างไว้ตั้งแต่ก่อนบอสเกิดจะยังไม่มีพิกัด"""
        self.spot = self.board()["spots"].get(target)
        self.close()

    def lock_boss(self, name, reach=400):
        """คลิกที่ตัวบอสให้เกมล็อกเป้า โดยหาจุดที่เคอร์เซอร์เป็นรูปมือรอบพิกัดบนกระดานบอส
        
        คืน True เมื่อช่องเป้าหมายขึ้นชื่อบอส, None ถ้ายังไม่ถึงตัวบอส"""
        s, spot = self.snap(), self.spot
        if name in s["target"]:
            return True
        if not spot or not s["pos"] or s["modal"] or math.dist(s["pos"], spot) > reach:
            return None
        arrived = s["auto"]                     # เกมเปิด AUTO เองเมื่อวิ่งถึง
        if arrived:
            self.set_auto(False)                # ไม่อย่างนั้นตัวละครเดินไปหามอนอื่นระหว่างเล็ง
        box = self.page.locator("canvas").first.bounding_box()
        if not box:
            return False
        tried, end = [], time.time() + 8
        for r in range(0, 361, 60):
            for i in range(max(1, r // 10)):
                a = 2 * math.pi * i / max(1, r // 10)
                pos = self.snap()["pos"] or s["pos"]        # ยังวิ่งอยู่ จอเลื่อนตามตัวละคร ต้องคิดใหม่ทุกจุด
                p = (box["x"] + box["width"] / 2 + (spot[0] - pos[0]) * self.ZOOM + r * math.cos(a),
                     box["y"] + box["height"] / 2 + (spot[1] - pos[1]) * self.ZOOM - 100 + r * math.sin(a))  # พิกัดคือเท้าบอส
                if time.time() > end or len(tried) >= 8:
                    return False if tried or arrived else None
                if any(math.dist(p, t) < 70 for t in tried) or not self.on_canvas(p):
                    continue
                self._act(lambda: self.page.mouse.move(*p))
                if not self.page.evaluate("() => document.querySelector('canvas').style.cursor === 'pointer'"):
                    continue
                tried.append(p)
                self._act(lambda: self.page.mouse.click(*p))
                self.pause(0.2)
                s = self.snap()
                if name in s["target"]:
                    return True
                if s["modal"]:
                    self.close()
        return False if tried or arrived else None

    def on_canvas(self, p):
        return self.page.evaluate("([x,y]) => document.elementFromPoint(x,y)?.tagName === 'CANVAS'", list(p))

    # ---------- ร้านในเมือง ----------
    SHOP, BLESS = (1520, 600), (1060, 600)      # คนขายยา กับคนให้พร ทุกเมืองธาตุใช้จุดเดียวกัน

    def talk(self, spot, proof, who):
        for _ in range(3):
            self.walk_to(*spot, 90, time.time() + 40, proof)
            if self.page.locator(proof).count():
                return
            self.key("e")
            try:
                self.page.wait_for_selector(proof, timeout=2500)
                return
            except PWError:
                self.close()
        raise GameError(f"หา{who}ไม่เจอ")

    def open_shop(self):
        self.talk(self.SHOP, "#modal-layer .svc-shop", "คนขายยา")

    def open_blessing(self):
        self.talk(self.BLESS, "#modal-layer .svc-town", "คนให้พรเมือง")
        self.click('#modal-layer [data-service-tab="bless"]')
        self.page.wait_for_selector("#modal-layer [data-town-bless]", timeout=4000)

    def blessing_left(self):
        """วินาทีที่เหลือของพรที่ใช้อยู่ ไม่มี = 0"""
        t = self.page.evaluate("() => document.querySelector('#modal-layer [data-bless-left]')?.textContent || ''")
        return parse_countdown(t) or 0

    def buy_blessing(self):
        for _ in range(3):                      # กดซ้ำเฉพาะตอนที่ยังไม่มีพร จึงไม่เสียทองสองรอบ
            self.click("#modal-layer [data-town-bless]")
            end = time.time() + 4
            while time.time() < end:
                if self.blessing_left() > 0 or self.snap()["bless"]:
                    return
                self.pause(0.3)
        raise GameError("กดรับพรแล้วไม่ได้พร")

    def potion_price(self, item):
        self.click(f'#modal-layer [data-potion-pick="{item}"]')
        self.pause(0.4)
        box = self.page.locator('#modal-layer [data-qty-input="buy"]')
        self._act(lambda: box.fill("1", timeout=3000))
        self.pause(0.3)
        text = self.page.locator("#modal-layer [data-buy-total]").inner_text()
        digits = "".join(c for c in text if c.isdigit())
        if not digits:
            raise GameError("อ่านราคายาไม่ได้")
        return int(digits)

    def buy_potion(self, item, qty, slot_key):
        """ซื้อเฉพาะปุ่ม data-potion-buy ซึ่งใช้ Gold เท่านั้น"""
        before = self.snap()[slot_key] or 0
        box = self.page.locator('#modal-layer [data-qty-input="buy"]')
        self._act(lambda: box.fill(str(qty), timeout=3000))
        self.pause(0.3)
        if int(box.input_value()) != qty:
            raise GameError("ใส่จำนวนยาไม่ตรง จึงไม่ซื้อ")
        self.click(f'#modal-layer [data-potion-buy="{item}"]')
        self.pause(0.6)
        ok = self.page.get_by_role("button", name="ซื้อเลย", exact=True)
        if ok.count():
            self._act(lambda: ok.first.click(timeout=3000))
        if not self.wait(lambda s: (s[slot_key] or 0) > before, 5):
            raise GameError("กดซื้อแล้วจำนวนยาไม่เพิ่ม")
