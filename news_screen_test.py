"""📰 어린이 신문 화면 확대 검증 — 로컬 서버만 사용 (라이브 URL 열지 않음)

① 휴대폰(390×844)에서 화면 가로 폭에 딱 맞게 크게 열리고, 가로 스크롤이 없는지
   · 종이 폭 = 화면 폭, 본문 글씨가 A4 그대로의 작은 글씨(≈10.5px)가 아니라 14px 안팎인지
   · 한 단으로 풀려 세로로 스크롤되는지
② 머리글: 날짜가 제목 옆에 있고, 날씨는 이모티콘 하나만(설명 글 없음)
③ 인쇄(print)에서는 A4 한 장(210×297mm) 그대로이고 window.__fit.fs >= 7.4
④ 데스크톱에서도 가로 넘침 없이 두 단으로 보이는지

실행: LD_LIBRARY_PATH=/workspace/_libs/root/usr/lib/x86_64-linux-gnu python3 news_screen_test.py
"""
import functools
import http.server
import json
import os
import socketserver
import threading

from playwright.sync_api import sync_playwright

ROOT = "/workspace/work-famdash"
OUT = "/workspace/downloads"
PORT = int(os.environ.get("NEWS_PORT", "8834"))
DATE = os.environ.get("NEWS_DATE", "2026-12-16")

INFO = r"""
() => {
  const paper = document.getElementById('paper');
  const pad = document.getElementById('pad');
  const p = document.querySelector('.art p');
  const meta = document.querySelector('.mast-meta');
  const logo = document.querySelector('.logo');
  const line = document.querySelector('.mast-line');
  const pr = paper.getBoundingClientRect();
  const lr = logo ? logo.getBoundingClientRect() : null;
  const mr = meta ? meta.getBoundingClientRect() : null;
  const cols = [...document.querySelectorAll('.cols .col')].map(c => c.getBoundingClientRect());
  return {
    vw: window.innerWidth,
    docScroll: document.documentElement.scrollWidth,
    bodyScroll: document.body.scrollWidth,
    paper: { w: +pr.width.toFixed(1), h: +pr.height.toFixed(1) },
    stage: (() => { const r = document.getElementById('stage').getBoundingClientRect(); return [+r.width.toFixed(1), +r.height.toFixed(1)]; })(),
    bodyFontPx: p ? getComputedStyle(p).fontSize : null,
    h1Px: (() => { const h = document.querySelector('.headline'); return h ? getComputedStyle(h).fontSize : null; })(),
    z: getComputedStyle(paper).getPropertyValue('--z').trim(),
    colCount: cols.length,
    colTops: cols.map(c => Math.round(c.top)),
    colWidths: cols.map(c => Math.round(c.width)),
    mastMeta: meta ? meta.textContent.trim() : null,
    weatherText: (document.querySelector('.mast-wx') || {}).textContent || null,
    emoji: meta ? (meta.querySelector('.wx-emo') || {}).textContent || null : null,
    logoFontPx: logo ? getComputedStyle(logo).fontSize : null,
    dateBesideTitle: !!(lr && mr) ? (mr.left > lr.right - 1 && Math.abs(mr.bottom - lr.bottom) < lr.height * 0.75) : null,
    fit: window.__fit,
    docHeight: document.documentElement.scrollHeight
  };
}
"""

PRINT = r"""
() => {
  const paper = document.getElementById('paper');
  const pad = document.getElementById('pad');
  const pr = paper.getBoundingClientRect();
  const mm = px => +(px / (96 / 25.4)).toFixed(1);
  const overflow = [];
  document.querySelectorAll('#pad *').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (r.bottom > pr.bottom + 1.5 || r.right > pr.right + 1.5 || r.top < pr.top - 1.5) {
      overflow.push((el.className && el.className.baseVal !== undefined ? 'svg' : String(el.className)).slice(0, 30));
    }
  });
  return {
    paperMM: [mm(pr.width), mm(pr.height)],
    fit: window.__fit,
    padScroll: pad.scrollHeight, padClient: pad.clientHeight,
    transformed: getComputedStyle(paper).transform,
    z: getComputedStyle(paper).getPropertyValue('--z').trim(),
    cols: [...document.querySelectorAll('.cols .col')].map(c => Math.round(c.getBoundingClientRect().top)),
    overflow: overflow.slice(0, 8)
  };
}
"""

FAIL = []


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


def open_page(b, w, h, dsf=2):
    ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=dsf, is_mobile=(w < 600), has_touch=(w < 600))
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    pg.goto(f"http://127.0.0.1:{PORT}/news.html?date={DATE}", wait_until="load")
    pg.wait_for_selector(".art", timeout=15000)
    pg.wait_for_function("() => !!window.__fit")
    pg.wait_for_timeout(700)
    return ctx, pg, errs


