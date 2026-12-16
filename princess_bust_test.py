"""👑 디즈니 공주 — 도감은 얼굴·상반신(bust_*.png), 빌리지는 전신(cinderella.png) 검증
   · 로컬 서버 + 로컬 더미 데이터만 씁니다(실제 가족 방·라이브 URL 접근 없음)

① 하윤 Lv.16 도감: 공주 6명 카드가 상반신 크롭 PNG 를 쓰고, 그림칸이 1:1 이라
   옆 포켓몬·산리오 카드와 세로 높이가 똑같은지 (예전 4:5 예외가 사라졌는지)
② 잠금(Lv.12) 상태의 공주 카드도 같은 상반신 크롭을 쓰는지
③ 빌리지에서는 여전히 전신 PNG 로 걷는지 (bust_ 가 섞이지 않았는지)
④ JS 오류 0

실행: LD_LIBRARY_PATH=/workspace/_libs/root/usr/lib/x86_64-linux-gnu python3 princess_bust_test.py
"""
import functools
import http.server
import json
import socketserver
import threading

from playwright.sync_api import sync_playwright

PORT = 8797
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
  const grid = document.querySelector('#dexGrid');
  const items = [...grid.querySelectorAll('.dex-item')].map(el => {
    const card = el.getBoundingClientRect();
    const art = el.querySelector('.dex-art');
    const ar = art.getBoundingClientRect();
    const img = art.querySelector('img.art-img');
    const ir = img ? img.getBoundingClientRect() : null;
    return {
      key: el.dataset.key,
      cls: el.className,
      princess: %s.includes(el.dataset.key),
      locked: el.classList.contains('locked'),
      src: img ? img.getAttribute('src') : null,
      ok: img ? (img.complete && img.naturalWidth > 0) : null,
      nat: img ? [img.naturalWidth, img.naturalHeight] : null,
      artW: +ar.width.toFixed(2), artH: +ar.height.toFixed(2),
      imgW: ir ? +ir.width.toFixed(2) : null, imgH: ir ? +ir.height.toFixed(2) : null,
      cardW: +card.width.toFixed(2), cardH: +card.height.toFixed(2),
      objectFit: img ? getComputedStyle(img).objectFit : null
    };
  });
  return {
    open: document.querySelector('#dexModal').classList.contains('open'),
    count: items.length,
    items,
    gridOverflow: grid.scrollWidth - grid.clientWidth
  };
}
""" % json.dumps(PRINCESSES)

VIL = r"""
() => {
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const pets = [...document.querySelectorAll('.vil-pet')].map(el => {
    const img = el.querySelector('img.art-img');
    const r = el.getBoundingClientRect();
    const ir = img ? img.getBoundingClientRect() : null;
    return {
      key: el.dataset.key,
      src: img ? img.getAttribute('src') : null,
      ok: img ? (img.complete && img.naturalWidth > 0) : null,
      hasSvg: !!el.querySelector('.art-svg svg'),
      box: { l: +(r.left - sr.left).toFixed(1), r: +(r.right - sr.left).toFixed(1),
             t: +(r.top - sr.top).toFixed(1), b: +(r.bottom - sr.top).toFixed(1),
             w: +r.width.toFixed(1), h: +r.height.toFixed(1) },
      img: ir ? { t: +(ir.top - sr.top).toFixed(1), b: +(ir.bottom - sr.top).toFixed(1),
                  w: +ir.width.toFixed(1), h: +ir.height.toFixed(1) } : null
    };
  });
  return {
    open: document.querySelector('#villageModal').classList.contains('open'),
    stage: [Math.round(sr.width), Math.round(sr.height)],
    count: pets.length, pets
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


class Quiet(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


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


def main():
    handler = functools.partial(Quiet)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{PORT}/index.html"

    with sync_playwright() as p:
        b = p.chromium.launch()

        # ── 1. 하윤 Lv.16 도감 (공주 전원 해금) ─────────────────────
        ctx = b.new_context(viewport={"width": 1440, "height": 1600}, device_scale_factor=2)
        pg, errs = boot(ctx, [10, 16], url)
        print("\n[1] 하윤 Lv.16 도감 — 공주 상반신 + 높이 통일")
        pg.click(".kid-card[data-kid=hayun] .dex-btn")
        pg.wait_for_timeout(1000)
        d = pg.evaluate(DEX)
        pr = [x for x in d["items"] if x["princess"]]
        others = [x for x in d["items"] if not x["princess"]]
        print("    카드", d["count"], "· 공주", len(pr), "· 잠김", sum(1 for x in pr if x["locked"]))
        chk("도감 열림", d["open"] is True)
        chk("공주 6명 모두 도감에", len(pr) == 6, str([x["key"] for x in d["items"]]))
        chk("Lv.16 이면 공주 전원 해금", all(not x["locked"] for x in pr),
            str([x["key"] for x in pr if x["locked"]]))

        for x in pr:
            chk(f'{x["key"]} — 상반신 크롭(bust_) 사용', bool(x["src"]) and "assets/disney/bust_" in x["src"], str(x["src"]))
            chk(f'{x["key"]} — 그림 로딩됨', x["ok"] is True, str(x["nat"]))
            chk(f'{x["key"]} — 1:1 정사각 그림', x["nat"] == [320, 320], str(x["nat"]))
            chk(f'{x["key"]} — 그림칸 1:1(세로 예외 없음)', abs(x["artW"] - x["artH"]) <= 0.6,
                f'{x["artW"]}x{x["artH"]}')
            chk(f'{x["key"]} — 카드에 is-princess 예외 클래스 없음', "is-princess" not in x["cls"], x["cls"])
            chk(f'{x["key"]} — 그림이 칸을 꽉 채움(찌그러짐 없음)',
                x["imgW"] is not None and abs(x["imgW"] - x["artW"]) <= 0.6 and abs(x["imgH"] - x["artH"]) <= 0.6,
                f'img {x["imgW"]}x{x["imgH"]} / art {x["artW"]}x{x["artH"]}')

        pr_h = [x["cardH"] for x in pr]
        other_h = [x["cardH"] for x in others]
        print(f'    카드 높이 — 공주 {min(pr_h):.1f}~{max(pr_h):.1f} / 다른 친구 {min(other_h):.1f}~{max(other_h):.1f}')
        chk("공주 카드 높이가 서로 같음", max(pr_h) - min(pr_h) <= 0.6, f"{min(pr_h)}~{max(pr_h)}")
        chk("포켓몬·산리오 카드와 세로 높이 일치",
            abs(sum(pr_h) / len(pr_h) - sum(other_h) / len(other_h)) <= 0.6,
            f'공주 {sum(pr_h)/len(pr_h):.2f} vs 다른 친구 {sum(other_h)/len(other_h):.2f}')
        chk("가로 넘침 없음", d["gridOverflow"] <= 0, str(d["gridOverflow"]))
        chk("도감 JS 오류 없음", len(errs) == 0, str(errs[:3]))

        sheet = pg.locator("#dexModal .sheet")
        sheet.screenshot(path=f"{OUT}/하윤_도감_공주_상반신.png")
        # 공주 줄 + 이웃 카드만 확대해서 한 장 더 (눈으로 높이 비교하기 쉽게)
        grid_box = pg.locator("#dexGrid").bounding_box()
        box = pg.locator('#dexGrid .dex-item[data-key="cinderella"]').bounding_box()
        clip = {"x": grid_box["x"] - 4, "y": box["y"] - 6,
                "width": grid_box["width"] + 8, "height": box["height"] * 2 + 18}
        pg.screenshot(path=f"{OUT}/하윤_도감_공주_상반신_확대.png", clip=clip)
        ctx.close()

        # ── 2. 잠금 상태(Lv.12)에서도 같은 상반신 크롭 ──────────────
        ctx = b.new_context(viewport={"width": 1440, "height": 1600}, device_scale_factor=2)
        pg, errs = boot(ctx, [10, 12], url)
        print("\n[2] 하윤 Lv.12 — 잠긴 공주 카드도 상반신")
        pg.click(".kid-card[data-kid=hayun] .dex-btn")
        pg.wait_for_timeout(900)
        d = pg.evaluate(DEX)
        pr = [x for x in d["items"] if x["princess"]]
        locked = [x for x in pr if x["locked"]]
        print("    잠긴 공주:", [x["key"] for x in locked])
        chk("Lv.12 에서 잠긴 공주가 있음", len(locked) >= 2, str([x["key"] for x in pr]))
        for x in locked:
            chk(f'{x["key"]} — 잠금 카드도 상반신 크롭', bool(x["src"]) and "assets/disney/bust_" in x["src"], str(x["src"]))
            chk(f'{x["key"]} — 잠금 카드도 1:1 칸', abs(x["artW"] - x["artH"]) <= 0.6, f'{x["artW"]}x{x["artH"]}')
        pr_h = [x["cardH"] for x in pr]
        other_h = [x["cardH"] for x in d["items"] if not x["princess"]]
        chk("잠금 상태에서도 카드 높이 일치",
            abs(sum(pr_h) / len(pr_h) - sum(other_h) / len(other_h)) <= 0.6,
            f'{sum(pr_h)/len(pr_h):.2f} vs {sum(other_h)/len(other_h):.2f}')
        chk("잠금 화면 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        pg.locator("#dexModal .sheet").screenshot(path=f"{OUT}/하윤_도감_공주_잠금_상반신.png")
        ctx.close()

        # ── 3. 빌리지 — 전신 그대로 ────────────────────────────
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        pg, errs = boot(ctx, [10, 16], url)
        print("\n[3] 하윤 빌리지 — 공주는 전신으로 걷기")
        pg.click(".kid-card[data-kid=hayun] .dex-btn")   # 빌리지 버튼은 도감 창 안에 있어요
        pg.wait_for_timeout(600)
        pg.click("#villageBtn")
        pg.wait_for_timeout(1500)
        v = pg.evaluate(VIL)
        vp = [x for x in v["pets"] if x["key"] in PRINCESSES]
        print("    친구", v["count"], "· 공주", len(vp), "· 무대", v["stage"])
        chk("빌리지 열림", v["open"] is True)
        chk("빌리지에 공주 6명", len(vp) == 6, str([x["key"] for x in v["pets"]]))
        for x in vp:
            fill = (x["img"]["h"] / x["box"]["h"]) if x["img"] else 0
            foot = (x["box"]["b"] - x["img"]["b"]) if x["img"] else None
            print(f'    {x["key"]:11s} {x["src"]}  fill={fill:.2f} foot={foot:.1f}')
            chk(f'{x["key"]} — 빌리지는 전신 PNG(bust_ 아님)',
                bool(x["src"]) and x["src"].endswith(f'/disney/{x["key"]}.png'), str(x["src"]))
            chk(f'{x["key"]} — 전신 그림이 세로로 꽉 참(≥90%)', fill >= 0.9, f"{fill:.2f}")
            chk(f'{x["key"]} — 발끝이 길에 닿음', foot is not None and -1.5 <= foot <= 4, str(foot))
            chk(f'{x["key"]} — 마을 밖으로 안 나감',
                x["box"]["l"] >= -14 and x["box"]["r"] <= v["stage"][0] + 14, str(x["box"]))
        chk("빌리지 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        pg.locator("#vilStage").screenshot(path=f"{OUT}/하윤_빌리지_공주_전신확인.png")
        ctx.close()
        b.close()
    srv.shutdown()

    print("\n실패:", FAIL if FAIL else "없음")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
