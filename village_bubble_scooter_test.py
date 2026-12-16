"""🏡 빌리지 말풍선 앞쪽 배치 + 네 번째 콕 킥보드 검증
   — 로컬 서버(http://127.0.0.1:8782) + 로컬 더미 상태만 사용 (실제 방 7788·라이브 URL 접근 없음)

① 말풍선이 #vilBubbles(마을 맨 앞 레이어)에 뜨고, 집·나무가 겹치는 자리에서도 가려지지 않는지(픽셀 확인)
② 맨 윗줄 친구의 말풍선이 잘리지 않고 온전히 보이는지
③ 네 번째 콕에서만 킥보드(.vil-scoot)가 붙고 도로를 따라 이동하는지, 끝나면 원래 자리로 돌아오는지
④ 1·2·3·5·6·7번째 콕은 기존처럼 점프·말풍선인지
⑤ 모바일 390 폭에서도 같게 동작하고 JS 오류 0

실행: LD_LIBRARY_PATH=/workspace/.chromedeps/root/usr/lib/x86_64-linux-gnu python3 village_bubble_scooter_test.py
"""
import functools
import http.server
import json
import socketserver
import threading

from PIL import Image
from playwright.sync_api import sync_playwright

PORT = 8782
ROOT = "/workspace/work-famdash"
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

# 말풍선이 겹칠 만한(더 앞쪽에 그려질) 집·소품 후보를 찾아 알려 줍니다
CANDIDATES = r"""
() => {
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const rel = el => { const r = el.getBoundingClientRect();
    return { left: r.left - sr.left, right: r.right - sr.left, top: r.top - sr.top, bottom: r.bottom - sr.top }; };
  const z = el => +getComputedStyle(el).zIndex || 0;
  const boxes = [...document.querySelectorAll('.vil-house, .vil-prop')].map(el => ({ z: z(el), box: rel(el) }));
  const inter = (a, b) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
                          Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  const pets = [...document.querySelectorAll('.vil-pet')].map((el, i) => {
    const b = rel(el);
    /* 머리 위 말풍선 자리(높이 34px 가정) */
    const spot = { left: b.left - 40, right: b.right + 40, top: b.top - 46, bottom: b.top - 10 };
    let cover = 0;
    for (const o of boxes) if (o.z > z(el)) cover += inter(spot, o.box);
    return { i, key: el.dataset.key, box: b, z: z(el), cover: Math.round(cover), cx: (b.left + b.right) / 2, cy: (b.top + b.bottom) / 2 };
  });
  pets.sort((a, b) => b.cover - a.cover);
  const top = [...pets].sort((a, b) => a.box.top - b.box.top)[0];
  return { stage: [Math.round(sr.width), Math.round(sr.height)], count: pets.length,
           covered: pets[0], clean: pets[pets.length - 1], topRow: top };
}
"""

BUBBLE_INFO = r"""
() => {
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const b = document.querySelector('#vilBubbles .vil-bubble');
  if (!b) return { none: true, inPet: document.querySelectorAll('.vil-pet .vil-bubble').length };
  const r = b.getBoundingClientRect();
  const layer = document.querySelector('#vilBubbles');
  /* 마을 바로 아래 단계(레이어)끼리 z-index 비교 — 레이어 안쪽 값은 그 레이어 안에서만 유효해요 */
  const topZ = Math.max(...[...stage.children].filter(el => el !== layer).map(el => +getComputedStyle(el).zIndex || 0));
  /* 맨 앞에 그려지는지 직접 확인: 말풍선만 잠깐 클릭을 받게 두고 그 점의 최상위 요소를 물어 봐요 */
  const pe = b.style.pointerEvents;
  b.style.pointerEvents = 'auto';
  const at = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  b.style.pointerEvents = pe;
  return {
    text: b.textContent,
    rect: { left: r.left - sr.left, top: r.top - sr.top, right: r.right - sr.left, bottom: r.bottom - sr.top, w: r.width, h: r.height },
    inStage: r.left - sr.left >= -0.5 && r.top - sr.top >= -0.5 && r.right - sr.left <= sr.width + 0.5 && r.bottom - sr.top <= sr.height + 0.5,
    inPet: document.querySelectorAll('.vil-pet .vil-bubble').length,
    layerZ: +getComputedStyle(layer).zIndex,
    stageMaxZ: topZ,
    onTop: !!(at && (at === b || b.contains(at) || at.contains(b))),
    atTop: at ? (at.className || at.tagName) : null
  };
}
"""

