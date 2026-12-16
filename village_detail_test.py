"""🏡 빌리지 디테일·날씨 검증 — 로컬 서버 + 로컬 더미 데이터만 (실제 방·라이브 URL 없음)

① 집이 6가지 이상 서로 다른 건축 스타일로 나오는지 (Lv.10 13채)
② 광장·분수대·가로등·꽃밭·공중전화부스·길·횡단보도가 있는지
③ 친구·집 최소 간격, 마을 밖 이탈·가로 넘침 0, JS 오류 0
④ 오늘 날씨(맑음/비/눈/안개)가 하늘·효과·뱃지에 그대로 반영되는지
⑤ '다른 모습 보기'로 테마가 바뀌고, '오늘 날씨' 버튼으로 돌아오는지
"""
import functools
import http.server
import json
import socketserver
import threading

from playwright.sync_api import sync_playwright

PORT = 8781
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

MEASURE = r"""
() => {
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const box = el => { const r = el.getBoundingClientRect(); return { left: r.left - sr.left, right: r.right - sr.left, top: r.top - sr.top, bottom: r.bottom - sr.top, w: r.width, h: r.height }; };
  const pets = [...document.querySelectorAll('.vil-pet')].map(el => ({ key: el.dataset.key, x: +el.style.left.replace('px',''), top: el.style.top, cls: el.className, box: box(el) }));
  const houses = [...document.querySelectorAll('.vil-house')].map(el => ({ key: el.dataset.key, style: el.dataset.style, box: box(el) }));
  /* 같은 줄에 서 있는 친구끼리의 간격 — 2026-12-16 친구가 2배가 되면서
     앞·뒤 줄 친구끼리는 일부러 겹쳐 보이는(깊이) 것이 정상이라 같은 줄만 재요 */
  let minPet = Infinity, pair = null;
  let minDepth = Infinity, dpair = null;
  const moved = p => p.cls.indexOf('scooting') >= 0 || p.cls.indexOf('crossing') >= 0;   /* 탈것·건너기는 지나가며 스쳐요 */
  for (let i = 0; i < pets.length; i++) for (let j = i + 1; j < pets.length; j++) {
    if (moved(pets[i]) || moved(pets[j])) continue;
    const a = pets[i].box, b = pets[j].box;
    const dx = Math.max(0, Math.max(a.left, b.left) - Math.min(a.right, b.right));
    const dy = Math.max(0, Math.max(a.top, b.top) - Math.min(a.bottom, b.bottom));
    const d = Math.hypot(dx, dy);
    if (pets[i].top === pets[j].top) {
      if (d < minPet) { minPet = d; pair = [pets[i].key, pets[j].key]; }
    } else if (d < minDepth) { minDepth = d; dpair = [pets[i].key, pets[j].key]; }
  }
  let minHouse = Infinity, hpair = null;
  for (let i = 0; i < houses.length; i++) for (let j = i + 1; j < houses.length; j++) {
    const a = houses[i].box, b = houses[j].box;
    const dx = Math.max(0, Math.max(a.left, b.left) - Math.min(a.right, b.right));
    const dy = Math.max(0, Math.max(a.top, b.top) - Math.min(a.bottom, b.bottom));
    const d = Math.hypot(dx, dy);
    if (d < minHouse) { minHouse = d; hpair = [houses[i].key, houses[j].key]; }
  }
  const outside = pets.filter(p => p.box.left < -14 || p.box.right > sr.width + 14 || p.box.top < -2 || p.box.bottom > sr.height + 2).length;
  const outsideH = houses.filter(h => h.box.left < -6 || h.box.right > sr.width + 6 || h.box.top < -2 || h.box.bottom > sr.height + 2).length;
  const cn = sel => document.querySelectorAll(sel).length;
  const kinds = [...new Set(houses.map(h => h.style))];
  return {
    open: document.querySelector('#villageModal').classList.contains('open'),
    count: pets.length, houses: houses.length, kinds,
    styles: houses.reduce((m, h) => (m[h.style] = (m[h.style] || 0) + 1, m), {}),
    note: document.querySelector('#vilNote').textContent,
    title: document.querySelector('#villageTitle').innerText.replace(/\s+/g, ' ').trim(),
    badge: document.querySelector('#vilWx') ? document.querySelector('#vilWx').innerText.replace(/\s+/g, ' ').trim() : null,
    stage: [Math.round(sr.width), Math.round(sr.height)],
    stageOverflow: [stage.scrollWidth - stage.clientWidth, stage.scrollHeight - stage.clientHeight],
    docOverflow: document.documentElement.scrollWidth - window.innerWidth,
    minPet: Math.round(minPet), pair, minDepth: Math.round(minDepth), dpair, minHouse: Math.round(minHouse), hpair,
    outside, outsideH,
    plaza: cn('.vil-plaza'), fountain: cn('.vil-prop[data-kind=fountain]'),
    lamps: cn('.vil-prop[data-kind=lamp]'), beds: cn('.vil-prop[data-kind=flowerbed]'),
    booth: cn('.vil-prop[data-kind=phonebooth]'), board: cn('.vil-prop[data-kind=board]'),
    roads: cn('.vil-road'), walks: cn('.vil-sidewalk'), crosses: cn('.vil-cross'),
    props: cn('.vil-prop'), trees: cn('.vil-prop[data-kind=tree],.vil-prop[data-kind=pine],.vil-prop[data-kind=snowpine],.vil-prop[data-kind=palm]'),
    rain: cn('.fx-rain'), snow: cn('.fx-snow'), puddles: cn('.vil-puddle'), umbs: cn('.vil-umb'),
    sun: cn('.fx-sunglow'), fog: cn('.fx-fogband'), snowmounds: cn('.vil-prop[data-kind=snowmound]'),
    snowmen: cn('.vil-prop[data-kind=snowman]'),
    housesAt: houses.map(h => [h.key, Math.round(h.box.top), Math.round(h.box.bottom)]).slice(0, 4),
    pos: pets.map(p => [p.key, Math.round(p.x)])
  };
}
"""

