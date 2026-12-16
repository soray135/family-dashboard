"""빌리지 친구 간격 관찰 — 로컬 더미 데이터만 (실제 방·라이브 URL 없음)"""
import functools
import http.server
import socketserver
import threading

from playwright.sync_api import sync_playwright

PORT = 8799
ROOT = "/workspace/work-famdash"

SEED = r"""
(levels) => {
  const st = JSON.parse(localStorage.getItem('sora-home-dashboard-v1'));
  st.kids.haseong.level = levels[0]; st.kids.haseong.xp = 30;
  st.kids.hayun.level = levels[1]; st.kids.hayun.xp = 30;
  st.chat.msgs = [];
  localStorage.setItem('sora-home-dashboard-v1', JSON.stringify(st));
  localStorage.setItem('sora-home-dashboard-sync-v2', JSON.stringify({ off: true }));
  return 'ok';
}
"""

GAPS = r"""
() => {
  const sr = document.querySelector('#vilStage').getBoundingClientRect();
  const ps = [...document.querySelectorAll('.vil-pet')].map(el => {
    const r = el.getBoundingClientRect();
    return { k: el.dataset.key, row: el.style.top, l: r.left, r: r.right, t: r.top, b: r.bottom, cx: (r.left + r.right) / 2, cy: (r.top + r.bottom) / 2 };
  });
  let worst = 1e9, pair = null;
  for (let i = 0; i < ps.length; i++) for (let j = i + 1; j < ps.length; j++) {
    const a = ps[i], b = ps[j];
    const dx = Math.max(a.l, b.l) - Math.min(a.r, b.r);
    const dy = Math.max(a.t, b.t) - Math.min(a.b, b.b);
    const d = Math.max(dx, dy);          /* 음수면 몸이 겹침 */
    if (d < worst) { worst = d; pair = [a.k, b.k]; }
  }
  return { worst: +worst.toFixed(1), pair, n: ps.length };
}
"""


def run(b, vp, mob, level, secs=16):
    ctx = b.new_context(viewport=vp, is_mobile=mob, has_touch=mob)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("https://api.open-meteo.com/**", lambda r: r.fulfill(
        status=200, content_type="application/json",
        body='{"current":{"temperature_2m":7,"weather_code":1},'
             '"daily":{"temperature_2m_max":[9],"temperature_2m_min":[2],"precipitation_probability_max":[10]}}'))
    pg.goto(f"http://127.0.0.1:{PORT}/index.html")
    pg.wait_for_timeout(400)
    pg.evaluate(SEED, [level, level])
    pg.reload()
    pg.wait_for_timeout(1300)
    pg.click(".kid-card[data-kid=haseong] .dex-btn")
    pg.wait_for_timeout(400)
    pg.click("#villageBtn")
    pg.wait_for_timeout(1200)
    worst = 1e9
    wpair = None
    neg = 0
    samples = 0
    for _ in range(int(secs * 5)):
        g = pg.evaluate(GAPS)
        samples += 1
        if g["worst"] < worst:
            worst, wpair = g["worst"], g["pair"]
        if g["worst"] < 0:
            neg += 1
        pg.wait_for_timeout(200)
    print(f"  {vp['width']}x{vp['height']} Lv.{level} · {g['n']}명 · 최소 간격 {worst}px {wpair} · "
          f"겹친 순간 {neg}/{samples} · 오류 {len(errs)}")
    ctx.close()


socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", PORT),
                             functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()

with sync_playwright() as p:
    b = p.chromium.launch()
    for vp, mob, lv in [({"width": 390, "height": 844}, True, 10),
                        ({"width": 390, "height": 844}, True, 24),
                        ({"width": 1600, "height": 1000}, False, 10),
                        ({"width": 1600, "height": 1000}, False, 24)]:
        run(b, vp, mob, lv)
    b.close()
srv.shutdown()
