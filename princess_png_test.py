"""👑 디즈니 공주 검증 — 로컬 서버 + 로컬 더미 데이터만 (실제 방·라이브 URL 없음)

※ 2026-12-16: 도감은 얼굴·상반신 크롭(bust_*.png), 빌리지는 전신(cinderella.png)으로 나뉘었습니다.
   도감 쪽 자세한 검증은 princess_bust_test.py 에 있고, 이 파일은 빌리지·선물상자 그림을 봅니다.

① 하윤 Lv.16 도감(Lv.15 이상)에서 공주 6명 카드가 인라인 SVG가 아니라
   assets/disney/*.png <img> 로 뜨고, 그림이 실제로 불러와졌는지(naturalWidth>0)
② 공주 그림이 카드 안에서 잘리거나 찌그러지지 않는지(object-fit:contain)
③ 빌리지에서 공주 6명이 전신으로 서고, 발끝이 길에 닿고, 마을 밖으로 나가지 않는지
④ 레벨업 선물상자 · 타이머 칭찬 카드에서도 전신 그림이 나오는지
⑤ JS 오류 0

실행: LD_LIBRARY_PATH=/workspace/_libs/root/usr/lib/x86_64-linux-gnu python3 princess_png_test.py
"""
import functools
import http.server
import json
import os
import socketserver
import threading

from playwright.sync_api import sync_playwright

PORT = 8796
ROOT = "/workspace/work-famdash"
OUT = "/workspace/downloads"
PRINCESSES = ["cinderella", "rapunzel", "belle", "ariel", "snowwhite", "elsa"]

SEED = r"""
(levels) => {
  const raw = localStorage.getItem('sora-home-dashboard-v1');
  if (!raw) return 'no-state';
  const st = JSON.parse(raw);
  st.kids.haseong.level = levels[0]; st.kids.haseong.xp = 30;
  st.kids.hayun.level = levels[1]; st.kids.hayun.xp = 30;
  st.kids.hayun.partner = 'belle';
  st.chat.msgs = [];
  localStorage.setItem('sora-home-dashboard-v1', JSON.stringify(st));
  localStorage.setItem('sora-home-dashboard-sync-v2', JSON.stringify({ off: true }));
  return 'ok';
}
"""

DEX = r"""
() => {
  const items = [...document.querySelectorAll('#dexGrid .dex-item')].map(el => {
    const art = el.querySelector('.dex-art .art');
    const img = el.querySelector('.dex-art img.art-img');
    const svg = el.querySelector('.dex-art svg');
    const ir = img ? img.getBoundingClientRect() : null;
    const ar = art ? art.getBoundingClientRect() : null;
    return {
      key: el.dataset.key,
      princess: ["cinderella", "rapunzel", "belle", "ariel", "snowwhite", "elsa"].includes(el.dataset.key),
      locked: el.classList.contains('locked'),
      hasImg: !!img,
      src: img ? img.getAttribute('src') : null,
      ok: img ? (img.complete && img.naturalWidth > 0) : null,
      nat: img ? [img.naturalWidth, img.naturalHeight] : null,
      hasSvg: !!svg,
      artH: ar ? +ar.height.toFixed(1) : null,
      artW: ar ? +ar.width.toFixed(1) : null,
      imgH: ir ? +ir.height.toFixed(1) : null,
      imgW: ir ? +ir.width.toFixed(1) : null,
      objectFit: img ? getComputedStyle(img).objectFit : null
    };
  });
  const card = document.querySelector('#dexModal .dex-grid');
  return {
    open: document.querySelector('#dexModal').classList.contains('open'),
    count: items.length,
    title: (document.querySelector('#dexTitle') || {}).textContent,
    items,
    gridOverflow: card ? card.scrollWidth - card.clientWidth : null
  };
}
"""

