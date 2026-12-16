"""🌉 빌리지 세로 연결길·다리 + 4명마다 줄 확장 검증
   로컬 서버 + 로컬 더미 데이터만 (실제 방 rooms/7788 · 라이브 URL 접근 없음)

① 한 줄 4명 기준 줄 수 = ceil(친구수/4) · 새 줄마다 가로 도로·집 4채
② 줄과 줄 사이 세로 연결 길(인도·횡단보도·나무다리·징검다리)이 도로를 끝까지 이음
③ 친구들이 세로 길로 다른 줄에 실제로 건너감
④ 말풍선이 맨 앞 · 네 번째 콕에 킥보드 (기존 동작 유지)
⑤ 8·13·16·19·20·32명에서 깨짐 없이 늘어나고, 모달 안 세로 스크롤로 구경
⑥ 데스크톱(1600×1000)·모바일(390×844) 스크린샷 · JS 오류 0
"""
import functools
import http.server
import socketserver
import threading

from PIL import Image
from playwright.sync_api import sync_playwright

PORT = 8783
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
  const u = (typeof vilAnim !== 'undefined' && vilAnim.u) || 30;
  const laneYs = (typeof vilAnim !== 'undefined' ? (vilAnim.laneYs || []) : []);
  const conns = (typeof vilAnim !== 'undefined' ? (vilAnim.conns || []) : []);
  const pets = [...document.querySelectorAll('.vil-pet')].map(el => {
    const r = el.getBoundingClientRect();
    return { key: el.dataset.key, top: +el.style.top.replace('px',''), x: +el.style.left.replace('px',''),
             left: r.left - sr.left, right: r.right - sr.left,
             top2: r.top - sr.top, bottom: r.bottom - sr.top, cls: el.className };
  });
  const houses = [...document.querySelectorAll('.vil-house')].map(el => {
    const r = el.getBoundingClientRect();
    return { key: el.dataset.key, top: +el.style.top.replace('px',''),
             left: r.left - sr.left, right: r.right - sr.left,
             top2: r.top - sr.top, bottom: r.bottom - sr.top };
  });
  /* 집을 줄별로 묶기 (top 이 1.4u 안쪽이면 같은 줄) */
  const groups = [];
  houses.slice().sort((a,b) => a.top - b.top).forEach(h => {
    const g = groups.find(x => Math.abs(x.top - h.top) < u * 1.4);
    if (g) { g.n++; g.top = (g.top * (g.n - 1) + h.top) / g.n; }
    else groups.push({ top: h.top, n: 1 });
  });
  /* 세로 연결 길 — 연결마다 그 x 근처 조각들을 모아 도로 사이를 다 잇는지 */
  const chain = conns.map(c => {
    const els = [...stage.querySelectorAll('.vil-vpath,.vil-vbridge,.vil-vstone')].filter(el => {
      const r = el.getBoundingClientRect();
      const cx = r.left - sr.left + r.width / 2;
      return Math.abs(cx - c.x) <= Math.max(8, r.width * 0.7);
    }).map(el => {
      const r = el.getBoundingClientRect();
      return { cls: el.className, top: r.top - sr.top, bottom: r.bottom - sr.top };
    }).sort((a, b) => a.top - b.top);
    return { r: c.r, x: +c.x.toFixed(1), w: +c.w.toFixed(1), type: c.type, edge: !!c.edge, els };
  });
  let outside = 0;
  pets.forEach(p => { if (p.left < -14 || p.right > sr.width + 14 || p.top2 < -2 || p.bottom > sr.height + 2) outside++; });
  const sheet = document.querySelector('.vil-sheet');
  return {
    open: document.querySelector('#villageModal').classList.contains('open'),
    count: pets.length, houses: houses.length,
    roads: document.querySelectorAll('.vil-road').length,
    vpaths: document.querySelectorAll('.vil-vpath').length,
    vcross: document.querySelectorAll('.vil-vcross').length,
    bridges: document.querySelectorAll('.vil-vbridge').length,
    stones: document.querySelectorAll('.vil-vstone').length,
    creeks: document.querySelectorAll('.vil-creek').length,
    rowGroups: groups.map(g => ({ top: Math.round(g.top), n: g.n })),
    laneYs: laneYs.map(v => +v.toFixed(1)),
    u: +u.toFixed(2),
    conns: chain,
    stage: [Math.round(sr.width), Math.round(sr.height)],
    scaleH: +document.querySelector('#vilStage').style.height.replace('px',''),
    sheetScroll: sheet ? [sheet.scrollHeight - sheet.clientHeight, sheet.clientHeight] : [0, 0],
    stageOverflowX: stage.scrollWidth - stage.clientWidth,
    docOverflow: document.documentElement.scrollWidth - window.innerWidth,
    outside,
    countText: document.querySelector('#vilCount').textContent,
    title: document.querySelector('#villageTitle').innerText.replace(/\s+/g, ' ').trim()
  };
}
"""

STATE = r"""
() => {
  const A = vilAnim;
  return {
    rows: A.pets.map(p => p.row),
    states: A.pاتs
  };
}
"""

CROSS = r"""
() => {
  const A = vilAnim;
  return {
    rows: A.pets.map(p => p.row),
    states: A.pets.map(p => p.state),
    tops: A.pets.map(p => Math.round(+p.el.style.top.replace('px',''))),
    crossing: document.querySelectorAll('.vil-pet.crossing').length,
    laneYs: (A.laneYs || []).map(v => Math.round(v))
  };
}
"""

UNLOCK13 = r"""
() => {
  /* Lv.20(다리 개통) + 친구 13명 상태로 마을을 다시 그려요 */
  const k = state.kids.haseong;
  k.level = 20; k.xp = 30;
  k.dexOpen = kidDexSeq('haseong').slice(0, 13).map(c => c.key);
  renderVillage(false);
  return document.querySelectorAll('.vil-pet').length;
}
"""

SETCOUNT = r"""
(n) => {
  const k = state.kids.haseong;
  k.level = Math.max(20, n - 3);              /* Lv.20부터 다리·횡단보도가 열려요 */
  k.dexOpen = kidDexSeq('haseong').slice(0, n).map(c => c.key);
  renderVillage(false);
  return document.querySelectorAll('.vil-pet').length;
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

    def wx(route):
        route.fulfill(status=200, content_type="application/json",
                      body='{"current":{"temperature_2m":7,"weather_code":61},'
                           '"daily":{"temperature_2m_max":[9],"temperature_2m_min":[2],'
                           '"precipitation_probability_max":[80]}}')
    pg.route("https://api.open-meteo.com/**", wx)
    pg.goto(f"http://127.0.0.1:{PORT}/index.html")
    pg.wait_for_timeout(400)
    assert pg.evaluate(SEED, levels) == "ok"
    pg.reload()
    pg.wait_for_timeout(1300)
    return pg, errs


def open_vil(pg, kid="haseong"):
    pg.click(f".kid-card[data-kid={kid}] .dex-btn")
    pg.wait_for_timeout(350)
    pg.click("#villageBtn")
    pg.wait_for_timeout(1100)


def gap_coverage(chain, laneYs, u):
    """연결 길이 위 줄 도로에서 아래 줄 도로까지 끊기지 않고 이어지는지 (최대 빈틈)"""
    r = chain["r"]
    y0 = laneYs[r] - u * 0.34
    y1 = laneYs[r + 1] + u * 0.34
    segs = [(e["top"], e["bottom"]) for e in chain["els"]]
    segs.sort()
    cur = y0
    worst = 0.0
    for a, b in segs:
        if b <= cur:
            continue
        if a > cur:
            worst = max(worst, a - cur)
        cur = max(cur, b)
        if cur >= y1:
            break
    if cur < y1:
        worst = max(worst, y1 - cur)
    return worst


def count_case(b, viewport, n, levels, is_mobile=False, want_rows=None):
    ctx = b.new_context(viewport=viewport, is_mobile=is_mobile, has_touch=is_mobile)
    pg, errs = boot(ctx, levels)
    open_vil(pg)
    got = pg.evaluate(SETCOUNT, n)
    pg.wait_for_timeout(900)
    m = pg.evaluate(MEASURE)
    rows = m["roads"]
    want = want_rows if want_rows else -(-n // 4)
    label = f"{n}명"
    chk(f"{label} — 친구 {n}명 그대로", got == n and m["count"] == n, f'{got}/{m["count"]}')
    chk(f"{label} — 집 {n}채", m["houses"] == n, str(m["houses"]))
    chk(f"{label} — {want}줄 (4명마다 한 줄)", rows == want, f'{rows} vs {want}')
    chk(f"{label} — 한 줄에 최대 4채", all(g["n"] <= 4 for g in m["rowGroups"]) and len(m["rowGroups"]) == rows,
        str(m["rowGroups"]))
    chk(f"{label} — 마을 밖 이탈 없음", m["outside"] == 0, str(m["outside"]))
    chk(f"{label} — 가로 넘침 없음", m["stageOverflowX"] <= 0 and m["docOverflow"] <= 0,
        f'{m["stageOverflowX"]}/{m["docOverflow"]}')
    chk(f"{label} — JS 오류 0", len(errs) == 0, str(errs[:3]))
    ctx.close()
    return m


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        b = p.chromium.launch()

        # ── [1] 데스크톱 · 13명 4줄 ────────────────────────────────
        print("\n[1] 데스크톱 1600×1000 · Lv.10 (13명 = 4줄)")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [10, 10])
        open_vil(pg)
        pg.evaluate(UNLOCK13)
        pg.wait_for_timeout(1000)
        m = pg.evaluate(MEASURE)
        print("   ", m["title"])
        print("    스테이지", m["stage"], "· u", m["u"], "· 친구", m["count"], "· 길", m["roads"],
              "· 세로길", m["vpaths"], "· 횡단보도(세로)", m["vcross"], "· 다리", m["bridges"],
              "· 징검다리", m["stones"], "· 개울", m["creeks"])
        print("    줄별 집 수", m["rowGroups"], "· 줄 y", m["laneYs"])
        chk("빌리지 열림", m["open"] is True)
        chk("13명 = 4줄", m["roads"] == 4, str(m["roads"]))
        chk("줄마다 집이 4채 이하", all(g["n"] <= 4 for g in m["rowGroups"]) and len(m["rowGroups"]) == 4,
            str(m["rowGroups"]))
        chk("세로 연결 길 있음 (줄마다 ≥1)", m["vpaths"] + m["bridges"] > 0 and
            len({c["r"] for c in m["conns"]}) == 3, str(len(m["conns"])))
        worst = 0.0
        detail = []
        for c in m["conns"]:
            g = gap_coverage(c, m["laneYs"], m["u"])
            worst = max(worst, g)
            detail.append(f'r{c["r"]}@x{c["x"]}:{g:.0f}')
        print("    연결마다 빈틈(px):", " ".join(detail))
        chk("세로 길이 위·아래 도로를 끊김 없이 이음 (빈틈 ≤ 0.30u)", worst <= m["u"] * 0.30,
            f"{worst:.1f} / u={m['u']}")
        chk("도로를 건너는 횡단보도 있음", m["vcross"] >= 2 * 3, str(m["vcross"]))
        chk("마을 밖 이탈 없음", m["outside"] == 0, str(m["outside"]))
        chk("가로 넘침 없음", m["stageOverflowX"] <= 0 and m["docOverflow"] <= 0,
            f'{m["stageOverflowX"]}/{m["docOverflow"]}')
        print("    안내문:", m["countText"])
        chk("안내문에 줄 수 표시", "4줄" in m["countText"], m["countText"])
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_연결도로_확인.png")
        pg.screenshot(path=f"{OUT}/빌리지_연결도로_확인_전체.png")

        # ── [2] 세로 길로 줄 건너가기 ──────────────────────────────
        print("\n[2] 친구들이 세로 길로 다른 줄에 건너가는지 (32초 관찰)")
        s0 = pg.evaluate(CROSS)
        moved = set()
        seen_cross = 0
        outside_cross = 0
        rowcount = {}
        for i in range(80):
            pg.wait_for_timeout(400)
            s = pg.evaluate(CROSS)
            seen_cross = max(seen_cross, s["crossing"])
            for a, bb in zip(s0["rows"], s["rows"]):
                pass
            for idx, (r0, r1) in enumerate(zip(s0["rows"], s["rows"])):
                if r0 != r1:
                    moved.add(idx)
            for t in s["tops"]:
                rowcount[t] = rowcount.get(t, 0) + 1
            if s["crossing"]:
                box = pg.evaluate("""() => [...document.querySelectorAll('.vil-pet.crossing')].map(el => {
                    const st = document.querySelector('#vilStage').getBoundingClientRect();
                    const r = el.getBoundingClientRect();
                    return [r.left - st.left, r.right - st.left];
                })""")
                for l, rr in box:
                    if l < -14 or rr > m["stage"][0] + 14:
                        outside_cross += 1
        s1 = pg.evaluate(CROSS)
        print("    줄을 바꾼 친구", len(moved), "명 · 건너는 중 목격", seen_cross, "명 · 줄별 관측",
              {k: v for k, v in sorted(rowcount.items())})
        chk("세로 길로 줄을 건너간 친구 있음", len(moved) >= 1, str(len(moved)))
        chk("건너는 동작(.crossing) 실제로 보임", seen_cross >= 1, str(seen_cross))
        chk("건너는 동안에도 마을 밖으로 안 나감", outside_cross == 0, str(outside_cross))
        chk("여러 줄이 동시에 살아 있음", len([k for k, v in rowcount.items() if v > 0]) >= 3,
            str(rowcount))
        pg.screenshot(path=f"{OUT}/빌리지_세로길_건너기.png")

        # ── [3] 말풍선 · 네 번째 콕 킥보드 ────────────────────────
        print("\n[3] 말풍선 맨 앞 · 네 번째 콕 킥보드")
        info = pg.evaluate("""() => {
          const pets = [...document.querySelectorAll('.vil-pet')];
          const el = pets[3];
          el.click();
          const b = document.querySelector('#vilBubbles .vil-bubble');
          if (!b) return { none: true };
          const r = b.getBoundingClientRect();
          const pe = b.style.pointerEvents;
          b.style.pointerEvents = 'auto';
          const top = document.elementFromPoint(r.left + r.width/2, r.top + r.height/2);
          b.style.pointerEvents = pe;
          const bub = document.querySelector('#vilBubbles');
          return { none: false, text: b.textContent,
                   onTop: !!top && (top === b || b.contains(top) || top.contains(b)),
                   atTop: top ? (top.className || top.tagName) : null,
                   layerZ: +getComputedStyle(bub).zIndex || 0,
                   inPet: document.querySelectorAll('.vil-pet .vil-bubble').length,
                   inStage: r.left >= document.querySelector('#vilStage').getBoundingClientRect().left - 2 };
        }""")
        chk("누르면 말풍선이 뜸", info.get("none") is False and bool(info.get("text")), str(info))
        chk("말풍선이 맨 앞에 그려짐", info.get("onTop") is True, str(info))
        chk("말풍선이 친구 요소 안에 남지 않음", info.get("inPet") == 0, str(info.get("inPet")))
        pg.wait_for_timeout(2400)
        sc = pg.evaluate("""() => {
          const el = [...document.querySelectorAll('.vil-pet')][5];
          const out = [];
          for (let i = 0; i < 4; i++) {
            el.click();
            out.push({ scoot: !!el.querySelector('.vil-scoot'),
                       bike: !!el.querySelector('.vil-bike'), ride: el.dataset.ride || '',
                       cls: el.className,
                       bubble: !!document.querySelector('#vilBubbles .vil-bubble') });
          }
          return out;
        }""")
        print("    콕 4번:", [(x["scoot"], "scoot" in x["cls"]) for x in sc])
        chk("1~3번째 콕은 점프·말풍선", sc[0]["scoot"] is False and sc[1]["scoot"] is False and
            sc[0]["bubble"] and sc[1]["bubble"], str(sc[:3]))
        chk("4번째 콕에 탈것(킥보드/자전거) 등장",
            (sc[3]["scoot"] or sc[3]["bike"]) and "scooting" in sc[3]["cls"], str(sc[3]))
        pg.wait_for_timeout(3200)
        pg.screenshot(path=f"{OUT}/빌리지_킥보드_확인.png")
        chk("데스크톱 JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── [4] 확장 — 16명(4줄) vs 20명(5줄) ────────────────────
        print("\n[4] 확장 — 16명(4줄) vs 20명(5줄)")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [20, 10])
        open_vil(pg)
        n16 = pg.evaluate(SETCOUNT, 16)
        pg.wait_for_timeout(900)
        m16 = pg.evaluate(MEASURE)
        pg.locator("#vilStage").screenshot(path=f"{OUT}/_vil16.png")
        n20 = pg.evaluate(SETCOUNT, 20)
        pg.wait_for_timeout(900)
        m20 = pg.evaluate(MEASURE)
        pg.locator("#vilStage").screenshot(path=f"{OUT}/_vil20.png")
        print("    16명:", n16, "명 · 길", m16["roads"], "· 스테이지", m16["stage"],
              "| 20명:", n20, "명 · 길", m20["roads"], "· 스테이지", m20["stage"])
        chk("16명 = 4줄", m16["roads"] == 4, str(m16["roads"]))
        chk("20명 = 5줄 (새 줄 자동 추가)", m20["roads"] == 5, str(m20["roads"]))
        chk("20명 — 새 줄에도 집 4채", max(g["n"] for g in m20["rowGroups"]) <= 4 and
            sum(g["n"] for g in m20["rowGroups"]) == 20, str(m20["rowGroups"]))
        chk("20명 — 새 줄까지 세로 길로 이어짐", len({c["r"] for c in m20["conns"]}) == 4,
            str(len(m20["conns"])))
        chk("20명 — 이탈·넘침 없음", m20["outside"] == 0 and m20["stageOverflowX"] <= 0,
            f'{m20["outside"]}/{m20["stageOverflowX"]}')
        chk("확장 JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # 두 장을 위아래로 붙여 한 장으로
        im16 = Image.open(f"{OUT}/_vil16.png").convert("RGB")
        im20 = Image.open(f"{OUT}/_vil20.png").convert("RGB")
        pad, bar = 14, 30
        w = max(im16.width, im20.width) + pad * 2
        h = im16.height + im20.height + pad * 3 + bar * 2
        canvas = Image.new("RGB", (w, h), (246, 244, 252))
        canvas.paste(im16, (pad, bar + pad))
        canvas.paste(im20, (pad, bar + pad * 2 + im16.height + bar))
        canvas.save(f"{OUT}/빌리지_확장_확인.png")

        # ── [5] 여러 인원 ─────────────────────────────────────────
        print("\n[5] 여러 인원 — 8 · 13 · 19 · 32명")
        vp = {"width": 1600, "height": 1000}
        for n, lv in [(8, 20), (13, 20), (19, 20), (32, 20)]:
            mm = count_case(b, vp, n, [lv, 10])
            print("   ", n, "명 → 길", mm["roads"], "· 줄별", mm["rowGroups"], "· 스테이지", mm["stage"],
                  "· 시트 스크롤", mm["sheetScroll"])

        # ── [6] 모바일 ────────────────────────────────────────────
        print("\n[6] 모바일 390×844")
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg, errs = boot(ctx, [10, 10])
        open_vil(pg)
        pg.evaluate(UNLOCK13)
        pg.wait_for_timeout(1000)
        mm = pg.evaluate(MEASURE)
        print("    스테이지", mm["stage"], "· u", mm["u"], "· 길", mm["roads"], "· 줄별", mm["rowGroups"],
              "· 시트 스크롤", mm["sheetScroll"])
        chk("모바일 — 13명 = 4줄", mm["roads"] == 4 and mm["count"] == 13, f'{mm["roads"]}/{mm["count"]}')
        chk("모바일 — 세로 길·횡단보도 있음", mm["vpaths"] + mm["bridges"] > 0 and mm["vcross"] >= 4,
            f'{mm["vpaths"]}/{mm["vcross"]}')
        chk("모바일 — 이탈·넘침 없음", mm["outside"] == 0 and mm["stageOverflowX"] <= 0 and
            mm["docOverflow"] <= 0, f'{mm["outside"]}/{mm["stageOverflowX"]}/{mm["docOverflow"]}')
        chk("모바일 — 줄마다 집 4채 이하", all(g["n"] <= 4 for g in mm["rowGroups"]), str(mm["rowGroups"]))
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_연결도로_모바일.png")
        pg.screenshot(path=f"{OUT}/빌리지_연결도로_모바일_전체.png")

        # 모바일에서도 스크롤로 모두 볼 수 있는지 (32명)
        pg.evaluate(SETCOUNT, 32)
        pg.wait_for_timeout(900)
        m32 = pg.evaluate(MEASURE)
        print("    모바일 32명 — 길", m32["roads"], "· 스테이지", m32["stage"], "· 시트 스크롤", m32["sheetScroll"])
        chk("모바일 32명 = 8줄", m32["roads"] == 8, str(m32["roads"]))
        chk("모바일 32명 — 모달 안에서 8줄 모두 보임(스크롤 포함)",
            m32["sheetScroll"][0] > 0 or m32["stage"][1] <= m32["sheetScroll"][1],
            str(m32["sheetScroll"]))
        chk("모바일 32명 — 이탈 없음", m32["outside"] == 0, str(m32["outside"]))
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_확장_모바일_32명.png")
        chk("모바일 JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()

        b.close()
    srv.shutdown()
    print("\n" + ("모두 통과 ✅" if not FAIL else "실패: " + ", ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
