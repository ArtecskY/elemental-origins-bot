"""วิหารสี่ธาตุ: หลบวงเตือน เดินเข้าประตู กดยา และลงเองวันละครั้งถ้าตั้งไว้"""
import json
import time
from datetime import datetime, timedelta, timezone

from playwright.sync_api import Error as PWError

from game import GameError

NAME = "วิหารสี่ธาตุ"
LEVELS = {"easy": "ง่าย", "normal": "ปกติ", "hard": "ยาก"}
TRIES = 3                            # แพ้ครบแล้วเลิกลงเองของวันนั้น แพ้ไม่เสียสิทธิ์
ENDED = {"won": "ชนะ", "lost": "แพ้ ล้มหมด", "timeout": "หมดเวลา", "left": "ออกมาแล้ว", "closed": "วิหารปิด"}
ROOMS = {"earth": "ห้องดิน", "water": "ห้องน้ำ", "wind": "ห้องลม", "fire": "ห้องไฟ", "hall": "เจ้าวิหาร"}

LOBBY = """() => ({
  free: !!document.querySelector('.tp-right.is-free'), used: !!document.querySelector('.tp-right.is-used'),
  party: !!document.querySelector('.tp-members'),
  levels: Object.fromEntries([...document.querySelectorAll('[data-tp-level]')].map(b => [b.dataset.tpLevel,
    {on: b.classList.contains('is-on'), why: b.querySelector('em')?.textContent || ''}])),
  go: (() => { const b = document.querySelector('[data-tp-go]'); return !!b && !b.hidden && b.getAttribute('aria-disabled') !== 'true'; })() })"""


