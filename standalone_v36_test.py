"""단독 실행 파일(file://)에서 빌리지 말풍선·킥보드가 그대로 동작하는지 확인"""
import json

from playwright.sync_api import sync_playwright

STANDALONE = "file:///workspace/downloads/우리집_가족_대시보드.html"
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
      st.kids.haseong.level = 10; st.kids.haseong.xp = 30;
      st.kids.hayun.level = 10; st.kids.hayun.xp = 30;
      st.chat.msgs = [];
      localStorage.setItem('sora-home-dashboard-v1', JSON.stringify(st));
      localStorage.setItem('sora-home-dashboard-sync-v2', JSON.stringify({ off: true }));
    }""")
    pg.reload()
    pg.wait_for_timeout(1600)
    pg.click(".kid-card[data-kid=haseong] .dex-btn")
    pg.wait_for_timeout(500)
    pg.click("#villageBtn")
    pg.wait_for_timeout(1000)
    chk("단독 — 빌리지 열림", pg.evaluate("() => document.querySelector('#villageModal').classList.contains('open')"))
    chk("단독 — 친구 13명", pg.evaluate("() => document.querySelectorAll('.vil-pet').length") == 13,
        str(pg.evaluate("() => document.querySelectorAll('.vil-pet').length")))
    chk("단독 — 말풍선 레이어 있음", pg.evaluate("() => !!document.querySelector('#vilBubbles')"))
    idx = 3
    for n in range(4):
        box = pg.evaluate("(i)=>{const el=[...document.querySelectorAll('.vil-pet')][i];const r=el.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height*.55};}", idx)
        pg.mouse.click(box["x"], box["y"])
        pg.wait_for_timeout(500 if n == 3 else 300)
    got = pg.evaluate("""(i) => { const el = [...document.querySelectorAll('.vil-pet')][i];
        return { scoot: !!el.querySelector('.vil-scoot'),
                 bubble: (document.querySelector('#vilBubbles .vil-bubble') || {}).textContent || null }; }""", idx)
    print("   ", got)
    chk("단독 — 4번째 콕에 킥보드", got["scoot"] is True, str(got))
    chk("단독 — 말풍선도 함께", got["bubble"] is not None, str(got))
    pg.screenshot(path="/workspace/downloads/빌리지_단독_킥보드.png")
    pg.wait_for_timeout(2600)
    chk("단독 — 끝나면 킥보드 사라짐",
        pg.evaluate("(i) => ![...document.querySelectorAll('.vil-pet')][i].querySelector('.vil-scoot')", idx) is True)
    chk("단독 — JS 오류 0", len(errs) == 0, str(errs[:3]))
    b.close()

print("\n" + ("모두 통과 ✨" if not FAIL else f"실패: {FAIL}"))
raise SystemExit(0 if not FAIL else 1)
