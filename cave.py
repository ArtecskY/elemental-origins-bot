"""ถ้ำเขาวงกต: เปิด AUTO หลบวงเตือน กดยา เปิดหีบ แล้วกลับมาฟาร์ม วันละ 2 รอบ"""
import time

from playwright.sync_api import Error as PWError

from game import GameError
from temple import Day, until

NAME = "ถ้ำเขาวงกต"
LEVELS = {"easy": "ง่าย", "normal": "ปกติ", "hard": "ยาก"}
PHASES = {"wait": "รอเริ่ม", "maze": "เก็บมอน", "boss": "ตีบอส", "chest": "ไปเปิดหีบ", "done": "ไปเปิดหีบ"}

LOBBY = """() => { const w = document.querySelector('#lab-lobby'), b = w?.querySelector('.lab-enter'), r = w?.querySelector('.lab-runs-count');
  return w && r && b ? {left: +r.textContent.split('/')[0], party: w.querySelectorAll('.lab-member').length, level: w.querySelector('.lab-diff.is-on')?.dataset.diff || '',
    go: !b.disabled, back: b.classList.contains('is-back'), why: (w.querySelector('.lab-issues')?.innerText || '').trim()} : null; }"""


def inside(snap):
    return (snap["map"] or "").startswith(NAME)


def shut(g):
    if g.page.locator("#lab-lobby .lab-x").count():
        g.click("#lab-lobby .lab-x")


def enter(g, level, day, log):
    """ไปปากถ้ำที่ทุ่งกำเนิดแล้วเข้า คืน True ถ้าเข้าไปแล้ว ไม่กดเข้าถ้าสิทธิ์หมดหรืออยู่ในปาร์ตี้"""
    look = lambda: g.page.evaluate(LOBBY)
    g.warp("origin")
    g.set_auto(False)
    g.allow_bosses()
    g.click('[data-action="dungeons-open"]')
    until(g, lambda: g.page.locator('[data-dgh-go="cave"]').count(), 6)
    g.click('[data-dgh-go="cave"]')           # เกมพาเดินไปปากถ้ำแล้วเปิดหน้าต่างให้
    s = until(g, look, 45)
    if not s:
        raise GameError("เปิดหน้าถ้ำเขาวงกตไม่ได้")
    if s["party"] > 1:
        log("อยู่ในปาร์ตี้ บอทไม่กดเข้าถ้ำให้ เข้าเองแล้วบอทจะช่วยเล่น")
        shut(g)
        return False
    if s["left"] < 1 and not s["back"]:
        day.set(done=True)
        log("สิทธิ์ถ้ำเขาวงกตวันนี้หมดแล้ว")
        shut(g)
        return False
    if not s["back"]:
        g.click(f'#lab-lobby .lab-diff[data-diff="{level}"]')
        s = until(g, lambda: (lambda x: x if x and x["go"] and x["level"] == level else None)(look()), 12)
        if not s:
            why = (look() or {}).get("why") or "ปุ่มเข้ายังกดไม่ได้"
            shut(g)
            raise GameError(f"เข้าถ้ำเขาวงกตไม่ได้: {' '.join(why.split())[:120]}")
    g.click("#lab-lobby .lab-enter")
    if not until(g, lambda: inside(g.snap()), 30):
        raise GameError("กดเข้าถ้ำแล้วไม่เข้า")
    return True


