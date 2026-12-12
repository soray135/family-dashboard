"""어린이 일간신문(news.html) 검증 + PDF/PNG 만들기 (로컬 서버만 사용)

  · 라이브 사이트는 열지 않습니다. 로컬 work-famdash 폴더만 봅니다.
  · 실행: LD_LIBRARY_PATH=/workspace/_libs/root/usr/lib/x86_64-linux-gnu python3 news_print.py [--shot]
"""
import http.server
import os
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = "/workspace/work-famdash"
PORT = int(os.environ.get("NEWS_PORT", "8833"))
SHOT_DIR = "/workspace/work-famdash/_news_shots"


def latest_date():
    """news-data/index.json 의 가장 최근 호 날짜(없으면 오늘)."""
    import json
    try:
        idx = json.load(open(os.path.join(ROOT, "news-data", "index.json"), encoding="utf-8"))
        return idx["editions"][-1]["date"]
    except Exception:
        import datetime
        return datetime.date.today().isoformat()


DATE = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--date=")), None) or latest_date()
PDF_OUT = f"/workspace/downloads/하성이_어린이_일간신문_{DATE}.pdf"
PNG_OUT = f"/workspace/downloads/하성이_어린이_일간신문_{DATE}.png"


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


CHECK_JS = r"""
() => {
  const paper = document.getElementById('paper');
  const pad = document.getElementById('pad');
  const pr = paper.getBoundingClientRect();
  const out = {
    fit: window.__fit,
    paper: {w: +pr.width.toFixed(2), h: +pr.height.toFixed(2)},
    padScroll: pad.scrollHeight, padClient: pad.clientHeight,
    fs: getComputedStyle(paper).getPropertyValue('--fs'),
    articles: document.querySelectorAll('.art').length,
    cols: Array.from(document.querySelectorAll('.col')).map(c => +c.getBoundingClientRect().height.toFixed(1)),
    imgs: Array.from(document.images).map(i => ({src: i.getAttribute('src'), ok: i.complete && i.naturalWidth > 0, w: i.naturalWidth})),
    words: document.querySelectorAll('.w[data-n]').length,
    tables: document.querySelectorAll('table.tbl').length,
    charts: document.querySelectorAll('.chart svg').length,
    mascots: document.querySelectorAll('.mascot').length,
    overflow: []
  };
  // 종이 밖으로 삐져나온 요소 찾기
  document.querySelectorAll('#pad *').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.height === 0 && r.width === 0) return;
    if (r.bottom > pr.bottom + 1.5 || r.right > pr.right + 1.5 || r.top < pr.top - 1.5) {
      out.overflow.push({tag: el.tagName, cls: el.className && el.className.baseVal !== undefined ? 'svg' : String(el.className).slice(0,40),
                         text: (el.textContent || '').trim().slice(0, 30), bottom: +r.bottom.toFixed(1), right: +r.right.toFixed(1)});
    }
  });
  out.overflow = out.overflow.slice(0, 12);
  return out;
}
"""


def main():
    only_shot = "--shot" in sys.argv
    httpd = serve()
    os.makedirs(SHOT_DIR, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 1400}, device_scale_factor=3)
        page.goto(f"http://127.0.0.1:{PORT}/news.html?date={DATE}", wait_until="load")
        page.wait_for_selector(".art", timeout=15000)
        page.wait_for_function("() => !!window.__fit && document.images.length >= 3")
        page.wait_for_timeout(800)

        # 화면 모습
        page.screenshot(path=f"{SHOT_DIR}/screen.png", full_page=True)

        page.emulate_media(media="print")
        page.wait_for_timeout(500)
        info = page.evaluate(CHECK_JS)
        import json
        print(json.dumps(info, ensure_ascii=False, indent=1))
        page.screenshot(path=f"{SHOT_DIR}/print.png", full_page=True)

        if not only_shot:
            page.pdf(path=PDF_OUT, format="A4", print_background=True,
                     margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
                     prefer_css_page_size=True)
            # PNG: 종이 한 장만, 고해상도
            page.set_viewport_size({"width": 900, "height": 1300})
            page.wait_for_timeout(200)
            el = page.query_selector("#paper")
            el.screenshot(path=PNG_OUT)
            print("PDF:", PDF_OUT, os.path.getsize(PDF_OUT))
            print("PNG:", PNG_OUT, os.path.getsize(PNG_OUT))
        browser.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
