"""🔧 조사(하성이랑) 수정 + 킥보드 2배 감속 검증
   — 로컬 서버(127.0.0.1:8783) + 로컬 더미 상태만 사용 (실제 방 7788·라이브 URL 접근 없음)

① 빌리지 대사에서 이름 뒤 조사: '하성이랑'·'하윤이랑'이 나오고 '하성랑'·'하윤랑'은 0건
   (VIL_LINES 를 실제 함수 그대로 돌려 확인 + 말풍선으로 화면에 띄워 DOM 텍스트까지 확인)
② 실제로 콕 눌러 나오는 말풍선에도 '하성랑' 0건
③ 킥보드: 재생되는 이동 시간이 예전 공식의 정확히 2배인지(왕복 두 구간 모두),
   실제로 도착까지 걸리는 시간도 두 구간 합과 같은지(느려진 시간이 정말 재생되는지)
④ 예전 버전(git HEAD)과 같은 자리에서 잰 왕복 시간을 비교해 약 2배인지
⑤ 모바일 390 폭에서도 같게 동작하고 JS 오류 0

실행: LD_LIBRARY_PATH=/workspace/.chromedeps/root/usr/lib/x86_64-linux-gnu python3 josa_scooter_speed_test.py
"""
import functools
import http.server
import json
import os
import re
import shutil
import socketserver
import threading
import time

from playwright.sync_api import sync_playwright

NEW_PORT = 8783
OLD_PORT = 8784
ROOT = "/workspace/work-famdash"
OLD_ROOT = "/workspace/tmp_old_dash"          # 킥보드 감속 전(v36) 복사본
OLD_REF = "2f54f83"                            # v36 커밋 (v37 부터 2배 감속)
OUT = "/workspace/downloads"

SEED = r"""
(levels) => {
  const raw = localStorage.getItem('sora-home-dashboard-v1');
  if (!raw) return 'no-state';
  const st = JSON.parse(raw);
  st.kids.haseong.level = levels[0]; st.kids.haseong.xp = 30;
  st.kids.hayun.level = levels[1]; st.kids.hayun.xp = 30;
  st.chat.msgs = [];
  localStorage.setItem('sora-home-dashboard-v1', JSON.stringify(st));
  localStorage.setItem('sora-home-dashboard-sync-v2', JSON.stringify({ off: true }));
  return 'ok';
}
"""

WX = json.dumps({"current": {"temperature_2m": 12, "weather_code": 0},
                 "daily": {"temperature_2m_max": [15], "temperature_2m_min": [9],
                           "precipitation_probability_max": [10]}})

# ── 조사: VIL_LINES 를 실제 함수 그대로 돌린다 ──────────────────────
JOSA_LINES = r"""
() => {
  const out = {};
  ['하성', '하윤'].forEach(kid => {
    out[kid] = VIL_LINES.map(f => f('파이리', kid));
  });
  return out;
}
"""

# ── 조사: 말풍선으로 띄워 화면 글자까지 확인 ────────────────────────
JOSA_BUBBLES = r"""
() => {
  const el = document.querySelector('.vil-pet');
  const pet = vilAnim.pets.find(p => p.el === el) || vilAnim.pets[0];
  const seen = { '하성': [], '하윤': [] };
  ['하성', '하윤'].forEach(kid => {
    VIL_LINES.forEach((f, i) => {
      const line = f('파이리', kid);
      vilSay(pet.el, pet.c, kid, null, { line, dur: 2600, quiet: true });
      const b = document.querySelector('#vilBubbles .vil-bubble');
      seen[kid].push({ i, line, shown: b ? b.textContent : null });
    });
  });
  return seen;
}
"""

# ── 킥보드 한 번 타고 도착할 때까지: 재생된 이동 시간 + 실제 걸린 시간 ──
#    Element.prototype.animate 를 잠깐 감싸서 ride() 가 만든 이동 애니메이션만 정확히 집어냅니다
SCOOT_HOOK = r"""
() => {
  window.__legs = [];
  if (!window.__animHooked) {
    window.__animHooked = true;
    const orig = Element.prototype.animate;
    Element.prototype.animate = function (kf, opts) {
      const a = orig.call(this, kf, opts);
      try {
        const isPet = this.classList && this.classList.contains('vil-pet');
        const hasTx = Array.isArray(kf) && kf.some(k => k && typeof k.transform === 'string' && k.transform.indexOf('translateX') >= 0);
        if (isPet && hasTx && opts && opts.duration > 100) {
          const tx = kf.map(k => {
            const m = /translateX\((-?[\d.]+)px\)/.exec(k.transform || '');
            return m ? parseFloat(m[1]) : null;
          }).filter(v => v !== null);
          window.__legs.push({ dur: Math.round(opts.duration), dist: Math.round(Math.abs(tx[tx.length - 1] - tx[0])) });
        }
      } catch (e) {}
      return a;
    };
  }
  return true;
}
"""