def play(g, log, status, limit=720):
    """เล่นจนจบรอบ คืน done หรือ lost หรือ None ถ้าออกมาก่อน"""
    g.wake()
    g.page.evaluate(JS)
    g.page.evaluate("() => maze.start()")
    blind = start = time.time()
    seen = shown = None
    try:
        while time.time() - start < limit:
            s = g.page.evaluate("() => maze.beat()")
            if s["phase"]:
                blind = time.time()
            if s["end"]:
                g.page.evaluate("() => maze.stop()")
                won = s["phase"] == "done"
                log(f"ถ้ำเขาวงกต: {'ชนะ' if won else 'ไม่ผ่าน'} · " + " ".join(s["end"].split())[:260])
                g.click(".lab-summary .is-primary")
                until(g, lambda: not inside(g.snap()), 40)
                return "done" if won else "lost"
            if not inside(g.snap()):
                return None
            if time.time() - blind > 40:
                raise GameError("อยู่ในถ้ำแต่อ่านข้อมูลไม่ได้")
            if s["phase"] == "done" and not s["opened"]:
                shown = shown or time.time()
                if time.time() - shown > 12:       # สคริปต์กด E ไปแล้วยังไม่เปิด ลองกดจากคีย์บอร์ดจริง
                    g.key("e")
                    shown = time.time() - 9
            text = PHASES.get(s["phase"], "กำลังเข้า") + (f" เหลือ {s['left']}/{s['total']}" if s["phase"] == "maze" else "")
            status(f"ถ้ำเขาวงกต: {text}")
            if s["phase"] and s["phase"] != seen:
                seen = s["phase"]
                if seen in ("maze", "boss"):
                    log(f"ถ้ำเขาวงกต: {PHASES[seen]}")
            g.pause(0.4)
    finally:
        try:
            g.page.evaluate("() => window.maze && maze.stop()")
        except PWError:
            pass
    raise GameError("อยู่ในถ้ำนานเกินไป")


