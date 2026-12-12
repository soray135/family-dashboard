"""어린이 일간신문 '다 읽었어요' 버튼 검증 (로컬 서버만 · 라이브 사이트는 열지 않음)

  · 데스크톱 1440 / 모바일 390 에서 버튼 모양·클릭·새로고침 유지·호 이동 상태
  · 인쇄(print) 에서는 버튼이 안 보이고 PDF 가 A4 1장인지
  실행: LD_LIBRARY_PATH=/workspace/_libs/root/usr/lib/x86_64-linux-gnu python3 news_read_test.py
"""
import http.server
import json
import os
import socketserver
import threading

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

ROOT = "/workspace/work-famdash"
PORT = int(os.environ.get("NEWS_PORT", "8834"))
OUT = "/workspace/downloads"
SHOT_DIR = os.path.join(ROOT, "_news_shots")
PDF_TPL = os.path.join(OUT, "하성이_어린이_일간신문_2026-12-12.pdf")
PDF_TEST = os.path.join(SHOT_DIR, "read_btn.pdf")

ED = json.load(open(os.path.join(ROOT, "news-data/2026-12-12.json"), encoding="utf-8"))
ED2 = json.loads(json.dumps(ED))
ED2["date"] = "2026-12-11"
ED2["weekday"] = "금요일"
ED2["issue"] = 0
ED2["headline"] = "(검증용) 어제 호"

INDEX2 = {"updated": "2026-12-12", "editions": [
    {"date": "2026-12-11", "weekday": "금요일", "issue": 0, "kid": "하성", "title": ED2["headline"],
     "sections": ["시사"]},
    {"date": "2026-12-12", "weekday": "토요일", "issue": 1, "kid": "하성", "title": ED["headline"],
     "sections": ["시사"]},
]}


def finish_quiz(pg):
    """'다 읽었어요!' 는 이제 퀴즈를 열고, 퀴즈를 다 풀면 읽음으로 남습니다 (v28~)."""
    qs = pg.evaluate("() => (window.__ed && window.__ed.quiz) || []")
    for q in qs:
        pg.locator("#qzOpts .qz-opt").nth(q["answer"]).click()
        pg.wait_for_timeout(150)
        pg.click("#qzNext")
        pg.wait_for_timeout(190)
    pg.wait_for_timeout(600)
    try:
        pg.click("#qzOut")
    except Exception:
        pass
    pg.wait_for_timeout(250)


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


BTN_JS = r"""
() => {
  const btn = document.getElementById('readBtn');
  const foot = document.getElementById('foot');
  const note = document.getElementById('readNote');
  const br = btn.getBoundingClientRect(), fr = foot.getBoundingClientRect();
  const paper = document.getElementById('paper').getBoundingClientRect();
  const cs = getComputedStyle(btn);
  return {
    text: btn.innerText.trim().replace(/\s+/g, ' '),
    pressed: btn.getAttribute('aria-pressed'),
    note: note.innerText.trim(),
    btn: {w: +br.width.toFixed(1), h: +br.height.toFixed(1), top: +br.top.toFixed(1), bottom: +br.bottom.toFixed(1)},
    foot: {w: +fr.width.toFixed(1), h: +fr.height.toFixed(1), top: +fr.top.toFixed(1)},
    paperBottom: +paper.bottom.toFixed(1),
    footLeft: +fr.left.toFixed(1), paperLeft: +paper.left.toFixed(1),
    font: cs.fontSize, weight: cs.fontWeight, bg: cs.backgroundImage.slice(0, 60), color: cs.color,
    sparkles: document.querySelectorAll('#spark .st').length,
    inViewportAfterScroll: br.bottom <= innerHeight + 1 && br.top >= -1,
    scrollY: +scrollY.toFixed(0),
    docH: document.documentElement.scrollHeight
  };
}
"""