SCOOT_TIME = r"""
() => new Promise(resolve => {
  const el = document.querySelector('.vil-pet.vil-measure');
  const t0 = performance.now();
  const tick = () => {
    if (!el || !el.isConnected || !el.classList.contains('scooting')) {
      return resolve(Math.round(performance.now() - t0));
    }
    setTimeout(tick, 30);
  };
  tick();
  setTimeout(() => resolve(Math.round(performance.now() - t0)), 15000);
})
"""

FAIL = []


VOICE_INFO = r"""
() => {
  const keys = CREATURES.map(c => c.key);
  const miss = keys.filter(k => !(CHAR_VOICE[k] && CHAR_VOICE[k].hi && CHAR_VOICE[k].hi.length && CHAR_VOICE[k].win && CHAR_VOICE[k].win.length));
  const hi = {}, win = {};
  const dupHi = [], dupWin = [];
  keys.forEach(k => {
    (CHAR_VOICE[k].hi || []).forEach(t => { if (hi[t]) dupHi.push([k, t]); hi[t] = k; });
    (CHAR_VOICE[k].win || []).forEach(t => { if (win[t]) dupWin.push([k, t]); win[t] = k; });
  });
  const short = [];
  keys.forEach(k => {
    [].concat(CHAR_VOICE[k].hi || [], CHAR_VOICE[k].win || []).forEach(t => { if (String(t).length < 8) short.push([k, t]); });
  });
  return { total: keys.length, miss, dupHi, dupWin, short,
           hiCount: keys.reduce((n, k) => n + CHAR_VOICE[k].hi.length, 0),
           winCount: keys.reduce((n, k) => n + CHAR_VOICE[k].win.length, 0) };
}
"""

# 타이머 완료 · 하이파이브 · 레벨업 선물 화면을 실제 함수로 띄워 글자를 읽습니다
PRAISE_UI = r"""
() => {
  const out = {};
  /* ① 타이머 완료 */
  showTimerDone();
  out.tmTitle = ($('#tmTitle') || {}).textContent || null;
  out.tmSay = [...document.querySelectorAll('[data-tmsay]')].map(e => e.textContent);
  out.tmPartner = ['haseong', 'hayun'].map(id => {
    const k = state.kids[id];
    return CHAR_VOICE[k.partner] ? CHAR_VOICE[k.partner].win : null;
  });
  out.tmSub = ($('#tmSub') || {}).textContent || null;
  hideTimerDone();
  /* ② 퀘스트 100% 하이파이브 */
  showHiFive(state.kids.haseong);
  out.hfTitle = ($('#hfTitle') || {}).textContent || null;
  out.hfSub = ($('#hfSub') || {}).textContent || null;
  out.hfPartner = CHAR_VOICE[state.kids.haseong.partner].win;
  hideHiFive();
  return out;
}
"""

GIFT_UI = r"""
(newKeys) => new Promise(resolve => {
  const before = state.kids.haseong.level;
  const job = { kidId: 'haseong', prevLevel: before, level: before + 1, keys: newKeys, picked: null, revealed: false, after: null };
  runGift(job);
  revealGift();
  setTimeout(() => {
    const say = $('#goSay');
    resolve({
      open: !$('#giftOpen').hidden,
      name: ($('#goName') || {}).textContent || null,
      say: say ? say.textContent : null,
      sayHidden: say ? say.hidden : null,
      desc: ($('#goDesc') || {}).textContent || null,
      badge: ($('#giftBadge') || {}).textContent || null,
      voices: newKeys.map(k => CHAR_VOICE[k] ? CHAR_VOICE[k].win : null)
    });
  }, 700);
})
"""


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


def old_legs(dur):
    """예전(v36) 공식 — 이 값의 2배가 지금 재생돼야 해요"""
    return round(dur)


