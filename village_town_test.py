"""🏡 빌리지 '마을' 검증 — 로컬 서버 + 로컬 더미 데이터만 (실제 방·라이브 URL 없음)

① Lv.10에서 해금된 친구 수만큼만 나오는지 (하성·하윤 13명)
② 친구마다 자기 집이 하나씩 있는지
③ 친구들이 실제로 걸어 다니는지 (시간 간격 좌표 변화) · 좌우 반전
④ 친구끼리 최소 간격 유지 (겹침·다닥다닥 없음)
⑤ 집끼리도 최소 간격 유지
⑥ 데스크톱·모바일 스크린샷 · 마을 밖 이탈/가로 넘침 0 · JS 오류 0
⑦ '다른 모습 보기' 동작
"""
import functools
import http.server
import socketserver
import threading

from playwright.sync_api import sync_playwright

PORT = 8771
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
  const pets = [...document.querySelectorAll('.vil-pet')].map(el => {
    const r = el.getBoundingClientRect();
    return { key: el.dataset.key, x: +el.style.left.replace('px',''), top: +el.style.top.replace('px',''),
             w: r.width, h: r.height, cx: r.left + r.width/2, cy: r.top + r.height/2,
             cls: el.className, left: r.left - sr.left, right: r.right - sr.left,
             top2: r.top - sr.top, bottom: r.bottom - sr.top };
  });
  const houses = [...document.querySelectorAll('.vil-house')].map(el => {
    const r = el.getBoundingClientRect();
    return { key: el.dataset.key, left: r.left - sr.left, right: r.right - sr.left,
             top: r.top - sr.top, bottom: r.bottom - sr.top, w: r.width, h: r.height };
  });
  let minPet = Infinity, pair = null;
  for (let i = 0; i < pets.length; i++) for (let j = i + 1; j < pets.length; j++) {
    const a = pets[i], b = pets[j];
    const dx = Math.max(0, Math.max(a.left, b.left) - Math.min(a.right, b.right));
    const dy = Math.max(0, Math.max(a.top2, b.top2) - Math.min(a.bottom, b.bottom));
    const d = Math.hypot(dx, dy);
    if (d < minPet) { minPet = d; pair = [a.key, b.key]; }
  }
  let minHouse = Infinity, hpair = null;
  for (let i = 0; i < houses.length; i++) for (let j = i + 1; j < houses.length; j++) {
    const a = houses[i], b = houses[j];
    const dx = Math.max(0, Math.max(a.left, b.left) - Math.min(a.right, b.right));
    const dy = Math.max(0, Math.max(a.top, b.top) - Math.min(a.bottom, b.bottom));
    const d = Math.hypot(dx, dy);
    if (d < minHouse) { minHouse = d; hpair = [a.key, b.key]; }
  }
  const outside = pets.filter(p => p.left < -14 || p.right > sr.width + 14 || p.top2 < -2 || p.bottom > sr.height + 2).length;
  return {
    open: document.querySelector('#villageModal').classList.contains('open'),
    count: pets.length, houses: houses.length,
    note: document.querySelector('#vilNote').textContent,
    title: document.querySelector('#villageTitle').innerText.replace(/\s+/g,' ').trim(),
    dexCount: +document.querySelector('.kid-card[data-kid=haseong] [data-dexcount]').textContent,
    stage: [Math.round(sr.width), Math.round(sr.height)],
    stageOverflow: stage.scrollWidth - stage.clientWidth,
    minPet: Math.round(minPet), pair,
    minHouse: Math.round(minHouse), hpair,
    outside,
    docOverflow: document.documentElement.scrollWidth - window.innerWidth,
    props: document.querySelectorAll('.vil-prop').length,
    roads: document.querySelectorAll('.vil-road').length,
    crosses: document.querySelectorAll('.vil-cross').length,
    lakes: document.querySelectorAll('.vil-prop[data-kind=lake],.vil-prop[data-kind=pond]').length,
    names: [...document.querySelectorAll('.vil-house')].slice(0,4).map(e => e.dataset.style),
    pos: pets.map(p => [p.key, Math.round(p.x), Math.round(p.top)])
  };
}
"""

FAIL = []


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


def boot(ctx, levels):
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    pg.goto(f"http://127.0.0.1:{PORT}/index.html")
    pg.wait_for_timeout(400)
    assert pg.evaluate(SEED, levels) == "ok"
    pg.reload()
    pg.wait_for_timeout(1200)
    return pg, errs


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        b = p.chromium.launch()

        # ── 데스크톱 · Lv.10 ─────────────────────────────
        print("\n[1] 데스크톱 1600×1000 · Lv.10")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [10, 10])
        pg.click('.kid-card[data-kid=haseong] .dex-btn')
        pg.wait_for_timeout(400)
        pg.click("#villageBtn")
        pg.wait_for_timeout(900)
        m1 = pg.evaluate(MEASURE)
        print("   ", m1["title"], "| 스테이지", m1["stage"], "| props", m1["props"])
        print("    친구", m1["count"], "/ 도감", m1["dexCount"], "· 집", m1["houses"], "· 길", m1["roads"], "· 횡단보도", m1["crosses"], "· 호수", m1["lakes"])
        print("    친구 사이 최소", m1["minPet"], m1["pair"], "· 집 사이 최소", m1["minHouse"], m1["hpair"])
        chk("빌리지 열림", m1["open"] is True)
        chk("해금한 친구만 (Lv.10 = 13명)", m1["count"] == 13, str(m1["count"]))
        chk("친구 수 = 도감 해금 수", m1["count"] == m1["dexCount"], f'{m1["count"]} vs {m1["dexCount"]}')
        chk("친구마다 집 하나", m1["houses"] == m1["count"], f'{m1["houses"]} vs {m1["count"]}')
        chk("길·횡단보도 있음", m1["roads"] >= 2 and m1["crosses"] >= 2, f'{m1["roads"]}/{m1["crosses"]}')
        chk("연못 있음", m1["lakes"] >= 1, str(m1["lakes"]))
        chk("소품 있음", m1["props"] >= 5, str(m1["props"]))
        chk("친구끼리 최소 간격 ≥ 18px", m1["minPet"] >= 18, f'{m1["minPet"]} {m1["pair"]}')
        chk("집끼리 최소 간격 ≥ 12px", m1["minHouse"] >= 12, f'{m1["minHouse"]} {m1["hpair"]}')
        chk("마을 밖 이탈 없음", m1["outside"] == 0, str(m1["outside"]))
        chk("가로 넘침 없음", m1["docOverflow"] <= 0 and m1["stageOverflow"] <= 0, f'{m1["docOverflow"]}/{m1["stageOverflow"]}')
        pg.screenshot(path=f"{OUT}/빌리지_마을_데스크톱.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_마을_스테이지.png")

        # 걷는지 — 좌표가 시간에 따라 바뀌는지
        a = pg.evaluate(MEASURE)["pos"]
        pg.wait_for_timeout(2600)
        bb = pg.evaluate(MEASURE)["pos"]
        pg.wait_for_timeout(2600)
        c = pg.evaluate(MEASURE)["pos"]
        da = {k: v for k, (k2, v, t) in enumerate(a)}
        moved1 = sum(1 for i, row in enumerate(a) if abs(row[1] - bb[i][1]) > 2)
        moved2 = sum(1 for i, row in enumerate(bb) if abs(row[1] - c[i][1]) > 2)
        walking = pg.evaluate("() => document.querySelectorAll('.vil-pet.walking').length")
        flipped = pg.evaluate("() => [...document.querySelectorAll('.vil-pet')].map(e => e.style.getPropertyValue('--fx')).filter(v => v === '-1').length")
        print("    움직인 친구:", moved1, "/", moved2, "· 걷는 중:", walking, "· 왼쪽 보는 친구:", flipped)
        chk("친구들이 실제로 걸어 다님", moved1 >= 2 and moved2 >= 2, f"{moved1},{moved2}")
        chk("걷는 중 표시(걷기 모션)", walking >= 1, str(walking))
        chk("방향에 따라 좌우 반전", flipped >= 1, str(flipped))

        # 걷는 동안에도 간격 유지되는지 3초간 반복 확인
        worst = 1e9
        for _ in range(10):
            pg.wait_for_timeout(320)
            v = pg.evaluate(MEASURE)["minPet"]
            worst = min(worst, v)
        print("    3초 동안 친구 사이 최소 간격:", worst)
        chk("걷는 동안에도 간격 유지 ≥ 14px", worst >= 14, str(worst))
        pg.screenshot(path=f"{OUT}/빌리지_마을_걷는중.png")

        # 말풍선 (걷는 중 클릭)
        walker = pg.evaluate("""() => {
          const el = document.querySelector('.vil-pet.walking') || document.querySelector('.vil-pet');
          el.click();
          const b = document.querySelector('#vilBubbles .vil-bubble');
          return b ? b.textContent : null;
        }""")
        chk("걷는 중에도 누르면 말풍선", bool(walker), str(walker))
        pg.wait_for_timeout(300)
        pg.screenshot(path=f"{OUT}/빌리지_마을_말풍선.png")

        # 다른 모습 보기
        before = pg.evaluate(MEASURE)["note"]
        pg.click("#vilShuffle")
        pg.wait_for_timeout(900)
        m2 = pg.evaluate(MEASURE)
        chk("'다른 모습 보기' — 테마 바뀜", m2["note"] != before, f'{before} → {m2["note"]}')
        chk("'다른 모습 보기' 후에도 친구·집 수 그대로", m2["count"] == 13 and m2["houses"] == 13, f'{m2["count"]}/{m2["houses"]}')
        chk("'다른 모습 보기' 후 간격 유지", m2["minPet"] >= 14 and m2["minHouse"] >= 12, f'{m2["minPet"]}/{m2["minHouse"]}')
        pg.screenshot(path=f"{OUT}/빌리지_마을_다른모습.png")
        chk("데스크톱 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── 하윤 Lv.10 ──────────────────────────────────
        print("\n[2] 하윤 Lv.10")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [10, 10])
        pg.click('.kid-card[data-kid=hayun] .dex-btn')
        pg.wait_for_timeout(400)
        pg.click("#villageBtn")
        pg.wait_for_timeout(900)
        mh = pg.evaluate(MEASURE)
        chk("하윤도 13명", mh["count"] == 13, str(mh["count"]))
        chk("하윤 집 13채", mh["houses"] == 13, str(mh["houses"]))
        pg.screenshot(path=f"{OUT}/빌리지_마을_하윤.png")
        chk("하윤 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── 모바일 ──────────────────────────────────────
        print("\n[3] 모바일 390×844 · Lv.10")
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg, errs = boot(ctx, [10, 10])
        pg.click('.kid-card[data-kid=haseong] .dex-btn')
        pg.wait_for_timeout(400)
        pg.click("#villageBtn")
        pg.wait_for_timeout(900)
        mm = pg.evaluate(MEASURE)
        sheet = pg.evaluate("() => { const r = document.querySelector('.vil-sheet').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }")
        print("    스테이지", mm["stage"], "· 시트", sheet, "· 친구", mm["count"], "· 최소 간격", mm["minPet"])
        chk("모바일 — 친구·집 13", mm["count"] == 13 and mm["houses"] == 13, f'{mm["count"]}/{mm["houses"]}')
        chk("모바일 — 마을 밖 이탈 없음", mm["outside"] == 0, str(mm["outside"]))
        chk("모바일 — 가로 넘침 없음", mm["docOverflow"] <= 0 and mm["stageOverflow"] <= 0, f'{mm["docOverflow"]}/{mm["stageOverflow"]}')
        chk("모바일 — 친구 간격 유지 ≥ 12px", mm["minPet"] >= 12, f'{mm["minPet"]} {mm["pair"]}')
        chk("모바일 — 시트가 화면 안", sheet[0] <= 390 and sheet[1] <= 844, str(sheet))
        pg.screenshot(path=f"{OUT}/빌리지_마을_모바일.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_마을_모바일_스테이지.png")
        moved = pg.evaluate("() => document.querySelectorAll('.vil-pet.walking').length")
        chk("모바일 — 걷는 친구 있음", moved >= 1, str(moved))
        chk("모바일 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── Lv.24 (많을 때) ─────────────────────────────
        print("\n[4] Lv.24 — 친구 27명")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [24, 10])
        pg.click('.kid-card[data-kid=haseong] .dex-btn')
        pg.wait_for_timeout(400)
        pg.click("#villageBtn")
        pg.wait_for_timeout(1100)
        m24 = pg.evaluate(MEASURE)
        print("    친구", m24["count"], "· 집", m24["houses"], "· 스테이지", m24["stage"], "· 최소 간격", m24["minPet"])
        chk("Lv.24 — 27명 모두 나옴", m24["count"] == 27, str(m24["count"]))
        chk("Lv.24 — 집 27채", m24["houses"] == 27, str(m24["houses"]))
        chk("Lv.24 — 간격 유지", m24["minPet"] >= 12 and m24["minHouse"] >= 10, f'{m24["minPet"]}/{m24["minHouse"]}')
        chk("Lv.24 — 이탈 없음", m24["outside"] == 0, str(m24["outside"]))
        pg.screenshot(path=f"{OUT}/빌리지_마을_Lv24.png")
        chk("Lv.24 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        ctx.close()

        b.close()
    srv.shutdown()
    print("\n" + ("모두 통과 ✅" if not FAIL else "실패: " + ", ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
