"""단독 실행 파일(file://)에서 신문 퀴즈가 동작하는지 확인 (라이브 사이트는 열지 않음)"""
import json
from playwright.sync_api import sync_playwright

FILE = "file:///workspace/downloads/우리집_가족_대시보드.html"
STATE = r"""
() => {
  const root = document.getElementById('qz');
  const fb = document.getElementById('qzFb');
  return {
    open: root.classList.contains('on'),
    step: document.getElementById('qzStep').textContent.trim(),
    opts: [...document.querySelectorAll('#qzOpts .qz-opt')].map(b => b.innerText.replace(/\s+/g,' ').trim()),
    fbCls: fb.className, fbText: fb.innerText.replace(/\s+/g,' ').trim(),
    next: !document.getElementById('qzNext').hidden,
    done: !document.getElementById('qzDone').hidden,
    score: document.getElementById('qzScore').textContent.trim(),
    btn: document.getElementById('readBtn').innerText.replace(/\s+/g,' ').trim(),
    pressed: document.getElementById('readBtn').getAttribute('aria-pressed'),
    note: document.getElementById('readNote').innerText.trim(),
    stored: (() => { try { return localStorage.getItem('kidsNewsRead'); } catch (e) { return 'ERR:' + e.name; } })()
  };
}
"""
errs, out = [], {}
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errs.append("dash pageerror: " + str(e)))
    pg.goto(FILE, wait_until="load")
    pg.wait_for_timeout(1800)
    with ctx.expect_page() as pop:
        pg.evaluate("() => document.getElementById('newsBtn').click()")
    news = pop.value
    news.on("pageerror", lambda e: errs.append("news pageerror: " + str(e)))
    news.on("console", lambda m: errs.append("news console: " + m.text) if m.type == "error" else None)
    news.wait_for_selector(".art", timeout=20000)
    news.wait_for_function("() => !!window.__fit")
    news.wait_for_timeout(900)
    news.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
    news.wait_for_timeout(400)
    out["initial"] = news.evaluate(STATE)
    news.click("#readBtn")
    news.wait_for_timeout(400)
    out["open"] = news.evaluate(STATE)
    news.screenshot(path="/workspace/downloads/어린이신문_퀴즈_단독파일.png")
    qs = news.evaluate("() => (window.__ed && window.__ed.quiz) || []")
    out["quiz_count"] = len(qs)
    for i, q in enumerate(qs):
        if i == 0:
            wrong = [k for k in range(len(q["options"])) if k != q["answer"]][0]
            news.locator("#qzOpts .qz-opt").nth(wrong).click()
            news.wait_for_timeout(200)
            out["hint"] = news.evaluate(STATE)
        news.locator("#qzOpts .qz-opt").nth(q["answer"]).click()
        news.wait_for_timeout(160)
        news.click("#qzNext")
        news.wait_for_timeout(220)
    news.wait_for_timeout(900)
    out["result"] = news.evaluate(STATE)
    out["stars"] = news.evaluate("() => [...document.querySelectorAll('#qzStars span')].map(s => s.textContent).join('')")
    b.close()
print(json.dumps({"results": out, "errors": errs}, ensure_ascii=False, indent=1))