def boot(ctx, levels):
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    pg.route("https://api.open-meteo.com/**",
             lambda r: r.fulfill(status=200, content_type="application/json", body=WX))
    pg.goto(f"http://127.0.0.1:{NEW_PORT}/index.html")
    pg.wait_for_timeout(400)
    assert pg.evaluate(SEED, levels) == "ok"
    pg.reload()
    pg.wait_for_timeout(1400)
    return pg, errs


def open_vil(pg, kid="haseong"):
    pg.click(f".kid-card[data-kid={kid}] .dex-btn")
    pg.wait_for_timeout(350)
    pg.click("#villageBtn")
    pg.wait_for_timeout(900)


def tap(pg, idx):
    box = pg.evaluate(
        "(i) => { const el = [...document.querySelectorAll('.vil-pet')][i]; const r = el.getBoundingClientRect();"
        " return { x: r.left + r.width / 2, y: r.top + r.height * 0.55 }; }", idx)
    pg.mouse.click(box["x"], box["y"])


PIN_PET = """
(i) => {
  /* 줄 배치가 빌드마다 달라도 같은 자리에서 킥보드를 타게 — 가운데로 옮기고 잠시 멈춤 */
  const els = [...document.querySelectorAll('.vil-pet')];
  const el = els[i];
  const W = document.querySelector('#vilStage').clientWidth;
  const p = vilAnim.pets.find(pp => pp.el === el) || vilAnim.pets[i];
  if (!p) return null;
  const x = W / 2;
  p.x = x; p.target = x; p.homeX = x; p.dir = 1;
  p.state = 'pause'; p.tUntil = performance.now() + 120000;
  if (typeof vilSetFacing === 'function') vilSetFacing(p);
  el.style.left = x.toFixed(1) + 'px';
  return { x, W, w: Math.round(p.w) };
}
"""


def middle_pet(pg):
    """도로를 길게 달릴 수 있는(가운데쯤) 친구 고르기"""
    return pg.evaluate("""() => {
        const stage = document.querySelector('#vilStage').getBoundingClientRect();
        const mid = stage.left + stage.width / 2;
        let best = 0, bestD = 1e9;
        [...document.querySelectorAll('.vil-pet')].forEach((el, i) => {
          const r = el.getBoundingClientRect();
          const d = Math.abs((r.left + r.right) / 2 - mid);
          if (d < bestD) { bestD = d; best = i; }
        });
        return best;
    }""")


def ride_once(pg, idx, waits=(500, 500, 700)):
    """같은 친구를 네 번 콕 — 네 번째가 킥보드"""
    for w in waits:
        tap(pg, idx)
        pg.wait_for_timeout(w)
    pg.evaluate(PIN_PET, idx)          # 빌드끼리 같은 자리에서 출발하게
    pg.evaluate(SCOOT_HOOK)
    pg.evaluate("(i) => { [...document.querySelectorAll('.vil-pet')][i].classList.add('vil-measure'); }", idx)
    tap(pg, idx)
    total = pg.evaluate(SCOOT_TIME)
    res = {"legs": pg.evaluate("() => window.__legs"), "total": total,
           "stage": pg.evaluate("() => document.querySelector('#vilStage').clientWidth")}
    return res