JS = r"""
// ถ้ำเขาวงกต v1 (ใช้เดี่ยวได้): เปิด AUTO หลบวงเตือน กดยา เดินไปเปิดหีบเมื่อชนะ
// อ่านข้อมูลที่เกมส่งมาวาดบนจออย่างเดียว ไม่แก้ข้อมูลเกม
(() => {
  const D = window.__mzg = { v: 1, on: false, hpPct: .85, mpPct: .5, mobPct: .5, T: null, off: 0, acts: {}, log: [], spd: 260, moves: 0, keys: {}, FEET: 42, marks: [] };
  if (!window.__mzgFetch) {
    const f0 = window.__mzgFetch = window.fetch;
    window.fetch = async function (...a) {
      const r = await f0.apply(this, a);
      try {
        const u = typeof a[0] === 'string' ? a[0] : a[0]?.url || String(a[0]);
        if (u.includes('/api/labyrinth')) r.clone().json().then(j => window.__mzg.take(j)).catch(() => 0);
      } catch { /* ไม่ให้กระทบเกม */ }
      return r;
    };
  }
  // ---------- แผนที่: เกมสร้างจาก seed ที่ส่งมา จึงสร้างซ้ำได้เหมือนกัน ----------
  const COLS = 17, ROWS = 13, B = 192, DIR = [[0, -1], [1, 0], [0, 1], [-1, 0]];
  const inHall = (x, y) => x >= 6 && x <= 10 && y >= 5 && y <= 7;
  D.build = seed => {
    let i = Number(seed) >>> 0 || 2654435769;
    const rnd = () => { i = i + 1831565813 >>> 0; let r = i; r = Math.imul(r ^ r >>> 15, r | 1); r ^= r + Math.imul(r ^ r >>> 7, r | 61); return ((r ^ r >>> 14) >>> 0) / 4294967296; };
    const a = 8, o = 6, n = new Uint8Array(COLS * ROWS).fill(1), id = (x, y) => y * COLS + x, open = (x, y) => { n[id(x, y)] = 0; }, seen = new Uint8Array(a * o), st = [[0, 5]];
    seen[5 * a] = 1; open(1, 11);
    while (st.length) {
      const [m, y] = st[st.length - 1];
      const f = DIR.map(([p, q]) => [m + p, y + q, p, q]).filter(([p, q]) => p >= 0 && q >= 0 && p < a && q < o && !seen[q * a + p]);
      if (!f.length) { st.pop(); continue; }
      const [M, x, R, q] = f[Math.floor(rnd() * f.length) % f.length];
      seen[x * a + M] = 1; open(2 * m + 1 + R, 2 * y + 1 + q); open(2 * M + 1, 2 * x + 1); st.push([M, x]);
    }
    for (let m = 0; m < o; m++) for (let y = 0; y < a; y++) {
      if (DIR.filter(([p, q]) => n[id(2 * y + 1 + p, 2 * m + 1 + q)] === 0).length !== 1 || rnd() >= .6) continue;
      const f = DIR.filter(([p, q]) => y + p >= 0 && m + q >= 0 && y + p < a && m + q < o && n[id(2 * y + 1 + p, 2 * m + 1 + q)] === 1);
      if (f.length) { const [p, q] = f[Math.floor(rnd() * f.length) % f.length]; open(2 * y + 1 + p, 2 * m + 1 + q); }
    }
    for (let y = 5; y <= 7; y++) for (let x = 6; x <= 10; x++) open(x, y);
    const rooms = [];
    for (const [m, y] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
      const f = [];
      for (const x of y ? [o - 2] : [1]) for (let R = m ? a - 3 : 1; R <= (m ? a - 2 : 2); R++) {
        const q = 2 * R + 1, L = 2 * x + 1;
        if (R + Math.abs(x - 5) <= 2 || q - 1 < 1 || L - 1 < 1 || q + 1 > COLS - 2 || L + 1 > ROWS - 2
          || [-1, 0, 1].some(d => [-1, 0, 1].some(e => inHall(q + d, L + e) || inHall(q + d * 2, L + e * 2)))
          || rooms.some(d => Math.abs(d[0] - q) + Math.abs(d[1] - L) < 6)) continue;
        f.push([q, L]);
      }
      if (!f.length) continue;
      const M = f[Math.floor(rnd() * f.length) % f.length];
      for (let x = -1; x <= 1; x++) for (let R = -1; R <= 1; R++) open(M[0] + R, M[1] + x);
      rooms.push(M);
    }
    return n;
  };
  const wall = (x, y) => { const bx = Math.floor(x / B), by = Math.floor(y / B); return bx < 0 || by < 0 || bx >= COLS || by >= ROWS || D.grid[by * COLS + bx] === 1; };
  const okSpot = p => [[34, 0], [-34, 0], [0, 26], [0, -26]].every(([a, b]) => !wall(p.x + a, p.y + b));
  const clear = (a, b) => { const n = Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / 24) || 1; for (let i = 1; i <= n; i++) if (!okSpot({ x: a.x + (b.x - a.x) * i / n, y: a.y + (b.y - a.y) * i / n })) return false; return true; };
  // ช่องถัดไปของทางสั้นที่สุดจาก a ไป b
  D.step = (a, b) => {
    const c = p => Math.floor(p.y / B) * COLS + Math.floor(p.x / B), from = c(a), to = c(b), dist = new Int16Array(COLS * ROWS).fill(-1), q = [to]; dist[to] = 0;
    if (from === to) return b;
    for (let i = 0; i < q.length; i++) for (const [dx, dy] of DIR) { const x = q[i] % COLS + dx, y = Math.floor(q[i] / COLS) + dy, k = y * COLS + x; if (x < 0 || y < 0 || x >= COLS || y >= ROWS || D.grid[k] || dist[k] >= 0) continue; dist[k] = dist[q[i]] + 1; q.push(k); }
    for (const [dx, dy] of DIR) { const k = from + dy * COLS + dx; if (dist[k] >= 0 && dist[k] === dist[from] - 1) return { x: (k % COLS + .5) * B, y: (Math.floor(k / COLS) + .5) * B }; }
    return null;
  };
  D.take = t => {
    if (!t || !t.phase || !Array.isArray(t.enemies)) return;
    if (D.seed !== t.seed) { D.seed = t.seed; D.grid = D.build(t.seed); D.marks = []; D.acts = {}; }
    if (D.T?.phase !== t.phase) D.marks.push([t.phase, Math.round((t.serverNow - (D.t0 ||= t.serverNow)) / 1000)]);
    D.T = t; D.off = t.serverNow - Date.now(); D.got = Date.now();
    for (const c of t.casts || []) if (!D.acts[c.id]) {
      D.acts[c.id] = 1; const e = t.enemies.find(e => e.lane === c.caster);
      D.log.push([e?.role, e?.name, c.name, Math.round(c.startsAt - t.serverNow), Math.round(c.endsAt - t.serverNow), (c.zones || []).map(z => (z.shape || 'circle') + ':' + Math.round(z.inner || 0) + '-' + Math.round(z.radius)).join(',')]);
      if (D.log.length > 300) D.log.shift();
    }
  };
  const inZone = (p, z, m) => { const d = Math.hypot(p.x - z.x, p.y - z.y); return z.shape === 'ring' ? d <= z.radius + m && d >= (z.inner || 0) - m : d <= z.radius + m; };
  D.me = () => { const m = (document.getElementById('coords')?.textContent || '').match(/X:\s*(\d+)\D+(\d+)/); return m ? { x: +m[1], y: +m[2] + D.FEET } : null; };
  const bar = id => { const m = (document.getElementById(id)?.textContent || '').split('/').map(x => +x.replace(/\D/g, '')); return m.length === 2 && m[1] ? m : null; };
  // วงของมอนธรรมดาปล่อยโดนได้ถ้าเลือดยังเยอะ เพราะเวลา 5 นาทีสำคัญกว่า
  const threats = () => { const h = bar('hp-text'), weak = h && h[0] < h[1] * D.mobPct; return (D.T.casts || []).filter(c => weak || D.T.enemies.find(e => e.lane === c.caster)?.role !== 'mob'); };
  D.risk = (a, b, now, list) => {
    const dist = Math.hypot(b.x - a.x, b.y - a.y); let bad = 0;
    const at = ms => { const k = dist ? Math.min(1, D.spd * ms / 1000 / dist) : 1; return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k }; };
    for (const c of list) { const left = c.endsAt - now; if (left < -150 || left > 3200) continue;
      if ([-60, 120].some(dt => (c.zones || []).some(z => inZone(at(Math.max(0, left + dt)), z, 18)))) bad++; }
    return bad;
  };
  const code = { w: 87, a: 65, s: 83, d: 68, e: 69 };
  const fire = (k, dn) => window.dispatchEvent(new KeyboardEvent(dn ? 'keydown' : 'keyup', { key: k, code: 'Key' + k.toUpperCase(), keyCode: code[k], which: code[k], bubbles: true }));
  const key = (k, dn) => { if (!!D.keys[k] === dn) return; D.keys[k] = dn; fire(k, dn); };
  D.free = () => { for (const k of 'wasd') key(k, false); };
  D.steer = (a, b) => { const dx = b.x - a.x, dy = b.y - a.y; key('d', dx > 9); key('a', dx < -9); key('s', dy > 7); key('w', dy < -7); return Math.abs(dx) <= 9 && Math.abs(dy) <= 7; };
  const fresh = () => D.T && Date.now() - D.got < 2500, me = () => D.T.players?.[sessionStorage.getItem('eo_active_user')] || Object.values(D.T.players || {})[0];
  let goal = null, last = null, pressed = 0;
  D.tick = () => {
    const a = D.me();
    if (!D.on || !fresh() || !a || document.body.classList.contains('game-modal-open')) { D.free(); goal = null; return; }
    const T = D.T;
    if (T.done && T.chest && !T.chest.opened) {           // ชนะแล้ว: เดินไปหีบแล้วกด E
      const c = T.chest; if (Math.hypot(a.x - c.x, a.y - c.y) > 150) { const p = D.step(a, c); p ? D.steer(a, p) : D.free(); return; }
      D.free(); if (Date.now() - pressed > 1200) { pressed = Date.now(); fire('e', true); setTimeout(() => fire('e', false), 60); } return;
    }
    if (T.done || T.lost || !['maze', 'boss'].includes(T.phase) || (me()?.hp ?? 1) <= 0) { D.free(); goal = null; return; }
    const now = Date.now() + D.off, list = threats();
    if (last && goal && Date.now() - last.t > 350) { const v = Math.hypot(a.x - last.x, a.y - last.y) / (Date.now() - last.t) * 1000; if (v > 120 && v < 700) D.spd = D.spd * .8 + v * .2; last = null; }
    if (!last || !goal) last = { ...a, t: Date.now() };
    const stay = D.risk(a, a, now, list);
    if (!stay) { goal = null; D.free(); return; }
    if (goal) { if (D.risk(a, goal, now, list) <= goal.r && !D.steer(a, goal)) return; goal = null; }
    const foe = T.enemies.filter(e => e.hp > 0).sort((p, q) => Math.hypot(p.x - a.x, p.y - a.y) - Math.hypot(q.x - a.x, q.y - a.y))[0];
    let best = null;
    for (let r = 40; r <= 600; r += 40) for (let i = 0; i < 20; i++) {
      const s = { x: a.x + Math.cos(i * Math.PI / 10) * r, y: a.y + Math.sin(i * Math.PI / 10) * r };
      if (!okSpot(s) || !clear(a, s)) continue;
      const k = D.risk(a, s, now, list), sc = k * 1000 + r + (foe ? .35 * Math.hypot(s.x - foe.x, s.y - foe.y) : 0);
      if (!best || sc < best.sc) best = { ...s, r: k, sc };
    }
    if (best && best.r < stay) { goal = best; D.moves++; D.steer(a, goal); } else D.free();
  };
  D.flow = () => {
    if (!D.on || !fresh() || D.T.done || D.T.lost || !['wait', 'maze', 'boss'].includes(D.T.phase)) return;
    const b = document.getElementById('auto-battle'); if (b && b.className !== 'active') b.click();
  };
  D.drink = () => {
    if (!D.on || !fresh() || D.T.done || D.T.lost || !['maze', 'boss'].includes(D.T.phase)) return;
    const hp = bar('hp-text'), mp = bar('mp-text'); if (!hp || hp[0] <= 0) return;
    if (hp[0] < hp[1] * D.hpPct) document.querySelector('[data-action="skill-4"]')?.click();
    if (mp && mp[0] < mp[1] * D.mpPct) document.querySelector('[data-action="skill-5"]')?.click();
  };
  // บอทส่งสัญญาณมาเรื่อยๆ ถ้าเงียบเกิน 3 วินาที (โปรแกรมปิดหรือเจ้าของใช้จอ) ให้ปล่อยปุ่มทันที
  const safe = f => () => { try { if (D.on && D.beat && Date.now() - D.beat > 3000) maze.stop(); f(); } catch (e) { D.err = String(e); D.free(); } };
  for (const i of window.__mzgT || []) clearInterval(i);
  window.__mzgT = [setInterval(safe(D.tick), 40), setInterval(safe(D.flow), 500), setInterval(safe(D.drink), 200)];
  window.maze = {
    start: () => { D.on = true; return 'เปิดแล้ว'; },
    stop: () => { D.on = false; D.free(); return 'หยุดแล้ว'; },
    beat: () => { D.beat = Date.now(); const T = Date.now() - D.got < 5000 ? D.T : null; return { phase: T ? T.lost ? 'lost' : T.done ? 'done' : T.phase : null, by: T?.lostBy, left: T?.left, total: T?.total, opened: !!T?.chest?.opened, rank: T?.chest?.rank, end: document.querySelector('.lab-summary')?.innerText || '' }; },
    status: () => { const T = D.T; return { on: D.on, phase: T?.phase, left: T?.left, total: T?.total, sec: T ? Math.round(((T.phase === 'boss' ? T.bossEndsAt : T.mazeEndsAt) - Date.now() - D.off) / 1000) : null, boss: T?.enemies.filter(e => e.role === 'boss').map(e => `${e.name} ${Math.ceil(e.hp / e.max * 100)}%`)[0], moves: D.moves, marks: D.marks, warnings: D.log.slice(-5), err: D.err }; },
  };
  return 'โหลดแล้ว v' + D.v + ' · พิมพ์ maze.start() เพื่อเริ่ม';
})();
"""