FAIL = []


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


WX = {
    "clear": (0, 12, 0), "partly": (2, 14, 10), "cloudy": (3, 11, 20),
    "rain": (61, 6, 80), "snow": (71, -3, 70), "fog": (45, 8, 10), "thunder": (95, 9, 90)
}


def mock_wx(page, kind):
    code, temp, pop = WX[kind]
    body = json.dumps({
        "current": {"temperature_2m": temp, "weather_code": code},
        "daily": {"temperature_2m_max": [temp + 3], "temperature_2m_min": [temp - 3],
                  "precipitation_probability_max": [pop]}
    })

    def handler(route):
        route.fulfill(status=200, content_type="application/json", body=body)

    page.route("https://api.open-meteo.com/**", handler)


def boot(ctx, levels, wx="clear"):
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    mock_wx(pg, wx)
    pg.goto(f"http://127.0.0.1:{PORT}/index.html")
    pg.wait_for_timeout(400)
    assert pg.evaluate(SEED, levels) == "ok"
    pg.reload()
    pg.wait_for_timeout(1400)
    return pg, errs


def open_vil(pg, kid="haseong"):
    pg.click(f'.kid-card[data-kid={kid}] .dex-btn')
    pg.wait_for_timeout(350)
    pg.click("#villageBtn")
    pg.wait_for_timeout(800)


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        b = p.chromium.launch()

        # ── 데스크톱 · 맑음 ─────────────────────────────
        print("\n[1] 데스크톱 1600×1000 · Lv.10 · 맑음")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [10, 10], "clear")
        open_vil(pg)
        m = pg.evaluate(MEASURE)
        print("   ", m["title"])
        print("    스테이지", m["stage"], "· 친구", m["count"], "· 집", m["houses"], "· 스타일", m["styles"])
        print("    뱃지:", m["badge"])
        print("    최소 간격 친구(같은 줄)", m["minPet"], m["pair"], "· (앞뒤 줄은 깊이로 겹침",
              m.get("minDepth"), m.get("dpair"), ") · 집", m["minHouse"], m["hpair"])
        chk("빌리지 열림", m["open"] is True)
        chk("친구 13명", m["count"] == 13, str(m["count"]))
        chk("집 13채", m["houses"] == 13, str(m["houses"]))
        chk("집 스타일 6가지 이상", len(m["kinds"]) >= 6, str(m["styles"]))
        chk("광장 있음", m["plaza"] >= 1, str(m["plaza"]))
        chk("분수대 있음", m["fountain"] >= 1, str(m["fountain"]))
        chk("가로등 2개", m["lamps"] >= 2, str(m["lamps"]))
        chk("꽃밭 있음", m["beds"] >= 1, str(m["beds"]))
        chk("공중전화부스·게시판", m["booth"] >= 1 and m["board"] >= 1, f'{m["booth"]}/{m["board"]}')
        chk("길·보도·횡단보도", m["roads"] >= 2 and m["walks"] >= 2 and m["crosses"] >= 2, f'{m["roads"]}/{m["walks"]}/{m["crosses"]}')
        chk("소품 15개 이상", m["props"] >= 15, str(m["props"]))
        chk("나무 있음", m["trees"] >= 2, str(m["trees"]))
        chk("친구끼리 최소 간격 ≥ 16px", m["minPet"] >= 16, f'{m["minPet"]} {m["pair"]}')
        chk("집끼리 최소 간격 ≥ 10px", m["minHouse"] >= 10, f'{m["minHouse"]} {m["hpair"]}')
        chk("친구 마을 밖 이탈 없음", m["outside"] == 0, str(m["outside"]))
        chk("집 마을 밖 이탈 없음", m["outsideH"] == 0, str(m["outsideH"]))
        chk("가로·세로 넘침 없음", m["docOverflow"] <= 0 and m["stageOverflow"][0] <= 0, f'{m["docOverflow"]}/{m["stageOverflow"]}')
        chk("맑음 — 뱃지에 날씨·기온", m["badge"] and "오늘 날씨" in m["badge"] and "맑음" in m["badge"] and "12°" in m["badge"], str(m["badge"]))
        chk("맑음 — 햇살 효과", m["sun"] >= 1, str(m["sun"]))
        chk("맑음 — 비·눈 없음", m["rain"] == 0 and m["snow"] == 0, f'{m["rain"]}/{m["snow"]}')
        pg.screenshot(path=f"{OUT}/빌리지_디테일_데스크톱.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_디테일_스테이지.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_디테일_맑음.png")

        # 걷기
        a = pg.evaluate(MEASURE)["pos"]
        pg.wait_for_timeout(2500)
        c = pg.evaluate(MEASURE)["pos"]
        moved = sum(1 for i, row in enumerate(a) if abs(row[1] - c[i][1]) > 2)
        walking = pg.evaluate("() => document.querySelectorAll('.vil-pet.walking').length")
        flipped = pg.evaluate("() => [...document.querySelectorAll('.vil-pet')].map(e => e.style.getPropertyValue('--fx')).filter(v => v === '-1').length")
        print("    움직인 친구", moved, "· 걷는 중", walking, "· 왼쪽 보는 친구", flipped)
        chk("친구들이 걸어 다님", moved >= 2, str(moved))
        chk("좌우 반전", flipped >= 1, str(flipped))
        bubble = pg.evaluate("""() => { const el = document.querySelector('.vil-pet'); el.click();
            const b = document.querySelector('#vilBubbles .vil-bubble'); return b ? b.textContent : null; }""")
        chk("누르면 말풍선", bool(bubble), str(bubble))
        pg.wait_for_timeout(200)
        pg.screenshot(path=f"{OUT}/빌리지_디테일_말풍선.png")

        worst = 1e9
        for _ in range(8):
            pg.wait_for_timeout(300)
            worst = min(worst, pg.evaluate(MEASURE)["minPet"])
        chk("걷는 동안에도 간격 유지 ≥ 12px", worst >= 12, str(worst))

        # 다른 모습 보기 → 테마 → 다시 오늘 날씨
        before = pg.evaluate(MEASURE)["note"]
        pg.click("#vilShuffle")
        pg.wait_for_timeout(800)
        m2 = pg.evaluate(MEASURE)
        chk("'다른 모습 보기' — 테마 바뀜", m2["note"] != before, f'{before} → {m2["note"]}')
        chk("다른 모습 — 친구·집 유지", m2["count"] == 13 and m2["houses"] == 13, f'{m2["count"]}/{m2["houses"]}')
        chk("다른 모습 — 날씨 효과 없음", m2["umbs"] == 0, str(m2["umbs"]))
        pg.screenshot(path=f"{OUT}/빌리지_디테일_다른모습.png")
        for _ in range(6):
            if pg.evaluate("() => document.querySelector('#vilWxBtn').classList.contains('is-on')"):
                break
            pg.click("#vilShuffle")
            pg.wait_for_timeout(500)
        m3 = pg.evaluate(MEASURE)
        chk("'다른 모습' 여러 번 → 오늘 날씨로 돌아옴", "오늘 날씨" in (m3["badge"] or ""), str(m3["badge"]))
        chk("돌아온 뒤에도 친구 13명", m3["count"] == 13, str(m3["count"]))
        pg.click("#vilShuffle")
        pg.wait_for_timeout(600)
        pg.click("#vilWxBtn")
        pg.wait_for_timeout(700)
        m4 = pg.evaluate(MEASURE)
        chk("'오늘 날씨' 버튼으로 즉시 복귀", pg.evaluate("() => document.querySelector('#vilWxBtn').classList.contains('is-on')"), "")
        pg.screenshot(path=f"{OUT}/빌리지_디테일_오늘날씨복귀.png")
        chk("데스크톱 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── 날씨별 ─────────────────────────────────────
        for kind, label in (("rain", "비"), ("snow", "눈"), ("fog", "안개"), ("thunder", "천둥번개")):
            print(f"\n[2] 날씨 — {label}")
            ctx = b.new_context(viewport={"width": 1600, "height": 1000})
            pg, errs = boot(ctx, [10, 10], kind)
            open_vil(pg)
            mm = pg.evaluate(MEASURE)
            print("    뱃지:", mm["badge"], "· 비", mm["rain"], "· 눈", mm["snow"], "· 웅덩이", mm["puddles"], "· 우산", mm["umbs"])
            if kind in ("rain", "thunder"):
                chk(f"{label} — 빗줄기 있음", mm["rain"] >= 20, str(mm["rain"]))
                chk(f"{label} — 물웅덩이 있음", mm["puddles"] >= 4, str(mm["puddles"]))
                chk(f"{label} — 친구들이 우산을 씀", mm["umbs"] == mm["count"], f'{mm["umbs"]}/{mm["count"]}')
                chk(f"{label} — 뱃지에 비", label[:1] in (mm["badge"] or ""), str(mm["badge"]))
            if kind == "snow":
                chk("눈 — 눈송이 있음", mm["snow"] >= 20, str(mm["snow"]))
                chk("눈 — 눈더미·눈사람", mm["snowmounds"] >= 1 or mm["snowmen"] >= 1, f'{mm["snowmounds"]}/{mm["snowmen"]}')
                chk("눈 — 뱃지에 눈", "눈" in (mm["badge"] or ""), str(mm["badge"]))
                chk("눈 — 우산 없음", mm["umbs"] == 0, str(mm["umbs"]))
            if kind == "fog":
                chk("안개 — 안개 띠 있음", mm["fog"] >= 2, str(mm["fog"]))
            if kind == "thunder":
                chk("천둥번개 — 번쩍임 있음", pg.evaluate("() => document.querySelectorAll('.fx-flash').length") >= 1)
            chk(f"{label} — 이탈 없음·오류 없음", mm["outside"] == 0 and mm["outsideH"] == 0 and len(errs) == 0, f'{mm["outside"]}/{mm["outsideH"]}/{errs[:2]}')
            chk(f"{label} — 친구 간격 유지", mm["minPet"] >= 14, str(mm["minPet"]))
            pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_디테일_{label}.png")
            pg.screenshot(path=f"{OUT}/빌리지_디테일_{label}_전체.png")
            ctx.close()

        # ── 하윤 · 모바일 ──────────────────────────────
        print("\n[3] 하윤 Lv.10 · 모바일 390×844")
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg, errs = boot(ctx, [10, 10], "rain")
        open_vil(pg, "hayun")
        mm = pg.evaluate(MEASURE)
        sheet = pg.evaluate("() => { const r = document.querySelector('.vil-sheet').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }")
        print("    스테이지", mm["stage"], "· 시트", sheet, "· 친구", mm["count"], "· 스타일", len(mm["kinds"]), "· 최소 간격", mm["minPet"])
        print("    뱃지:", mm["badge"])
        chk("모바일 — 친구·집 13", mm["count"] == 13 and mm["houses"] == 13, f'{mm["count"]}/{mm["houses"]}')
        chk("모바일 — 집 스타일 6가지 이상", len(mm["kinds"]) >= 6, str(mm["styles"]))
        chk("모바일 — 이탈 없음", mm["outside"] == 0 and mm["outsideH"] == 0, f'{mm["outside"]}/{mm["outsideH"]}')
        chk("모바일 — 가로 넘침 없음", mm["docOverflow"] <= 0 and mm["stageOverflow"][0] <= 0, f'{mm["docOverflow"]}/{mm["stageOverflow"]}')
        chk("모바일 — 친구 간격 ≥ 2px", mm["minPet"] >= 2, str(mm["minPet"]))   # 2배 확대 뒤엔 핸드폰 한 줄을 4명이 꽉 채워요
        chk("모바일 — 시트가 화면 안", sheet[0] <= 390 and sheet[1] <= 844, str(sheet))
        chk("모바일 — 비 반영", mm["rain"] >= 16 and mm["umbs"] >= 1, f'{mm["rain"]}/{mm["umbs"]}')
        pg.screenshot(path=f"{OUT}/빌리지_디테일_모바일.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_디테일_모바일_스테이지.png")
        chk("모바일 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── 오프라인(날씨 못 받음) ─────────────────────
        print("\n[5] 오프라인 — 날씨를 못 받아도 마을은 열림")
        ctx = b.new_context(viewport={"width": 1500, "height": 1000})
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route("https://api.open-meteo.com/**", lambda r: r.abort())
        pg.goto(f"http://127.0.0.1:{PORT}/index.html")
        pg.wait_for_timeout(400)
        pg.evaluate(SEED, [10, 10])
        pg.reload()
        pg.wait_for_timeout(1600)
        open_vil(pg)
        mo = pg.evaluate(MEASURE)
        print("    뱃지:", mo["badge"], "· 친구", mo["count"])
        chk("오프라인 — 친구·집 13", mo["count"] == 13 and mo["houses"] == 13, f'{mo["count"]}/{mo["houses"]}')
        chk("오프라인 — 뱃지 안내", mo["badge"] and "확인 중" in mo["badge"], str(mo["badge"]))
        chk("오프라인 — 오류 없음", len(errs) == 0, str(errs[:2]))
        pg.screenshot(path=f"{OUT}/빌리지_디테일_오프라인.png")
        ctx.close()

        # ── Lv.24 (친구 많을 때) ───────────────────────
        print("\n[4] Lv.24 — 친구 27명")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [24, 10], "partly")
        open_vil(pg)
        m24 = pg.evaluate(MEASURE)
        print("    친구", m24["count"], "· 집", m24["houses"], "· 스테이지", m24["stage"], "· 최소 간격", m24["minPet"], "· 스타일", len(m24["kinds"]))
        chk("Lv.24 — 27명", m24["count"] == 27, str(m24["count"]))
        chk("Lv.24 — 집 27채", m24["houses"] == 27, str(m24["houses"]))
        chk("Lv.24 — 간격 유지", m24["minPet"] >= 10 and m24["minHouse"] >= 6, f'{m24["minPet"]}/{m24["minHouse"]}')
        chk("Lv.24 — 이탈 없음", m24["outside"] == 0 and m24["outsideH"] == 0, f'{m24["outside"]}/{m24["outsideH"]}')
        chk("Lv.24 — JS 오류 없음", len(errs) == 0, str(errs[:3]))
        pg.screenshot(path=f"{OUT}/빌리지_디테일_Lv24.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_디테일_Lv24_스테이지.png")
        ctx.close()

        b.close()
    srv.shutdown()
    print("\n" + ("모두 통과 ✅" if not FAIL else "실패: " + ", ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