def measure(page_url_dir, port, viewport, label, is_mobile=False):
    """같은 화면 크기에서 왕복 한 번 시간 재기 (빌드별 비교용)"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport=viewport, is_mobile=is_mobile, has_touch=is_mobile)
        pg = ctx.new_page()
        pg.route("https://api.open-meteo.com/**",
                 lambda r: r.fulfill(status=200, content_type="application/json", body=WX))
        pg.goto(f"http://127.0.0.1:{port}/index.html")
        pg.wait_for_timeout(400)
        pg.evaluate(SEED, [10, 10])
        pg.reload()
        pg.wait_for_timeout(1400)
        open_vil(pg)
        idx = middle_pet(pg)
        res = ride_once(pg, idx)
        ctx.close()
        b.close()
        return res, idx


def run(viewport, label, is_mobile=False):
    print(f"\n[{label}] {viewport['width']}×{viewport['height']}")
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport=viewport, is_mobile=is_mobile, has_touch=is_mobile)
        pg, errs = boot(ctx, [10, 10])
        open_vil(pg)

        # ── ① 대사 문장의 조사 ───────────────────────────────
        lines = pg.evaluate(JOSA_LINES)
        for kid in ("하성", "하윤"):
            texts = lines[kid]
            want = f"{kid}이랑 놀면 제일 신나!"
            bad = [t for t in texts if f"{kid}랑" in t]
            print(f"    {kid} 대사:", [t for t in texts if kid in t])
            chk(f"{label} — {kid} 뒤에는 '이랑'이 붙음 ({want})", want in texts, str(texts))
            chk(f"{label} — '{kid}랑' 0건", len(bad) == 0, str(bad))

        # ── ② 말풍선으로 띄워 화면 글자 확인 ─────────────────
        bub = pg.evaluate(JOSA_BUBBLES)
        for kid in ("하성", "하윤"):
            shown = [x["shown"] for x in bub[kid]]
            want = f"{kid}이랑 놀면 제일 신나!"
            print(f"    {kid} 말풍선:", [s for s in shown if s and kid in s])
            chk(f"{label} — 말풍선에 '{want}'가 그대로 보임", want in shown, str(shown))
            chk(f"{label} — 말풍선에도 '{kid}랑' 0건",
                all(not (s and f"{kid}랑" in s) for s in shown), str(shown))
        shot = f"{OUT}/_josa_bubble_{label}.png"
        pg.locator("#vilStage").screenshot(path=shot)
        pg.screenshot(path=f"{OUT}/빌리지_조사_하성이랑.png" if label.startswith("데스크톱")
                      else f"{OUT}/빌리지_조사_하성이랑_모바일.png")

        # ── ③ 실제로 콕 눌러 나오는 말풍선 ────────────────────
        pg.reload()
        pg.wait_for_timeout(1500)
        open_vil(pg)
        seen = set()
        for n in range(18):
            tap(pg, n % 6)
            pg.wait_for_timeout(420)
            t = pg.evaluate("() => { const b = document.querySelector('#vilBubbles .vil-bubble');"
                            " return b ? b.textContent : null; }")
            if t:
                seen.add(t)
        print("    콕 눌러 나온 말풍선들:", sorted(seen))
        chk(f"{label} — 실제 콕 말풍선에 '하성랑' 0건",
            all("하성랑" not in t for t in seen), str([t for t in seen if "하성랑" in t]))

        # ── ③-b 캐릭터마다 다른 전용 대사 ────────────────────
        vinfo = pg.evaluate(VOICE_INFO)
        print(f"    캐릭터 {vinfo['total']}종 · hi {vinfo['hiCount']}줄 · win {vinfo['winCount']}줄")
        chk(f"{label} — 도감 캐릭터 전부 전용 대사 있음", not vinfo["miss"], str(vinfo["miss"]))
        chk(f"{label} — 캐릭터끼리 같은 대사 없음(hi/win)",
            not vinfo["dupHi"] and not vinfo["dupWin"], f'{vinfo["dupHi"]} {vinfo["dupWin"]}')
        chk(f"{label} — 대사가 너무 짧지 않음", not vinfo["short"], str(vinfo["short"]))
        # 실제로 콕 누를 때 그 친구의 전용 대사가 나오는지 (같은 친구만 여러 번)
        pg.reload()
        pg.wait_for_timeout(1500)
        open_vil(pg)
        one = pg.evaluate("() => { const el = document.querySelector('.vil-pet'); return el.dataset.key; }")
        own = pg.evaluate("(k) => CHAR_VOICE[k] ? CHAR_VOICE[k].hi : []", one)
        got = set()
        for i in range(12):
            pg.evaluate("(i) => { const el = [...document.querySelectorAll('.vil-pet')][i];"
                        " el.dispatchEvent(new MouseEvent('click', {bubbles:true})); }", 0)
            pg.wait_for_timeout(260)
            t = pg.evaluate("() => { const b = document.querySelector('#vilBubbles .vil-bubble');"
                            " return b ? b.textContent : null; }")
            if t:
                got.add(t)
        print(f"    '{one}' 말풍선 {len(got)}종:", sorted(got))
        chk(f"{label} — 콕 누르면 그 캐릭터 전용 대사가 나옴({one})",
            any(t in own for t in got), f"{sorted(got)} / {own}")

        # ── ③-c 칭찬 화면(타이머·하이파이브·레벨업 선물) ────
        pr = pg.evaluate(PRAISE_UI)
        print("    타이머:", pr["tmTitle"], "·", pr["tmSay"], "·", pr["tmSub"])
        print("    하이파이브:", pr["hfTitle"], "·", pr["hfSub"])
        chk(f"{label} — 타이머 칭찬이 파트너 캐릭터 말투",
            all(s in (pv or []) for s, pv in zip(pr["tmSay"], pr["tmPartner"])) and all(pr["tmSay"]),
            str(pr["tmSay"]) + str(pr["tmPartner"]))
        chk(f"{label} — 타이머 제목도 성취감 문구", pr["tmTitle"] in [
            '🎉 짝짝짝! 집중 시간 완료!', '👏 오늘도 멋지게 해냈구나!', '🏆 우리가 해냈어! 정말 대단해!', '✨ 끝까지 해낸 네가 자랑스러워!'],
            str(pr["tmTitle"]))
        chk(f"{label} — 하이파이브에 '하성이'와 캐릭터 전용 한마디",
            '하성이' in (pr["hfSub"] or "") and any(v in (pr["hfSub"] or "") for v in (pr["hfPartner"] or [])),
            f'{pr["hfSub"]} / {pr["hfPartner"]}')
        chk(f"{label} — 하이파이브에도 '하성랑' 0건", "하성랑" not in (pr["hfSub"] or ""), str(pr["hfSub"]))

        gf = pg.evaluate(GIFT_UI, ["pikachu"])
        print("    레벨업 선물:", gf["name"], "·", gf["say"])
        chk(f"{label} — 레벨업 선물에 새 친구 전용 한마디",
            gf["sayHidden"] is False and gf["say"] in (gf["voices"][0] or []), f'{gf["say"]} / {gf["voices"]}')
        pg.screenshot(path=f"{OUT}/레벨업_캐릭터대사.png" if label.startswith("데스크톱")
                      else f"{OUT}/레벨업_캐릭터대사_모바일.png")
        pg.evaluate("() => { try { closeGift(); } catch (e) {} }")
        pg.wait_for_timeout(400)

        # ── ④ 킥보드 왕복 시간 ───────────────────────────────
        pg.reload()
        pg.wait_for_timeout(1500)
        open_vil(pg)
        idx = middle_pet(pg)
        res = ride_once(pg, idx)
        legs = res["legs"]
        print("    재생된 이동 구간:", legs, "· 실제 걸린 시간", res["total"], "ms · 스테이지", res["stage"])
        chk(f"{label} — 킥보드 왕복이 두 구간으로 재생됨", len(legs) == 2, str(legs))
        if len(legs) == 2:
            for i, lg in enumerate(legs, 1):
                base = max(420, min(950, lg["dist"] / 1.5)) if i == 1 else max(460, min(1250, lg["dist"] / 1.35))
                print(f"      {i}구간 거리 {lg['dist']}px · 예전 {round(base)}ms → 지금 {lg['dur']}ms")
                chk(f"{label} — {i}구간이 예전의 2배({round(base*2)}ms)", abs(lg["dur"] - base * 2) <= 1.5,
                    f"{lg['dur']} vs {round(base*2)}")
            total_anim = sum(l["dur"] for l in legs) + 80
            chk(f"{label} — 도착까지 실제로 {total_anim}ms 이상 걸림(느려진 시간이 그대로 재생)",
                total_anim - 150 <= res["total"] <= total_anim + 1500, f'{res["total"]} vs {total_anim}')
        shot2 = f"{OUT}/_scoot_slow_{label}.png"
        pg.locator("#vilStage").screenshot(path=shot2)
        pg.screenshot(path=f"{OUT}/빌리지_킥보드_느려짐.png" if label.startswith("데스크톱")
                      else f"{OUT}/빌리지_킥보드_느려짐_모바일.png")
        pg.wait_for_timeout(4200)

        chk(f"{label} — JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()
        b.close()
    return res


def prepare_old():
    """킥보드 2배 감속 전(v36) 빌드 복사본 만들기
       — v37(HEAD)에도 이미 감속이 들어가 있어 HEAD 대신 v36 커밋을 씁니다."""
    if os.path.isdir(OLD_ROOT):
        shutil.rmtree(OLD_ROOT)
    shutil.copytree(ROOT, OLD_ROOT, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "node_modules"))
    old = os.popen(f"cd {ROOT} && git show {OLD_REF}:index.html").read()
    with open(os.path.join(OLD_ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(old)
    return old


def check_progress():
    print("\n[진도표(progress.html) 조사]")
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1200, "height": 900})
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script("""
        try {
          localStorage.setItem('sora-progress-v1', JSON.stringify({ v: 1, activeYear: 2026,
            years: { '2026': { kids: { haseong: { items: [
              { id: 'i1', title: '리딩앤 10분', start: 12, end: 12, sd: 16, ed: 16, status: 'planned' }
            ] } } } },
            meta: { updatedAt: 0, by: '' } }));
        } catch (e) {}
        """)
        pg.goto(f"http://127.0.0.1:{NEW_PORT}/progress.html")
        pg.reload()
        pg.wait_for_timeout(1600)
        chk("진도표 — '을(를)' 같은 어색한 표기 없음", '을(를)' not in open(os.path.join(ROOT, 'progress.html'), encoding='utf-8').read())
        seen = []
        for _ in range(4):
            ok = pg.evaluate("() => { const b = document.querySelector('[data-act=\"cycle\"]'); if (!b) return false; b.click(); return true; }")
            if not ok:
                break
            pg.wait_for_timeout(320)
            txt = pg.evaluate("() => { const t = document.querySelector('#toast');"
                              " return t ? t.textContent : null; }")
            seen.append(txt)
            if txt and '🎉' in txt:
                break
        print("    상태 바꾸기 토스트:", seen)
        chk("진도표 — 완료로 바꾸면 '하성아/하윤아' 뿌듯한 한마디",
            any(t and '🎉' in t and ('하성아' in t or '하윤아' in t) for t in seen), str(seen))
        chk("진도표 — JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()
        b.close()


def main():
    servers = []
    for port, root in ((NEW_PORT, ROOT), (OLD_PORT, OLD_ROOT)):
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=root)
        socketserver.TCPServer.allow_reuse_address = True
        srv = socketserver.TCPServer(("127.0.0.1", port), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)

    # ① 파일 안에 '하성랑'·'하윤랑'이 남아 있지 않은지
    print("[파일 검사]")
    for name in ("index.html", "progress.html", "news.html", "sw.js"):
        txt = open(os.path.join(ROOT, name), encoding="utf-8").read()
        for bad in ("하성랑", "하윤랑"):
            chk(f"{name} — '{bad}' 0건", txt.count(bad) == 0, str(txt.count(bad)))

    res_d = run({"width": 1600, "height": 1000}, "데스크톱")
    run({"width": 390, "height": 844}, "모바일", is_mobile=True)
    check_progress()

    # ② 예전 빌드와 같은 자리에서 잰 시간 비교
    print("\n[예전(v36) 빌드와 비교]")
    old = prepare_old()
    print("    예전 index.html:", "VIL_SCOOT_SLOW" in old, "· 예전 dur1 식:",
          "Math.abs(endX - fromX) / 1.5));" in old)
    old_res, _ = measure(OLD_ROOT, OLD_PORT, {"width": 1600, "height": 1000}, "예전")
    print("    예전 재생 구간:", old_res["legs"], "· 실제", old_res["total"], "ms")
    print("    지금 재생 구간:", res_d["legs"], "· 실제", res_d["total"], "ms")
    if old_res["legs"] and res_d["legs"] and len(old_res["legs"]) == len(res_d["legs"]):
        pair = list(zip(old_res["legs"], res_d["legs"]))
        same = all(abs(a["dist"] - b["dist"]) <= 60 for a, b in pair)
        chk("예전/지금 비슷한 거리에서 쟀음", same, str([(a["dist"], b["dist"]) for a, b in pair]))
        old_sum = sum(l["dur"] for l in old_res["legs"])
        new_sum = sum(l["dur"] for l in res_d["legs"])
        print(f"    재생 시간 합 — 예전 {old_sum}ms → 지금 {new_sum}ms")
        chk("킥보드 이동 시간이 예전의 정확히 2배", abs(new_sum - old_sum * 2) <= 4, f"{new_sum} vs {old_sum*2}")
        ratio = res_d["total"] / max(1, old_res["total"])
        print(f"    왕복 실제 시간 비율 {ratio:.2f}배 (예전 {old_res['total']}ms → 지금 {res_d['total']}ms)")
        chk("실제 도착까지도 느려짐 (화면 그리기 지연 포함 1.4~2.4배)", 1.4 <= ratio <= 2.4, f"{ratio:.2f}")
    else:
        chk("예전/지금 구간 수가 같음", False, f'{old_res["legs"]} / {res_d["legs"]}')

    print("\n" + ("모두 통과 ✨" if not FAIL else f"실패 {len(FAIL)}건: {FAIL}"))
    return 0 if not FAIL else 1


raise SystemExit(main())
