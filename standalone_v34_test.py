"""단독 파일(downloads/우리집_가족_대시보드.html) 확인 — file:// 만 사용 (라이브 URL 없음)

① 단독 파일에서 공주 6명이 data URI 그림으로 뜨는지(도감 — 상반신 크롭 320×320)
② 📰 어린이 신문 단독 페이지도 화면 폭에 맞춰 크게 열리는지(390 폭)
③ JS 오류 0

실행: LD_LIBRARY_PATH=/workspace/_libs/root/usr/lib/x86_64-linux-gnu python3 standalone_v34_test.py
"""
import json
from playwright.sync_api import sync_playwright

STANDALONE = "file:///workspace/downloads/우리집_가족_대시보드.html"
PRINCESSES = ["cinderella", "rapunzel", "belle", "ariel", "snowwhite", "elsa"]
FAIL = []


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


WX = json.dumps({"current": {"temperature_2m": 12, "weather_code": 0},
                 "daily": {"temperature_2m_max": [15], "temperature_2m_min": [9],
                           "precipitation_probability_max": [10]}})

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 1000})
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    pg.route("https://api.open-meteo.com/**", lambda r: r.fulfill(status=200, content_type="application/json", body=WX))
    pg.goto(STANDALONE)
    pg.wait_for_timeout(1200)
    pg.evaluate("""() => {
      const st = JSON.parse(localStorage.getItem('sora-home-dashboard-v1'));
      st.kids.hayun.level = 16; st.kids.hayun.xp = 30; st.kids.haseong.level = 10;
      localStorage.setItem('sora-home-dashboard-v1', JSON.stringify(st));
      localStorage.setItem('sora-home-dashboard-sync-v2', JSON.stringify({ off: true }));
    }""")
    pg.reload()
    pg.wait_for_timeout(1600)
    pg.click('.kid-card[data-kid=hayun] .dex-btn')
    pg.wait_for_timeout(1000)
    d = pg.evaluate("""() => [...document.querySelectorAll('#dexGrid .dex-item')].map(el => {
        const img = el.querySelector('.dex-art img.art-img');
        return { key: el.dataset.key, princess: el.classList.contains('is-princess'),
                 src: img ? img.getAttribute('src').slice(0, 22) : null,
                 ok: img ? (img.complete && img.naturalWidth > 0) : null,
                 nat: img ? [img.naturalWidth, img.naturalHeight] : null };
      })""")
    pr = [x for x in d if x["key"] in PRINCESSES]
    chk("단독 파일 — 공주 6명", len(pr) == 6, str(len(pr)))
    for x in pr:
        chk(f'단독 {x["key"]} — data URI 그림 로딩', x["ok"] is True and (x["src"] or "").startswith("data:image/png") and not x["src"].startswith("assets/"), str(x))
        chk(f'단독 {x["key"]} — 상반신 크롭(320×320)이 들어감', x["nat"] == [320, 320], str(x["nat"]))
    chk("단독 파일 JS 오류 없음", len(errs) == 0, str(errs[:3]))
    pg.screenshot(path="/workspace/downloads/하윤_도감_공주_단독파일.png")

    # 📰 어린이 신문 단독 페이지
    print("\n[2] 단독 파일의 📰 어린이 신문")
    pg.evaluate("() => closeModals()")
    pg.wait_for_timeout(400)
    with ctx.expect_page() as newp:
        pg.click("#newsBtn")
    news = newp.value
    news.set_viewport_size({"width": 390, "height": 844})
    news.wait_for_timeout(2500)
    m = news.evaluate("""() => ({
      vw: window.innerWidth,
      docScroll: document.documentElement.scrollWidth,
      paperW: +document.getElementById('paper').getBoundingClientRect().width.toFixed(1),
      font: getComputedStyle(document.querySelector('.art p')).fontSize,
      fit: window.__fit,
      meta: document.querySelector('.mast-meta').textContent.trim(),
      art: document.querySelectorAll('.art').length,
      images: [...document.images].filter(i => i.complete && i.naturalWidth > 0).length,
      total: document.images.length
    })""")
    print("    ", m)
    chk("신문 — 가로 스크롤 없음", m["docScroll"] <= m["vw"] + 0.5, f'{m["docScroll"]}/{m["vw"]}')
    chk("신문 — 화면 폭에 맞춤", abs(m["paperW"] - (m["vw"] - 20)) <= 2, str(m["paperW"]))
    chk("신문 — 글씨 크게(≥13.5px)", float(m["font"].replace("px", "")) >= 13.5, m["font"])
    chk("신문 — A4 fit ≥ 7.4", m["fit"] and m["fit"]["fs"] >= 7.4, str(m["fit"]))
    chk("신문 — 그림 다 불러옴", m["images"] == m["total"] and m["total"] >= 8, f'{m["images"]}/{m["total"]}')
    chk("신문 — 날씨는 이모티콘만", "미세먼지" not in m["meta"], m["meta"])
    news.screenshot(path="/workspace/downloads/어린이신문_모바일_단독파일.png")
    b.close()

print("\n실패:", FAIL if FAIL else "없음")
raise SystemExit(1 if FAIL else 0)