def main():
    os.makedirs(SHOT_DIR, exist_ok=True)
    httpd = serve()
    errors, results = [], {}
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ── 데스크톱 1440 ──
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
        page.on("console", lambda m: errors.append("console:" + m.type + ": " + m.text)
                if m.type == "error" else None)
        page.goto(f"http://127.0.0.1:{PORT}/news.html?date=2026-12-12", wait_until="load")
        page.wait_for_selector(".art", timeout=15000)
        page.wait_for_function("() => !!window.__fit && document.images.length >= 3")
        page.wait_for_timeout(600)
        results["desktop_initial"] = page.evaluate(BTN_JS)

        # 버튼이 보이도록 맨 아래로
        page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        page.wait_for_timeout(400)
        results["desktop_bottom"] = page.evaluate(BTN_JS)
        page.screenshot(path=os.path.join(OUT, "어린이신문_다읽었어요_버튼.png"))

        # 클릭 → 퀴즈 → 다 풀면 완료
        page.click("#readBtn")
        page.wait_for_timeout(300)
        finish_quiz(page)
        results["desktop_clicked"] = page.evaluate(BTN_JS)
        page.screenshot(path=os.path.join(OUT, "어린이신문_다읽었어요_완료.png"))
        results["desktop_stored"] = page.evaluate("() => localStorage.getItem('kidsNewsRead')")

        # 새로고침 후 유지
        page.reload(wait_until="load")
        page.wait_for_selector(".art", timeout=15000)
        page.wait_for_timeout(600)
        results["desktop_after_reload"] = page.evaluate(BTN_JS)

        # 다른 호로 이동하면 그 호는 아직 안 읽음
        page.route("**/news-data/index.json", lambda r: r.fulfill(
            status=200, content_type="application/json", body=json.dumps(INDEX2, ensure_ascii=False)))
        page.route("**/news-data/2026-12-11.json", lambda r: r.fulfill(
            status=200, content_type="application/json", body=json.dumps(ED2, ensure_ascii=False)))
        page.goto(f"http://127.0.0.1:{PORT}/news.html?date=2026-12-11", wait_until="load")
        page.wait_for_selector(".art", timeout=15000)
        page.wait_for_timeout(500)
        results["other_day_unread"] = page.evaluate(BTN_JS)
        page.select_option("#issueSel", "2026-12-12")
        page.wait_for_timeout(400)
        results["back_to_read_day"] = page.evaluate(BTN_JS)

        # '읽음 표시 풀기' 로 취소
        page.click("#readUndo")
        page.wait_for_timeout(220)
        results["desktop_untoggled"] = page.evaluate(BTN_JS)
        page.click("#readBtn")          # 원상 복구(퀴즈 다시 풀어 읽음)
        page.wait_for_timeout(300)
        finish_quiz(page)
        results["desktop_retoggled"] = page.evaluate(BTN_JS)

        # ── 인쇄: 버튼 숨김 + PDF A4 1장 ──
        page.emulate_media(media="print")
        page.wait_for_timeout(400)
        results["print"] = page.evaluate("""() => {
            const foot = document.getElementById('foot');
            const cs = getComputedStyle(foot);
            const paper = document.getElementById('paper').getBoundingClientRect();
            const pad = document.getElementById('pad');
            return {footDisplay: cs.display, footVisible: foot.getBoundingClientRect().height > 0,
                    paper: {w: +paper.width.toFixed(1), h: +paper.height.toFixed(1)},
                    fit: window.__fit, padOverflow: pad.scrollHeight - pad.clientHeight};
        }""")
        page.pdf(path=PDF_TEST, format="A4", print_background=True,
                 margin={"top": "0", "right": "0", "bottom": "0", "left": "0"}, prefer_css_page_size=True)
        rd = PdfReader(PDF_TEST)
        n = len(rd.pages)
        box = rd.pages[0].mediabox
        results["pdf"] = {"pages": n, "w_pt": round(float(box.width), 1), "h_pt": round(float(box.height), 1)}
        page.emulate_media(media="screen")
        ctx.close()

        # ── 모바일 390 ──
        m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3,
                                is_mobile=True, has_touch=True)
        mp = m.new_page()
        mp.on("pageerror", lambda e: errors.append("mobile pageerror: " + str(e)))
        mp.on("console", lambda x: errors.append("mobile console:" + x.type + ": " + x.text)
              if x.type == "error" else None)
        mp.goto(f"http://127.0.0.1:{PORT}/news.html?date=2026-12-12", wait_until="load")
        mp.wait_for_selector(".art", timeout=15000)
        mp.wait_for_function("() => !!window.__fit")
        mp.wait_for_timeout(600)
        mp.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        mp.wait_for_timeout(400)
        results["mobile"] = mp.evaluate(BTN_JS)
        mp.screenshot(path=os.path.join(OUT, "어린이신문_다읽었어요_모바일.png"))
        mp.tap("#readBtn")
        mp.wait_for_timeout(300)
        finish_quiz(mp)
        results["mobile_clicked"] = mp.evaluate(BTN_JS)
        mp.screenshot(path=os.path.join(OUT, "어린이신문_다읽었어요_모바일_완료.png"))
        m.close()
        browser.close()
    httpd.shutdown()

    print(json.dumps({"results": results, "errors": errors}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
