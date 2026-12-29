"""บอสยักษ์บุกเมือง: ไปรอตามป้ายในเกม ล็อกบอสก่อนแล้วค่อยเปิด AUTO ปั๊มยา หลุดเป้าหรือตายก็กลับไปล็อกใหม่"""
import time
from datetime import datetime, timedelta, timezone

from playwright.sync_api import Error as PWError

from game import GameError
from logic import MAPS, map_id

SLOTS = ((13, 0), (21, 0))           # เวลาปกติ ใช้แค่กันไม่ให้เริ่มงานยาวก่อนบอสมา เวลาจริงดูจากป้าย
LEAD = 240                           # ออกไปรอก่อนกี่วินาที
UNITS = {"K": 1e3, "M": 1e6, "B": 1e9}

READ = r"""() => {
  const r = document.getElementById('eo-inv'), c = document.getElementById('eo-inv-card'), o = {phase: '', card: c ? c.innerText : ''};
  if (!r || r.hidden) return o;
  if (r.dataset.kind === 'chip') r.querySelector('.inv-chip').click();
  const t = s => (r.querySelector(s)?.textContent || '').trim(), go = r.querySelector('.inv-go');
  const line = n => { const e = [...r.querySelectorAll('.inv-line')].find(e => !e.hidden && e.querySelector('.inv-label')?.textContent === n); return e ? e.querySelector('.inv-value').textContent.trim() : ''; };
  return {...o, phase: r.dataset.phase || '', kind: r.dataset.kind, time: t('.inv-head .inv-time'), map: line('แมพของคุณ'), dmg: line('ดาเมจ'), rank: line('อันดับ'),
    hp: t('.inv-pct'), go: go && !go.hidden ? go.textContent : ''}; }"""

# กดยาในหน้าเกมเอง เพราะต้องเร็วกว่าที่โปรแกรมสั่งทีละครั้ง หยุดเองถ้าโปรแกรมเงียบเกิน 3 วินาที
PUMP = r"""on => { const P = window.__ebPump ||= {n: 0}; P.at = Date.now(); if (!on) { clearInterval(P.id); P.id = 0; return P.n; } if (P.id) return P.n;
  const bar = id => { const m = (document.getElementById(id)?.textContent || '').split('/').map(x => +x.replace(/\D/g, '')); return m.length === 2 && m[1] ? m : null; };
  let i = 0; P.id = setInterval(() => { if (Date.now() - P.at > 3000) { clearInterval(P.id); P.id = 0; return; }
    const h = bar('hp-text'), m = bar('mp-text'), use = n => document.querySelector(`[data-action="skill-${n}"][data-potion-pick]`)?.click();
    if (!h || h[0] <= 0) return; if (h[0] < h[1] * .95) { use(4); P.n++; } if (++i % 10 === 0 && m && m[0] < m[1] * .5) use(5); }, 60); return P.n; }"""


def number(text):
    """'12.3M' -> 12300000"""
    text = (text or "").replace(",", "")
    try:
        return float(text[:-1]) * UNITS[text[-1]] if text[-1:] in UNITS else float(text or 0)
    except ValueError:
        return 0


def seconds(text):
    m, _, s = (text or "").partition(":")
    return int(m) * 60 + int(s) if m.isdigit() and s.isdigit() else None


def read(g):
    s = g.page.evaluate(READ)
    s["left"] = seconds(s.get("time"))
    return s


def due(s):
    """ถึงเวลาทิ้งงานอื่นไปหาบอสยักษ์หรือยัง"""
    if s["left"] is None:
        return False
    return s["left"] <= LEAD if s["phase"] == "warn" else s["phase"] == "live" and s["left"] > 20


def until_slot(now=None):
    """เหลือกี่วินาทีถึงรอบปกติถัดไป (เวลาไทย)"""
    now = now or datetime.now(timezone(timedelta(hours=7)))
    return min((now.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=d) - now).total_seconds()
               for h, m in SLOTS for d in (0, 1) if now.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=d) > now)


def press(g):
    """ปุ่มบนป้าย: อยู่ไกลจะพาเดิน อยู่ใกล้จะล็อกเป้าบอส เกมซ่อนปุ่มตอนตีอยู่แต่ยังใช้ล็อกซ้ำได้"""
    g._act(lambda: g.page.evaluate("() => document.querySelector('#eo-inv .inv-go')?.click()"))


def play(g, log, status, limit=1500):
    """อยู่กับบอสยักษ์จนจบรอบ คืนข้อความสรุป หรือ None ถ้าไม่เห็นผล"""
    best, up, walked, gone, deaths, alive, start = 0, 0, 0, 0, 0, True, time.time()
    target, last = None, {}
    g.close()
    try:
        while time.time() - start < limit:
            s, snap = read(g), g.snap()
            if s["card"]:
                text = " ".join(s["card"].split())[:300]
                if last.get("dmg"):
                    text = f"เราทำดาเมจ {last['dmg']} อันดับ {last['rank']} ตาย {deaths} ครั้ง · " + text
                try:
                    g.click("#eo-inv-card .inv-card-ok", 2000)
                except GameError:
                    pass
                return text
            if not s["phase"]:                       # ป้ายหายก่อนแผงสรุปขึ้น หรือกำลังโหลดแมพ
                gone = gone or time.time()
                if time.time() - gone > 15:
                    return None
                g.pause(0.3)
                continue
            gone = 0
            target = map_id(s["map"]) or target
            if not snap["ready"]:
                g.pause(0.5)
                continue
            if target and map_id(snap["map"]) != target:
                status(f"ไปหาบอสยักษ์ที่{MAPS[target]}")
                g.warp(target)
                up = walked = 0
                continue
            if s["phase"] == "warn":
                status(f"รอบอสยักษ์ อีก {s['time']}")
                g.set_auto(False)
                if time.time() - walked > 20:
                    press(g)
                    walked = time.time()
                g.pause(0.3)
                continue
            g.page.evaluate(PUMP, True)
            hp = (snap["hp"] or "").split("/")[0].replace(",", "").strip()
            if hp == "0":                            # ตาย รอเกมพาฟื้น แล้วกลับไปล็อกใหม่
                deaths, alive, up = deaths + alive, False, 0
                g.pause(0.3)
                continue
            alive = True
            if s["dmg"]:
                last = s
            status(f"ตีบอสยักษ์ เหลือ {s['hp']}" + (f" · {s['dmg']} อันดับ {s['rank']}" if s["dmg"] else ""))
            dmg = number(s["dmg"])
            if dmg > best:
                best, up = dmg, time.time()
            if time.time() - up < 3:                 # ดาเมจยังขึ้นอยู่ ไม่ต้องยุ่ง
                g.set_auto(True)
            elif s["go"] == "ไปที่บอส":
                g.set_auto(False)                    # AUTO จะไปหามอนใกล้ตัวและยกเลิกการเดิน
                press(g)
                end = time.time() + 9
                while time.time() < end and read(g)["go"] == "ไปที่บอส":
                    g.page.evaluate(PUMP, True)
                    g.pause(0.2)
                press(g)                             # ถึงแล้ว ล็อกบอสก่อน
                g.set_auto(True)
                up = time.time()
            else:
                press(g)
                g.set_auto(True)
                up = time.time()
            g.pause(0.2)
    finally:
        try:
            g.page.evaluate(PUMP, False)
        except PWError:
            pass
    return None