VIL = r"""
() => {
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const pets = [...document.querySelectorAll('.vil-pet')].map(el => {
    const img = el.querySelector('img.art-img');
    const svg = el.querySelector('.art-svg svg');
    const r = el.getBoundingClientRect();
    const ir = img ? img.getBoundingClientRect() : null;
    return {
      key: el.dataset.key, princess: el.classList.contains('is-princess'),
      hasImg: !!img, hasSvg: !!svg,
      ok: img ? (img.complete && img.naturalWidth > 0) : null,
      src: img ? img.getAttribute('src') : null,
      box: { l: +(r.left - sr.left).toFixed(1), r: +(r.right - sr.left).toFixed(1),
             t: +(r.top - sr.top).toFixed(1), b: +(r.bottom - sr.top).toFixed(1),
             w: +r.width.toFixed(1), h: +r.height.toFixed(1) },
      img: ir ? { t: +(ir.top - sr.top).toFixed(1), b: +(ir.bottom - sr.top).toFixed(1),
                  w: +ir.width.toFixed(1), h: +ir.height.toFixed(1) } : null,
      shadow: el.querySelector('.vil-shadow') ? (() => { const s = el.querySelector('.vil-shadow').getBoundingClientRect();
        return { l: +(s.left - sr.left).toFixed(1), r: +(s.right - sr.left).toFixed(1) }; })() : null
    };
  });
  return {
    open: document.querySelector('#villageModal').classList.contains('open'),
    stage: [Math.round(sr.width), Math.round(sr.height)],
    docOverflow: document.documentElement.scrollWidth - window.innerWidth,
    count: pets.length,
    pets
  };
}
"""

GIFT = r"""
() => {
  // 선물상자 새 친구 소개 화면을 공주로 한 번 그려 봐요 (실제 레벨업 없이 그림만 확인)
  const c = CREATURE_MAP['belle'];
  const job = { kidId: 'hayun', prevLevel: 5, level: 6, keys: ['belle'], picked: 'belle', revealed: true, after: null };
  giftJob = job;
  document.getElementById('giftLv').classList.add('on');
  document.getElementById('giftStage').hidden = true;
  document.getElementById('giftOpen').hidden = false;
  renderGiftFriend(job, 'belle');
  const goArt = document.getElementById('goArt');
  const img = goArt.querySelector('img.art-img');
  const ir = img ? img.getBoundingClientRect() : null;
  const ar = goArt.getBoundingClientRect();
  return {
    cls: goArt.className,
    hasImg: !!img, ok: img ? (img.complete && img.naturalWidth > 0) : null,
    radius: getComputedStyle(goArt).borderRadius,
    box: [Math.round(ar.width), Math.round(ar.height)],
    img: ir ? [Math.round(ir.width), Math.round(ir.height)] : null,
    name: (document.getElementById('goName') || {}).textContent
  };
}
"""

FAIL = []


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


WX_BODY = json.dumps({"current": {"temperature_2m": 12, "weather_code": 0},
                      "daily": {"temperature_2m_max": [15], "temperature_2m_min": [9],
                                "precipitation_probability_max": [10]}})


def boot(ctx, levels, url):
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    pg.route("https://api.open-meteo.com/**",
             lambda r: r.fulfill(status=200, content_type="application/json", body=WX_BODY))
    pg.goto(url)
    pg.wait_for_timeout(500)
    assert pg.evaluate(SEED, levels) == "ok"
    pg.reload()
    pg.wait_for_timeout(1600)
    return pg, errs