FAIL = []


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


WX = json.dumps({"current": {"temperature_2m": 12, "weather_code": 0},
                 "daily": {"temperature_2m_max": [15], "temperature_2m_min": [9],
                           "precipitation_probability_max": [10]}})


def boot(ctx, levels):
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    pg.route("https://api.open-meteo.com/**",
             lambda r: r.fulfill(status=200, content_type="application/json", body=WX))
    pg.goto(f"http://127.0.0.1:{PORT}/index.html")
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
    """실제 마우스로 친구를 콕 (hit-test 포함)"""
    box = pg.evaluate(
        "(i) => { const el = [...document.querySelectorAll('.vil-pet')][i]; const r = el.getBoundingClientRect();"
        " return { x: r.left + r.width / 2, y: r.top + r.height * 0.55 }; }", idx)
    pg.mouse.click(box["x"], box["y"])


def pet_x(pg, idx):
    return pg.evaluate("(i) => { const el = [...document.querySelectorAll('.vil-pet')][i];"
                       " const r = el.getBoundingClientRect();"
                       " const b = document.querySelector('#vilBubbles .vil-bubble');"
                       " const br = b ? b.getBoundingClientRect() : null;"
                       " return { cx: (r.left + r.right) / 2, top: r.top, left: r.left, right: r.right,"
                       " bub: br ? (br.left + br.right) / 2 : null }; }", idx)


def bright(shot, rect, stage_rect):
    """말풍선 자리의 픽셀이 흰 말풍선인지(집 색에 덮이지 않았는지) 확인"""
    im = Image.open(shot).convert("RGB")
    sx = im.width / stage_rect[0]
    x0 = int((rect["left"] + 4) * sx); x1 = int((rect["right"] - 4) * sx)
    y0 = int((rect["top"] + 4) * sx); y1 = int((rect["bottom"] - 4) * sx)
    crop = im.crop((max(0, x0), max(0, y0), max(1, x1), max(1, y1)))
    px = list(crop.getdata())
    if not px:
        return 0, 0
    lum = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px) / len(px)
    white = sum(1 for r, g, b in px if r > 230 and g > 228 and b > 228) / len(px)
    return lum, white