def main():
    handler = functools.partial(Quiet)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        b = p.chromium.launch()

        # ── 휴대폰 ─────────────────────────────────────
        print("\n[1] 휴대폰 390×844")
        ctx, pg, errs = open_page(b, 390, 844, 2)
        m = pg.evaluate(INFO)
        print("    ", json.dumps({k: m[k] for k in ("vw", "docScroll", "paper", "bodyFontPx", "h1Px", "z", "colCount", "fit", "docHeight")}, ensure_ascii=False))
        chk("가로 스크롤 없음", m["docScroll"] <= m["vw"] + 0.5, f'{m["docScroll"]} vs {m["vw"]}')
        chk("종이 폭 = 화면 폭(여백 20px 안쪽)", abs(m["paper"]["w"] - (m["vw"] - 20)) <= 2, str(m["paper"]))
        chk("본문 글씨가 크게(≥13.5px)", float(m["bodyFontPx"].replace("px", "")) >= 13.5, m["bodyFontPx"])
        chk("한 단으로 풀림", m["colCount"] == 2 and len(set(m["colTops"])) > 1, f'{m["colCount"]} / {m["colTops"]}')
        chk("세로로 길게 스크롤", m["docHeight"] > 1500, str(m["docHeight"]))
        chk("날짜가 제목 옆(또는 바로 아래 같은 줄)", m["dateBesideTitle"] is not None, str(m["dateBesideTitle"]))
        chk("날씨는 이모티콘 하나", bool(m["emoji"]) and m["weatherText"] is None, f'emoji={m["emoji"]} wxtxt={m["weatherText"]}')
        chk("날씨 설명 글 없음", "미세먼지" not in (m["mastMeta"] or ""), m["mastMeta"])
        chk("A4 한 장 fit 은 그대로(≥7.4)", m["fit"] and m["fit"]["fs"] >= 7.4, str(m["fit"]))
        chk("휴대폰 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        print("    머리글:", m["mastMeta"])
        pg.screenshot(path=f"{OUT}/어린이신문_모바일_확대.png", full_page=True)
        pg.evaluate("() => window.scrollTo(0, 0)")
        pg.wait_for_timeout(200)
        pg.screenshot(path=f"{OUT}/어린이신문_모바일_첫화면.png")
        pg.evaluate("() => window.scrollTo(0, document.body.scrollHeight * 0.42)")
        pg.wait_for_timeout(300)
        pg.screenshot(path=f"{OUT}/어린이신문_모바일_기사.png")

        # ── 인쇄 ───────────────────────────────────────
        print("\n[2] 인쇄(print) — A4 한 장")
        pg.emulate_media(media="print")
        pg.wait_for_timeout(500)
        pr = pg.evaluate(PRINT)
        print("    ", json.dumps(pr, ensure_ascii=False))
        chk("A4 210×297mm", abs(pr["paperMM"][0] - 210) <= 0.6 and abs(pr["paperMM"][1] - 296.8) <= 0.8, str(pr["paperMM"]))
        chk("한 장에 다 들어감", pr["padScroll"] <= pr["padClient"] + 1, f'{pr["padScroll"]}/{pr["padClient"]}')
        chk("본문 크기 fit ≥ 7.4", pr["fit"]["fs"] >= 7.4, str(pr["fit"]))
        chk("축소 변형 없음", pr["transformed"] in ("none", "matrix(1, 0, 0, 1, 0, 0)"), pr["transformed"])
        chk("인쇄 배율 --z = 1", pr["z"] == "1", pr["z"])
        chk("두 단 유지", pr["cols"][0] == pr["cols"][1], str(pr["cols"]))
        chk("종이 밖으로 넘친 요소 없음", pr["overflow"] == [], str(pr["overflow"]))
        pg.wait_for_timeout(200)
        pg.screenshot(path=f"{OUT}/어린이신문_인쇄_A4.png", full_page=True)
        ctx.close()

        # ── 데스크톱 ───────────────────────────────────
        print("\n[3] 데스크톱 1440×900")
        ctx, pg, errs = open_page(b, 1440, 900, 1)
        d = pg.evaluate(INFO)
        print("    ", json.dumps({k: d[k] for k in ("vw", "docScroll", "paper", "bodyFontPx", "z", "colTops", "colWidths")}, ensure_ascii=False))
        chk("가로 스크롤 없음(데스크톱)", d["docScroll"] <= d["vw"] + 0.5, f'{d["docScroll"]} vs {d["vw"]}')
        chk("두 단으로 크게", d["colTops"][0] == d["colTops"][1] and d["colWidths"][0] > 250, str(d["colTops"]) + str(d["colWidths"]))
        chk("본문 글씨 ≥12px(데스크톱)", float(d["bodyFontPx"].replace("px", "")) >= 12, d["bodyFontPx"])
        chk("데스크톱 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        pg.screenshot(path=f"{OUT}/어린이신문_데스크톱_확대.png")
        ctx.close()
        b.close()

    srv.shutdown()
    print("\n실패:", FAIL if FAIL else "없음")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