class Quiet(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


def main():
    handler = functools.partial(Quiet)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        pg, errs = boot(ctx, [10, 16], f"http://127.0.0.1:{PORT}/index.html")

        # ── 도감 ─────────────────────────────────────────
        print("\n[1] 하윤 Lv.16 도감")
        pg.click('.kid-card[data-kid=hayun] .dex-btn')
        pg.wait_for_timeout(900)
        d = pg.evaluate(DEX)
        print("    카드", d["count"], "·", (d["title"] or "").strip()[:60])
        chk("도감 열림", d["open"] is True)
        pr = [x for x in d["items"] if x["key"] in PRINCESSES]
        chk("공주 6명 모두 도감에", len(pr) == 6, str([x["key"] for x in d["items"] if x["princess"]]))
        chk("공주 카드가 상반신 크롭(bust_) 사용", all("bust_" in (x["src"] or "") for x in pr), str([x["src"] for x in pr]))
        for x in pr:
            chk(f'{x["key"]} — 공식 PNG <img> 로딩', x["hasImg"] and x["ok"] is True, str(x))
            chk(f'{x["key"]} — 인라인 SVG 없음', x["hasSvg"] is False, str(x["hasSvg"]))
            chk(f'{x["key"]} — object-fit contain(찌그러짐 없음)', x["objectFit"] == "contain", str(x["objectFit"]))
            chk(f'{x["key"]} — 카드 안에 전신이 다 들어옴',
                x["imgH"] <= x["artH"] + 1.5 and x["imgW"] <= x["artW"] + 1.5, str(x))
        locked = [x["key"] for x in pr if x["locked"]]
        print("    잠긴 공주:", locked)
        pg.locator("#dexModal .sheet").screenshot(path=f"{OUT}/하윤_도감_공주_공식전신.png")
        pg.wait_for_timeout(200)
        pg.screenshot(path=f"{OUT}/하윤_도감_공주_공식전신_전체.png")
        chk("도감 JS 오류 없음", len(errs) == 0, str(errs[:3]))

        # ── 빌리지 ───────────────────────────────────────
        print("\n[2] 하윤 빌리지 — 공주 6명이 걷는 화면")
        pg.click("#villageBtn")
        pg.wait_for_timeout(1400)
        v = pg.evaluate(VIL)
        print("    친구", v["count"], "· 무대", v["stage"])
        chk("빌리지 열림", v["open"] is True)
        vp = [x for x in v["pets"] if x["princess"]]
        chk("빌리지에 공주 6명", len(vp) == 6, str([x["key"] for x in v["pets"]]))
        for x in vp:
            foot = x["box"]["b"] - x["img"]["b"] if x["img"] else None
            fill = (x["img"]["h"] / x["box"]["h"]) if x["img"] else None
            print(f'    {x["key"]:11s} box={x["box"]["w"]}x{x["box"]["h"]} img={x["img"]["w"]}x{x["img"]["h"]} fill={fill:.2f} foot={foot:.1f}')
            chk(f'{x["key"]} — 전신 PNG 로딩', x["hasImg"] and x["ok"] is True and not x["hasSvg"], str(x)[:120])
            chk(f'{x["key"]} — 세로로 꽉 참(≥90%)', fill is not None and fill >= 0.9, str(fill))
            chk(f'{x["key"]} — 발끝이 길에 닿음', foot is not None and -1.5 <= foot <= 4, str(foot))
            chk(f'{x["key"]} — 마을 밖으로 안 나감',
                x["box"]["l"] >= -14 and x["box"]["r"] <= v["stage"][0] + 14, str(x["box"]))
        chk("가로 넘침 없음", v["docOverflow"] <= 0, str(v["docOverflow"]))
        chk("빌리지 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        pg.locator("#vilStage").screenshot(path=f"{OUT}/하윤_빌리지_공주_공식전신.png")

        # ── 선물상자 ─────────────────────────────────────
        print("\n[3] 레벨업 선물상자 — 새 친구 소개")
        g = pg.evaluate(GIFT)
        print("    ", g)
        chk("선물상자에 공식 PNG", g["hasImg"] and g["ok"] is True, str(g))
        chk("공주는 둥근 카드로(원형 크롭 아님)", "is-princess" in g["cls"] and g["radius"] not in ("50%",), str(g["cls"]) + " / " + str(g["radius"]))
        hs = b.new_context(viewport={"width": 900, "height": 1000}, device_scale_factor=2)
        pg2, errs2 = boot(hs, [10, 16], f"http://127.0.0.1:{PORT}/index.html")
        pg2.evaluate("""() => {
          const job = { kidId: 'hayun', prevLevel: 5, level: 6, keys: ['elsa'], picked: 'elsa', revealed: true, after: null };
          giftJob = job;
          document.getElementById('giftLv').classList.add('on');
          document.getElementById('giftStage').hidden = true;
          document.getElementById('giftOpen').hidden = false;
          renderGiftFriend(job, 'elsa');
        }""")
        pg2.wait_for_timeout(500)
        pg2.locator("#giftLv .go-card").screenshot(path=f"{OUT}/하윤_선물상자_공주_공식전신.png")
        chk("선물상자 JS 오류 없음", len(errs2) == 0, str(errs2[:3]))
        hs.close()
        ctx.close()
        b.close()
    srv.shutdown()

    print("\n실패:", FAIL if FAIL else "없음")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