class Day:
    """จำว่าวันนี้ลงไปกี่รอบแล้ว วันใหม่ตามเวลาไทย"""

    def __init__(self, path, tries=TRIES):
        self.path, self.tries = path, tries
        try:
            self.data = json.loads(path.read_text(encoding="utf8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self):
        day = f"{datetime.now(timezone(timedelta(hours=7))):%Y-%m-%d}"
        if self.data.get("day") != day:
            self.data = {"day": day, "tries": 0, "done": False}
        return self.data

    def set(self, **new):
        self.get().update(new)
        self.path.write_text(json.dumps(self.data), encoding="utf8")

    def open(self):
        d = self.get()
        return not d["done"] and d["tries"] < self.tries


def inside(snap):
    return (snap["map"] or "").startswith(NAME)


def until(g, test, sec):
    """รอจนจริง โดยยังหยุดได้ทันทีถ้าเจ้าของแตะจอ"""
    end = time.time() + sec
    while time.time() < end:
        v = test()
        if v:
            return v
        g.pause(0.2)
    return None


def enter(g, level, day, log):
    """เปิดหน้าวิหารแล้วเข้า คืน True ถ้าเข้าไปแล้ว ไม่กดเข้าถ้าสิทธิ์วันนี้หมดหรืออยู่ในปาร์ตี้"""
    look = lambda: g.page.evaluate(LOBBY)
    g.warp("capital")
    g.set_auto(False)
    g.click('[data-action="dungeons-open"]')
    until(g, lambda: g.page.locator('[data-dgh-go="temple"]').count(), 6)
    g.click('[data-dgh-go="temple"]')
    s = until(g, lambda: (lambda x: x if x["levels"] and (x["free"] or x["used"]) else None)(look()), 45)
    if not s:
        raise GameError("เปิดหน้าวิหารไม่ได้")
    if s["party"]:
        log("อยู่ในปาร์ตี้ บอทไม่กดเข้าวิหารให้ เข้าเองแล้วบอทจะช่วยหลบ")
        g.close()
        return False
    why = "วันนี้รับของวิหารครบแล้ว" if not s["free"] else f"ลงวิหารระดับ{LEVELS[level]}ไม่ได้: {s['levels'][level]['why']}" \
        if s["levels"].get(level, {"why": "ไม่มีระดับนี้"})["why"] else ""
    if why:
        day.set(done=True)
        log(why + " วันนี้จะไม่ลงเองแล้ว")
        g.close()
        return False
    if not s["levels"][level]["on"]:
        g.click(f'[data-tp-level="{level}"]')
    if not until(g, lambda: (lambda x: x["go"] and x["levels"].get(level, {}).get("on"))(look()), 10):
        raise GameError("เลือกระดับวิหารไม่สำเร็จ")
    g.pause(1)                       # เกมตรวจระดับที่เลือกกับเซิร์ฟก่อน
    g.click("[data-tp-go]")
    if not until(g, lambda: inside(g.snap()), 25):
        raise GameError("กดเข้าวิหารแล้วไม่เข้า")
    return True


def play(g, log, status, limit=1500):
    """เล่นจนจบรอบ คืนผลเป็น won/lost/timeout/left/closed หรือ None ถ้าออกมาก่อน"""
    g.wake()
    g.page.evaluate(JS)
    g.page.evaluate("() => temple.start('calm')")
    room, blind, start = None, time.time(), time.time()
    try:
        while time.time() - start < limit:
            s = g.page.evaluate("() => temple.beat()")
            if s["state"]:
                blind = time.time()
            if s["state"] in ENDED or s["end"]:
                g.pause(6)           # รอของรางวัลขึ้น
                end = g.page.evaluate("() => temple.beat()")["end"]
                log(f"วิหารจบ: {ENDED.get(s['state'], 'จบรอบ')}" + (" · " + " ".join(end.split())[:200] if end else ""))
                try:
                    g.click(".tp-summary .is-primary", 3000)
                except GameError:
                    pass             # เกมพากลับเองอยู่แล้ว
                until(g, lambda: not inside(g.snap()), 40)
                return s["state"] or "closed"
            if not inside(g.snap()):
                return None
            if time.time() - blind > 40:
                raise GameError("อยู่ในวิหารแต่อ่านข้อมูลห้องไม่ได้")
            now = ROOMS.get(s["room"], s["room"])
            if now and (now, s["seq"]) != room:
                room = (now, s["seq"])
                log(f"วิหาร: {now}")
            status(f"วิหาร: {now or 'กำลังเริ่ม'}")
            g.pause(0.4)
    finally:
        try:
            g.page.evaluate("() => window.temple && temple.stop()")
        except PWError:
            pass
    raise GameError("อยู่ในวิหารนานเกินไป")


JS = r"""
// วิหารสี่ธาตุ v2 (ใช้เดี่ยวได้): หลบวงเตือน เดินเข้าประตู เปิด AUTO กดยา
// อ่านข้อมูลที่เกมส่งมาวาดบนจออย่างเดียว ไม่แก้ข้อมูลเกม
(() => {
  const D = window.__tdg = { v: 2, on: false, door: 'calm', hpPct: .85, mpPct: .6, T: null, off: 0, log: [], hits: [], spd: 260, acts: {}, moves: 0, keys: {}, FEET: 42 };
  if (!window.__tdgFetch) {
    const f0 = window.__tdgFetch = window.fetch;
    window.fetch = async function (...a) {
      const r = await f0.apply(this, a);
      try {
        const u = typeof a[0] === 'string' ? a[0] : a[0]?.url || String(a[0]);
        if (u.includes('/api/temple')) r.clone().json().then(j => window.__tdg.take(j)).catch(() => 0);
      } catch { /* ไม่ให้กระทบเกม */ }
      return r;
    };
  }
  D.take = j => {
    const t = j?.temple; if (!t) return;
    D.raw = j; D.T = t; D.off = (+t.serverNow || Date.now()) - Date.now(); D.got = Date.now();
    for (const c of t.casts || []) if (!D.acts[c.id]) {
      D.acts[c.id] = 1;
      D.log.push([new Date().toLocaleTimeString(), c.name || c.skill, c.weight, Math.round(c.startsAt - t.serverNow), Math.round(c.endsAt - t.serverNow), (c.zones || []).map(z => z.shape + ':' + Math.round(z.radius || z.width || 0)).slice(0, 4).join(','), (c.cover || []).length]);
    }
    for (const h of j.me?.hurt || []) { const k = h.at + ':' + h.amount; if (!D.acts[k]) { D.acts[k] = 1; D.hits.push([h.at, h.amount, h.outcome, h.by]); } }
  };
  const inZone = (p, z, m) => {
    const dx = p.x - z.x, dy = (p.y - z.y) * 2, d = Math.hypot(dx, dy);
    if (z.shape === 'line' || z.shape === 'box') {
      const c = Math.cos(z.angle || 0), s = Math.sin(z.angle || 0);
      return Math.abs(dx * c + dy * s) <= z.length / 2 + m && Math.abs(-dx * s + dy * c) <= z.width / 2 + m;
    }
    if (z.shape === 'ring') return d <= z.radius + m && d >= (z.inner || 0) - m;
    if (z.shape === 'cone') {
      if (d > z.radius + m) return false; if (d < 30) return true;
      let a = Math.atan2(dy, dx) - (z.angle || 0); a = Math.atan2(Math.sin(a), Math.cos(a));
      return Math.abs(a) <= (z.spread || .5) + m / d;
    }
    return d <= (z.radius || 0) + m;
  };
  const POLY = {
    earth: [[736, 376], [1826, 376], [2157, 533], [2360, 954], [2040, 1252], [514, 1252], [202, 954], [406, 533]],
    wind: [[815, 364], [1750, 364], [2081, 541], [2144, 596], [2284, 919], [1952, 1186], [608, 1186], [284, 919], [434, 563], [484, 528]],
    hall: [[766, 448], [1802, 448], [2153, 609], [2314, 957], [2034, 1220], [526, 1220], [246, 957], [407, 610]],
  };
  const inPoly = (p, P) => { let r = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if ((P[i][1] > p.y) !== (P[j][1] > p.y) && p.x < (P[j][0] - P[i][0]) * (p.y - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) r = !r; return r; };
  const okSpot = p => { const P = POLY[D.T?.zone?.id] || POLY.hall; return [[40, 0], [-40, 0], [0, 26], [0, -26]].every(([a, b]) => inPoly({ x: p.x + a, y: p.y + b }, P)); };
  D.me = () => { const m = document.body.innerText.match(/X:\s*(\d+)\s*Y:\s*(\d+)/); return m ? { x: +m[1], y: +m[2] + D.FEET } : null; };
  // จำนวนครั้งที่จะโดนถ้าเดินจาก a ไป b ด้วยความเร็ว spd
  D.risk = (a, b, now, M = 16) => {
    const dist = Math.hypot(b.x - a.x, b.y - a.y), T = D.T; let bad = 0;
    const at = ms => { const k = dist ? Math.min(1, D.spd * ms / 1000 / dist) : 1; return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k }; };
    for (const c of T.casts || []) {
      const left = c.endsAt - now; if (left < -120 || left > 3200) continue;
      const cov = c.cover || [];
      for (const dt of [-60, 90]) {
        const p = at(Math.max(0, left + dt));
        if (cov.some(v => Math.hypot(p.x - v.x, (p.y - v.y) * 2) < (v.radius || 95) - 14)) continue;
        if ((c.zones || []).some(z => inZone(p, z, M))) { bad += c.weight === 'heavy' ? 3 : c.weight === 'medium' ? 2 : 1; break; }
      }
    }
    for (const f of T.floors || []) for (let ms = 0; ms <= 1200; ms += 200) if (now + ms >= f.from - 80 && now + ms < f.until && (f.zones || []).some(z => inZone(at(ms), z, 6))) { bad += .5; }
    return bad;
  };
  const code = { w: 87, a: 65, s: 83, d: 68 };
  const key = (k, dn) => { if (!!D.keys[k] === dn) return; D.keys[k] = dn; const e = new KeyboardEvent(dn ? 'keydown' : 'keyup', { key: k, code: 'Key' + k.toUpperCase(), keyCode: code[k], which: code[k], bubbles: true }); window.dispatchEvent(e); };
  D.free = () => { for (const k in code) key(k, false); };
  D.steer = (a, b) => { const dx = b.x - a.x, dy = b.y - a.y; key('d', dx > 9); key('a', dx < -9); key('s', dy > 7); key('w', dy < -7); return Math.abs(dx) <= 9 && Math.abs(dy) <= 7; };
  let last = null, goal = null;
  D.tick = () => {
    const T = D.T, a = D.me();
    if (D.on && T?.state === 'doors' && Date.now() - D.got < 2500) { goal = null; return; }
    if (!D.on || !T || !a || Date.now() - D.got > 2500 || !['fight', 'lord'].includes(T.state) || document.body.classList.contains('game-modal-open')) { D.free(); goal = null; return; }
    const now = Date.now() + D.off;
    if (last && D.moves && Date.now() - last.t > 350) { const v = Math.hypot(a.x - last.x, a.y - last.y) / (Date.now() - last.t) * 1000; if (goal && v > 120 && v < 700) D.spd = D.spd * .8 + v * .2; last = null; }
    if (!last) last = { ...a, t: Date.now() };
    if (goal) {
      if (D.risk(a, a, now) === 0) { goal = null; D.free(); return; }
      if (D.risk(a, goal, now) <= goal.r && !D.steer(a, goal)) return;
      goal = null;
    }
    const stay = D.risk(a, a, now); if (!stay) { D.free(); return; }
    const foe = (T.enemies || []).filter(e => e.hp > 0).sort((p, q) => Math.hypot(p.x - a.x, p.y - a.y) - Math.hypot(q.x - a.x, q.y - a.y))[0];
    let best = null;
    const spots = []; for (let r = 40; r <= 640; r += 40) for (let i = 0; i < 20; i++) spots.push({ x: a.x + Math.cos(i * Math.PI / 10) * r, y: a.y + Math.sin(i * Math.PI / 10) * r * .75 });
    for (const c of T.casts || []) for (const v of c.cover || []) spots.push({ x: v.x, y: v.y });
    for (const s of spots) {
      if (!okSpot(s)) continue;
      const r = D.risk(a, s, now), d = Math.hypot(s.x - a.x, s.y - a.y), sc = r * 1000 + d + (foe ? .35 * Math.hypot(s.x - foe.x, s.y - foe.y) : 0);
      if (!best || sc < best.sc) best = { ...s, r, sc };
    }
    if (best && best.r < stay) { goal = best; D.moves++; D.steer(a, goal); } else D.free();
  };
  const $ = id => document.getElementById(id);
  const auto = on => { const b = $('auto-battle'); if (b && (b.className === 'active') !== on) b.click(); };
  const bar = id => { const m = ($(id)?.textContent || '').split('/').map(x => +x.replace(/\D/g, '')); return m.length === 2 && m[1] ? m : null; };
  const inTemple = () => D.T && Date.now() - D.got < 2500;
  let wasDoors = false;
  D.flow = () => {
    if (!D.on || !inTemple()) return;
    const s = D.T.state;
    if (s === 'doors' && D.T.doors) {
      wasDoors = true; auto(false);
      const a = D.me(), d = D.T.doors[D.door] || D.T.doors.calm;
      if (a && d && D.steer(a, d)) D.free();
    } else {
      if (wasDoors) { wasDoors = false; D.free(); }
      const hp = bar('hp-text');
      if (['fight', 'lord', 'pause', 'calm'].includes(s) && hp && hp[0] > 0) auto(true);
    }
  };
  D.drink = () => {
    if (!D.on || !inTemple() || !['fight', 'lord'].includes(D.T.state)) return;
    const hp = bar('hp-text'), mp = bar('mp-text');
    if (!hp || hp[0] <= 0) return;
    if (hp[0] < hp[1] * D.hpPct) document.querySelector('[data-action="skill-4"]')?.click();
    if (mp && mp[0] < mp[1] * D.mpPct) document.querySelector('[data-action="skill-5"]')?.click();
  };
  // บอทส่งสัญญาณมาเรื่อยๆ ถ้าเงียบเกิน 3 วินาที (โปรแกรมปิดหรือเจ้าของใช้จอ) ให้ปล่อยปุ่มทันที
  const lone = () => D.on && D.beat && Date.now() - D.beat > 3000;
  const safe = f => () => { try { if (lone()) temple.stop(); f(); } catch (e) { D.err = String(e); D.free(); } };
  for (const i of window.__tdgT || []) clearInterval(i);
  clearInterval(window.__tdgI);
  window.__tdgT = [setInterval(safe(D.tick), 40), setInterval(safe(D.flow), 80), setInterval(safe(D.drink), 200)];
  window.temple = {
    start: (door = 'calm') => { D.door = door === 'trial' ? 'trial' : 'calm'; D.on = true; return 'เปิดแล้ว ประตู: ' + D.door; },
    beat: () => { D.beat = Date.now(); return { state: Date.now() - D.got < 5000 ? D.T?.state : null, room: D.T?.zone?.id, seq: D.T?.zone?.seq, end: document.querySelector('.tp-summary')?.innerText || '' }; },
    stop: () => { D.on = false; D.free(); return 'หยุดแล้ว'; },
    status: () => ({ on: D.on, state: D.T?.state, room: D.T?.zone?.id, left: D.T ? Math.round((D.T.roundEndsAt - D.T.serverNow) / 1000) : null, moves: D.moves, monsters: (D.T?.enemies || []).map(e => `${e.name} ${e.hp}/${e.max}`), hits: D.hits.slice(-5), warnings: D.log.slice(-5), err: D.err }),
  };
  return 'โหลดแล้ว v' + D.v + ' · พิมพ์ temple.start() เพื่อเริ่ม';
})();
"""