def run(viewport, label, is_mobile=False):
    print(f"\n[{label}] {viewport['width']}×{viewport['height']}")
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport=viewport, is_mobile=is_mobile, has_touch=is_mobile)
        pg, errs = boot(ctx, [10, 10])
        open_vil(pg)
        c = pg.evaluate(CANDIDATES)
        print("    스테이지", c["stage"], "· 친구", c["count"])
        print("    (예전엔 가렸을 자리) 가장 많이 겹치는 친구:", c["covered"]["key"], "겹침", c["covered"]["cover"], "px²",
              "· 맨 윗줄:", c["topRow"]["key"], "top", round(c["topRow"]["box"]["top"]))
        chk(f"{label} — 친구 13명", c["count"] == 13, str(c["count"]))

        # ── ① 집·나무가 겹치는 친구의 말풍선 ──────────────────
        idx = c["covered"]["i"]
        tap(pg, idx)
        pg.wait_for_timeout(420)
        info = pg.evaluate(BUBBLE_INFO)
        stage_shot = f"{OUT}/_bubble_stage_{label}.png"
        pg.locator("#vilStage").screenshot(path=stage_shot)
        pg.screenshot(path=f"{OUT}/빌리지_말풍선_앞쪽확인.png" if label.startswith("데스크톱") else f"{OUT}/빌리지_말풍선_앞쪽확인_모바일.png")
        print("    말풍선:", info.get("text"), "· 자리", {k: round(v) for k, v in (info.get("rect") or {}).items() if k != "w" and k != "h"})
        chk(f"{label} — 말풍선이 맨 앞 레이어(#vilBubbles)에 뜸", not info.get("none"), str(info))
        chk(f"{label} — 친구 요소 안에 말풍선이 남아 있지 않음", info.get("inPet") == 0, str(info.get("inPet")))
        chk(f"{label} — 말풍선 레이어가 마을의 다른 레이어보다 앞(z {info.get('layerZ', 0)} > {info.get('stageMaxZ', 0)})",
            info.get("layerZ", 0) > info.get("stageMaxZ", 0), f'{info.get("layerZ")} / {info.get("stageMaxZ")}')
        chk(f"{label} — 그 자리에서 가장 위에 그려지는 것이 말풍선", info.get("onTop") is True, str(info.get("atTop")))
        zinfo = pg.evaluate("""(i) => { const el = [...document.querySelectorAll('.vil-pet')][i];
            const z = e => +getComputedStyle(e).zIndex || 0;
            const others = [...document.querySelectorAll('#vilWorld .vil-house, #vilWorld .vil-prop, #vilWorld .vil-pet')]
              .filter(e => e !== el).map(z);
            return { petZ: +el.style.zIndex || z(el), worldMaxZ: Math.max(0, ...others) }; }""", idx)
        chk(f"{label} — 누른 친구가 마을의 집·나무·다른 친구보다 앞(z {zinfo['petZ']} > {zinfo['worldMaxZ']})",
            zinfo["petZ"] > zinfo["worldMaxZ"], str(zinfo))
        chk(f"{label} — 말풍선이 마을 안에 온전히 들어옴", info.get("inStage") is True, str(info.get("rect")))
        # 말풍선이 친구 머리 위에 있는지
        pb = c["covered"]["box"]
        rr = info["rect"]
        chk(f"{label} — 말풍선이 친구 머리 위(아래끝 {round(rr['bottom'])} ≤ 머리 {round(pb['top'])})",
            rr["bottom"] <= pb["top"] + 2, f'{rr["bottom"]} / {pb["top"]}')
        lum, white = bright(stage_shot, rr, c["stage"])
        print(f"    말풍선 자리 픽셀 — 밝기 {lum:.0f} · 흰색 비율 {white*100:.0f}%")
        chk(f"{label} — 말풍선이 집·나무에 덮이지 않고 하얗게 보임", lum > 215 and white > 0.55, f"{lum:.0f}/{white:.2f}")

        # ── ② 맨 윗줄 친구 ─────────────────────────────────
        pg.wait_for_timeout(2400)
        top_i = c["topRow"]["i"]
        tap(pg, top_i)
        pg.wait_for_timeout(420)
        ti = pg.evaluate(BUBBLE_INFO)
        shot2 = f"{OUT}/_bubble_top_{label}.png"
        pg.locator("#vilStage").screenshot(path=shot2)
        print("    맨 윗줄 말풍선:", ti.get("text"), "· top", round((ti.get("rect") or {}).get("top", -1)))
        chk(f"{label} — 맨 윗줄 말풍선도 잘리지 않음", ti.get("none") is not True and ti.get("inStage") is True, str(ti.get("rect")))
        if ti.get("none") is not True:
            lum2, white2 = bright(shot2, ti["rect"], c["stage"])
            chk(f"{label} — 맨 윗줄 말풍선이 하늘 위에 선명", lum2 > 215 and white2 > 0.5, f"{lum2:.0f}/{white2:.2f}")
        pg.wait_for_timeout(2400)

        # ── ③ 네 번째 콕 = 킥보드 (콕 횟수를 0부터 세도록 마을을 새로 열어요) ──
        pg.reload()
        pg.wait_for_timeout(1500)
        open_vil(pg)
        c = pg.evaluate(CANDIDATES)
        si = c["covered"]["i"] if c["covered"]["cover"] > 0 else 3
        print("    킥보드 시험 친구:", [p["key"] for p in pg.evaluate(
            "() => [...document.querySelectorAll('.vil-pet')].map(e => ({key: e.dataset.key}))")][si])
        states = []
        for n in range(1, 5):
            if n == 4:
                orig = pet_x(pg, si)
                x0 = pet_x(pg, si)["cx"]
            tap(pg, si)
            pg.wait_for_timeout(260)
            if n == 4:
                x1 = pet_x(pg, si)["cx"]
            st = pg.evaluate("""(i) => { const el = [...document.querySelectorAll('.vil-pet')][i];
                const sc = el.querySelector('.vil-scoot');
                return { poke: el.classList.contains('poke'), scoot: !!sc,
                         scooting: el.classList.contains('scooting'),
                         fx: el.style.getPropertyValue('--fx'),
                         dir: vilAnim.pets[i] ? vilAnim.pets[i].dir : 0,
                         sfx: sc ? sc.style.getPropertyValue('--sfx') : null,
                         bubble: (document.querySelector('#vilBubbles .vil-bubble') || {}).textContent || null }; }""", si)
            states.append((n, st))
            print(f"    {n}번째 콕 — 점프 {st['poke']} · 킥보드 {st['scoot']} · 말풍선 {st['bubble']}")
            if n < 4:
                pg.wait_for_timeout(2200)
        for n, st in states[:3]:
            chk(f"{label} — {n}번째 콕은 기존처럼 점프·말풍선", st["poke"] is True and st["scoot"] is False and bool(st["bubble"]), str(st))
        s4 = states[3][1]
        chk(f"{label} — 4번째 콕에서 킥보드 등장", s4["scoot"] is True and s4["scooting"] is True, str(s4))

        a = pet_x(pg, si)
        samples = [a]
        for _ in range(11):
            pg.wait_for_timeout(90)
            samples.append(pet_x(pg, si))
        xs = [s["cx"] for s in samples]
        b2 = samples[-1]
        run_len = max(xs) - min(xs)
        print(f"    킥보드 이동 — 구간 {min(xs):.0f}~{max(xs):.0f} (달린 거리 {run_len:.0f}px / 스테이지 {c['stage'][0]}px)")
        chk(f"{label} — 킥보드가 도로를 따라 길게 달림", run_len > c["stage"][0] * 0.35, f"{run_len:.0f}px")
        chk(f"{label} — 달리는 동안 말풍선이 친구를 따라감",
            sum(1 for s in samples if s["bub"] is not None and abs(s["bub"] - s["cx"]) <= 30) >= 5,
            str([(round(s["cx"]), round(s["bub"] or -1)) for s in samples[:5]]))
        chk(f"{label} — 달리는 동안 말풍선도 함께", s4["bubble"] is not None, str(s4["bubble"]))
        chk(f"{label} — 친구 높이(도로) 그대로 달림", max(abs(s["top"] - a["top"]) for s in samples) < 12,
            str([round(s['top']) for s in samples[:4]]))
        chk(f"{label} — 킥보드·캐릭터가 진행 방향을 봄",
            s4["sfx"] in ("1", "-1") and s4["fx"] in ("1", "-1")
            and (s4["sfx"] == "1") == (s4.get("dir", 0) > 0) and (s4["fx"] == "-1") == (s4.get("dir", 0) > 0),
            f'방향 {s4.get("dir")} · 킥보드 {s4["sfx"]} · 캐릭터 {s4["fx"]}')

        pg.wait_for_timeout(2400)
        end = pg.evaluate("""(i) => { const el = [...document.querySelectorAll('.vil-pet')][i];
            return { scoot: !!el.querySelector('.vil-scoot'), scooting: el.classList.contains('scooting'),
                     poke: el.classList.contains('poke'), anim: el.getAnimations().length,
                     z: el.style.zIndex, state: el.getAttribute('aria-label') }; }""", si)
        print("    도착 뒤:", end)
        chk(f"{label} — 도착하면 킥보드 사라지고 원래대로", end["scoot"] is False and end["scooting"] is False and end["anim"] == 0, str(end))
        back = pet_x(pg, si)
        chk(f"{label} — 원래 자리 근처로 돌아옴", abs(back["cx"] - orig["cx"]) < 160, f'{orig["cx"]:.0f} → {back["cx"]:.0f}')
        pg.wait_for_timeout(1200)
        walk = pg.evaluate("() => document.querySelectorAll('.vil-pet.walking').length")
        chk(f"{label} — 끝난 뒤 마을이 다시 움직임", walk >= 1, str(walk))

        # 5~7번째는 다시 점프, 8번째는 다시 킥보드
        for n in (5, 6, 7):
            tap(pg, si)
            pg.wait_for_timeout(200)
        st7 = pg.evaluate("(i) => { const el = [...document.querySelectorAll('.vil-pet')][i];"
                          " return { poke: el.classList.contains('poke'), scoot: !!el.querySelector('.vil-scoot') }; }", si)
        chk(f"{label} — 5·6·7번째는 다시 점프", st7["poke"] is True and st7["scoot"] is False, str(st7))
        pg.wait_for_timeout(2200)
        tap(pg, si)
        pg.wait_for_timeout(480)
        # 달리는 순간을 그대로 담으려고 애니메이션만 잠깐 멈춥니다(화면 연출은 그대로)
        pg.evaluate("() => document.getAnimations().forEach(a => { try { a.pause(); } catch (e) {} })")
        st8 = pg.evaluate("(i) => { const el = [...document.querySelectorAll('.vil-pet')][i];"
                          " const b = document.querySelector('#vilBubbles .vil-bubble');"
                          " return { scoot: !!el.querySelector('.vil-scoot'), scooting: el.classList.contains('scooting'),"
                          " bubble: b ? b.textContent : null, op: b ? getComputedStyle(b).opacity : null,"
                          " cx: el.getBoundingClientRect().left }; }", si)
        pg.screenshot(path=f"{OUT}/빌리지_킥보드_슝_전체.png" if label.startswith("데스크톱") else f"{OUT}/빌리지_킥보드_슝_모바일_전체.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_킥보드_슝.png" if label.startswith("데스크톱") else f"{OUT}/빌리지_킥보드_슝_모바일.png")
        # 타는 모습을 가까이서 한 장 더
        pr = pg.evaluate("(i) => { const el = [...document.querySelectorAll('.vil-pet')][i]; const r = el.getBoundingClientRect();"
                         " const s = document.querySelector('#vilStage').getBoundingClientRect();"
                         " return { x: Math.max(s.left, r.left - 46), y: Math.max(s.top, r.top - 62),"
                         " w: Math.min(170, s.right - Math.max(s.left, r.left - 46)), h: Math.min(120, s.bottom - Math.max(s.top, r.top - 62)) }; }", si)
        shot = f"{OUT}/_ride_{label}.png"
        pg.screenshot(path=shot, clip={"x": pr["x"], "y": pr["y"], "width": pr["w"], "height": pr["h"]})
        zoom = Image.open(shot)
        zoom.resize((zoom.width * 2, zoom.height * 2), Image.LANCZOS).save(
            f"{OUT}/빌리지_킥보드_슝_확대.png" if label.startswith("데스크톱") else f"{OUT}/빌리지_킥보드_슝_확대_모바일.png")
        pg.evaluate("() => document.getAnimations().forEach(a => { try { a.play(); } catch (e) {} })")
        print("    슝 장면:", st8)
        chk(f"{label} — 8번째 콕에서 또 킥보드", st8["scoot"] is True and st8["bubble"] is not None, str(st8))
        pg.wait_for_timeout(2800)

        chk(f"{label} — JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()
        b.close()


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    run({"width": 1600, "height": 1000}, "데스크톱")
    run({"width": 390, "height": 844}, "모바일", is_mobile=True)

    print("\n" + ("모두 통과 ✨" if not FAIL else f"실패 {len(FAIL)}건: {FAIL}"))
    return 0 if not FAIL else 1


raise SystemExit(main())
