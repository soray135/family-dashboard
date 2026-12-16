"""🏡 빌리지 친구 2배 확대 검증 — 로컬 서버 + 로컬 더미 데이터만 (실제 방 rooms/7788 · 라이브 URL 없음)

기준(v39, HEAD)과 새 빌드를 나란히 띄워 비교해요.
① 빌리지 친구 하나하나가 기존의 정확히 2배로 렌더링되는지 (데스크톱·모바일)
② 말풍선이 커진 친구를 가리지 않고 머리 위에 뜨는지 · 맨 앞 레이어인지
③ 네 번째 콕 — 킥보드/자전거 위에 앉는 자리·크기가 자연스러운지
④ 마을 밖 이탈·가로 넘침 없음, 4·5·8줄(13·20·32명)에서도 깨지지 않는지
⑤ 빌리지 바깥(도감 카드) 친구 크기는 그대로인지
⑥ JS 오류 0 · 확인 스크린샷 저장
"""
import functools
import http.server
import socketserver
import threading

from playwright.sync_api import sync_playwright

NEW_PORT, BASE_PORT = 8795, 8796
NEW_ROOT = "/workspace/work-famdash"
BASE_ROOT = "/workspace/famdash-base"
OUT = "/workspace/downloads"
FAIL = []


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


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

PETS = r"""
() => {
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const box = el => { const r = el.getBoundingClientRect(); return { l: +(r.left - sr.left).toFixed(1), r: +(r.right - sr.left).toFixed(1), t: +(r.top - sr.top).toFixed(1), b: +(r.bottom - sr.top).toFixed(1), w: +r.width.toFixed(1), h: +r.height.toFixed(1) }; };
  return {
    u: +vilAnim.u.toFixed(2),
    stage: [Math.round(sr.width), Math.round(sr.height)],
    pets: [...document.querySelectorAll('.vil-pet')].map(el => ({ k: el.dataset.key, ...box(el) })),
    houses: [...document.querySelectorAll('.vil-house')].map(el => ({ k: el.dataset.key, ...box(el) })),
    roads: document.querySelectorAll('.vil-road').length,
    dexArt: (() => { const a = document.querySelector('.dex-item .art'); if (!a) return null; const r = a.getBoundingClientRect(); return [+r.width.toFixed(1), +r.height.toFixed(1)]; })(),
    dexCard: (() => { const a = document.querySelector('.dex-item'); if (!a) return null; const r = a.getBoundingClientRect(); return [+r.width.toFixed(1), +r.height.toFixed(1)]; })(),
    stageOverflowX: stage.scrollWidth - stage.clientWidth,
    docOverflow: document.documentElement.scrollWidth - window.innerWidth
  };
}
"""

SETCOUNT = r"""
(n) => {
  const k = state.kids.haseong;
  k.level = Math.max(20, n - 3);
  k.dexOpen = kidDexSeq('haseong').slice(0, n).map(c => c.key);
  renderVillage(false);
  return document.querySelectorAll('.vil-pet').length;
}
"""

# 머리가 위쪽 줄 도로를 파고드는지 (가장 큰 침범 px)
HEAD = r"""
() => {
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const pets = [...document.querySelectorAll('.vil-pet')].map(el => {
    const r = el.getBoundingClientRect();
    return { k: el.dataset.key, top: r.top - sr.top };
  });
  const roads = [...document.querySelectorAll('.vil-road')].map(el => {
    const r = el.getBoundingClientRect();
    return { top: r.top - sr.top, bottom: r.bottom - sr.top };
  });
  let worst = 0, who = null;
  pets.forEach(p => roads.forEach(rd => {
    if (p.top > rd.top && p.top < rd.bottom) {
      const d = rd.bottom - p.top;
      if (d > worst) { worst = d; who = p.k; }
    }
  }));
  return { worst: +worst.toFixed(1), who, u: +vilAnim.u.toFixed(2) };
}
"""

HAYUN = r"""
() => {
  const k = state.kids.hayun;
  k.level = 20; k.xp = 30;
  k.dexOpen = kidDexSeq('hayun').map(c => c.key);   /* 디즈니 공주 포함 */
  return document.querySelectorAll('.vil-pet').length;
}
"""

BUBBLE = r"""
() => {
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const el = document.querySelectorAll('.vil-pet')[3];
  el.click();
  const b = document.querySelector('#vilBubbles .vil-bubble');
  if (!b) return { none: true };
  const r = b.getBoundingClientRect();
  const pr = el.getBoundingClientRect();
  const pe = b.style.pointerEvents;
  b.style.pointerEvents = 'auto';
  const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  b.style.pointerEvents = pe;
  const host = document.querySelector('#vilBubbles');
  return {
    none: false, text: b.textContent,
    gapAboveHead: +(pr.top - r.bottom).toFixed(1),          /* 머리 위 여백(px) */
    overlapPet: !(r.bottom <= pr.top + 1 || r.top >= pr.bottom || r.right <= pr.left || r.left >= pr.right),
    inside: r.left >= sr.left - 1 && r.right <= sr.right + 1 && r.top >= sr.top - 1 && r.bottom <= sr.bottom + 1,
    onTop: !!top && (top === b || b.contains(top) || top.contains(b)),
    layerZ: +getComputedStyle(host).zIndex || 0,
    inPet: document.querySelectorAll('.vil-pet .vil-bubble').length,
    petTop: +(pr.top - sr.top).toFixed(1)
  };
}
"""

RIDE = r"""
() => {
  const el = [...document.querySelectorAll('.vil-pet')][5];
  const out = [];
  for (let i = 0; i < 4; i++) {
    el.click();
    const sc = el.querySelector('.vil-scoot, .vil-bike');
    const inner = el.querySelector('.vil-in');
    out.push({
      ride: el.dataset.ride || '', cls: el.className,
      scooter: !!el.querySelector('.vil-scoot'), bike: !!el.querySelector('.vil-bike'),
      lift: inner ? inner.style.transform : '',
      scW: sc ? +sc.getBoundingClientRect().width.toFixed(1) : 0,
      petW: +el.getBoundingClientRect().width.toFixed(1),
      scBottom: sc ? +(el.getBoundingClientRect().bottom - sc.getBoundingClientRect().bottom).toFixed(1) : 0
    });
  }
  return out;
}
"""

RIDE_OVER = r"""
() => {
  const el = [...document.querySelectorAll('.vil-pet')][5];
  const sc = el.querySelector('.vil-scoot, .vil-bike');
  const stage = document.querySelector('#vilStage');
  const sr = stage.getBoundingClientRect();
  const r = el.getBoundingClientRect();
  return { riding: el.classList.contains('scooting'),
           insideStage: r.left >= sr.left - 40 && r.right <= sr.right + 40,
           scLeft: sc ? +(sc.getBoundingClientRect().left - sr.left).toFixed(1) : null,
           scRight: sc ? +(sc.getBoundingClientRect().right - sr.left).toFixed(1) : null,
           stageW: Math.round(sr.width) };
}
"""


def boot(ctx, port, levels, daytime=True):
    pg = ctx.new_page()
    if daytime:
        # 확인용 스크린샷은 낮 마을로 (밤이면 어두워서 친구들이 잘 안 보여요)
        pg.add_init_script("Date.prototype.getHours = function(){ return 14; };")
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    pg.route("https://api.open-meteo.com/**", lambda r: r.fulfill(
        status=200, content_type="application/json",
        body='{"current":{"temperature_2m":7,"weather_code":1},'
             '"daily":{"temperature_2m_max":[9],"temperature_2m_min":[2],'
             '"precipitation_probability_max":[10]}}'))
    pg.goto(f"http://127.0.0.1:{port}/index.html")
    pg.wait_for_timeout(400)
    assert pg.evaluate(SEED, levels) == "ok"
    pg.reload()
    pg.wait_for_timeout(1300)
    return pg, errs


def open_vil(pg):
    pg.click(".kid-card[data-kid=haseong] .dex-btn")
    pg.wait_for_timeout(400)
    pg.click("#villageBtn")
    pg.wait_for_timeout(1300)


def measure(pg):
    out = {}
    pg.click(".kid-card[data-kid=haseong] .dex-btn")
    pg.wait_for_timeout(700)          # 도감 시트 여는 애니메이션이 끝난 뒤 재요
    out["dex"] = pg.evaluate(PETS)
    pg.click("#villageBtn")
    pg.wait_for_timeout(1400)
    out["vil"] = pg.evaluate(PETS)
    return out


def main():
    socketserver.TCPServer.allow_reuse_address = True
    srv_new = socketserver.TCPServer(("127.0.0.1", NEW_PORT),
                                     functools.partial(http.server.SimpleHTTPRequestHandler, directory=NEW_ROOT))
    srv_base = socketserver.TCPServer(("127.0.0.1", BASE_PORT),
                                      functools.partial(http.server.SimpleHTTPRequestHandler, directory=BASE_ROOT))
    for s in (srv_new, srv_base):
        threading.Thread(target=s.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        b = p.chromium.launch()

        # ── [1] 데스크톱 — 기존 vs 새 빌드 ────────────────────────────
        print("\n[1] 데스크톱 1600×1000 · Lv.10(친구 13명) 기존 ↔ 2배")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg_b, errs_b = boot(ctx, BASE_PORT, [10, 10])
        m_b = measure(pg_b)
        pg_n, errs_n = boot(ctx, NEW_PORT, [10, 10])
        m_n = measure(pg_n)
        v_b, v_n = m_b["vil"], m_n["vil"]
        base = {x["k"]: x["w"] for x in v_b["pets"]}
        new = {x["k"]: x["w"] for x in v_n["pets"]}
        print("    u", v_b["u"], "→", v_n["u"], "· 스테이지", v_b["stage"], "→", v_n["stage"])
        ratios = {k: round(new[k] / base[k], 3) for k in base if k in new}
        print("    기존(px)", {k: base[k] for k in list(base)[:5]}, "…")
        print("    새것(px)", {k: new[k] for k in list(new)[:5]}, "…")
        print("    배율", ratios)
        avg_b = sum(base.values()) / len(base)
        avg_n = sum(new.values()) / len(new)
        print(f"    평균 {avg_b:.1f}px → {avg_n:.1f}px (×{avg_n/avg_b:.3f})")
        chk("u·스테이지 크기 그대로 (레이아웃 안 흔들림)", v_b["u"] == v_n["u"] and v_b["stage"] == v_n["stage"],
            f'{v_b["u"]}/{v_n["u"]} {v_b["stage"]}/{v_n["stage"]}')
        chk("친구 13명 모두 정확히 2.00배", all(abs(r - 2.0) <= 0.02 for r in ratios.values()), str(ratios))
        chk("평균 크기 정확히 2배", abs(avg_n / avg_b - 2) <= 0.02, f"{avg_n/avg_b:.3f}")
        chk("빌리지 밖(도감 카드) 친구 크기는 그대로",
            abs(m_b["dex"]["dexArt"][0] - m_n["dex"]["dexArt"][0]) <= 1,
            f'{m_b["dex"]["dexArt"]} / {m_n["dex"]["dexArt"]}')
        chk("도감 카드 칸 크기도 그대로",
            abs(m_b["dex"]["dexCard"][0] - m_n["dex"]["dexCard"][0]) <= 1 and
            abs(m_b["dex"]["dexCard"][1] - m_n["dex"]["dexCard"][1]) <= 1,
            f'{m_b["dex"]["dexCard"]} / {m_n["dex"]["dexCard"]}')

        # ── [2] 배치 — 이탈·넘침·집 가림 ───────────────────────────
        print("\n[2] 배치 — 마을 밖 이탈·가로 넘침·집 가림 정도")
        W, H = v_n["stage"]
        outside = [x for x in v_n["pets"] if x["l"] < -14 or x["r"] > W + 14 or x["t"] < -2 or x["b"] > H + 2]
        chk("친구가 마을 밖으로 나가지 않음", not outside, str(outside[:2]))
        chk("스테이지 가로 넘침 없음", v_n["stageOverflowX"] <= 0 and v_n["docOverflow"] <= 0,
            f'{v_n["stageOverflowX"]}/{v_n["docOverflow"]}')
        cov = []
        hkey = {h["k"]: h for h in v_n["houses"]}
        for pet in v_n["pets"]:
            hh = hkey.get(pet["k"])
            if not hh:
                continue
            cover = min(1.2, max(0, (hh["b"] - pet["t"]) / max(1, hh["h"])))
            cov.append((pet["k"], round(cover, 2)))
        print("    제 집을 가리는 비율(0~1):", sorted(cov, key=lambda c: -c[1]))
        chk("제 집을 통째로 가리는 친구 없음 (가림 ≤ 0.90)", all(c[1] <= 0.90 for c in cov),
            str([c for c in cov if c[1] > 0.9]))
        names = [x["k"] for x in v_b["pets"] if x["k"] in new]
        # 친구끼리 겹치지 않는지
        ov = 0
        for i, a in enumerate(v_n["pets"]):
            for c in v_n["pets"][i + 1:]:
                if not (a["r"] <= c["l"] or c["r"] <= a["l"] or a["b"] <= c["t"] or c["b"] <= a["t"]):
                    ov += 1
        print("    지금 화면에서 몸이 겹친 친구 쌍:", ov)
        chk("친구끼리 몸이 겹쳐 있지 않음", ov == 0, str(ov))

        # ── [3] 말풍선 ────────────────────────────────────────────
        print("\n[3] 말풍선 — 커진 친구를 가리지 않고 머리 위에")
        bub = pg_b.evaluate(BUBBLE)
        pg_b.wait_for_timeout(2400)
        bub_n = pg_n.evaluate(BUBBLE)
        print("    기존:", {k: bub.get(k) for k in ("gapAboveHead", "overlapPet", "inside", "onTop")})
        print("    새것:", {k: bub_n.get(k) for k in ("gapAboveHead", "overlapPet", "inside", "onTop", "text")})
        chk("말풍선이 뜸", bub_n.get("none") is False and bool(bub_n.get("text")), str(bub_n))
        chk("말풍선이 친구 몸을 가리지 않음", bub_n.get("overlapPet") is False and bub_n.get("gapAboveHead", -99) >= 0,
            str(bub_n.get("gapAboveHead")))
        chk("말풍선이 마을 안에 있음", bub_n.get("inside") is True, str(bub_n))
        chk("말풍선이 맨 앞 레이어(친구 요소 밖)", bub_n.get("onTop") is True and bub_n.get("inPet") == 0,
            str(bub_n.get("inPet")))
        chk("말풍선 레이어 z-index 그대로(420)", bub_n.get("layerZ") == 420, str(bub_n.get("layerZ")))

        # ── [4] 킥보드 · 자전거 ───────────────────────────────────
        print("\n[4] 네 번째 콕 — 킥보드/자전거에 앉는 자리")
        pg_n.wait_for_timeout(600)
        ride = pg_n.evaluate(RIDE)
        print("    콕 1~4:", [(x["ride"], x["scooter"], x["bike"], x["lift"], x["scW"], x["petW"]) for x in ride])
        r4 = ride[3]
        chk("4번째 콕에 탈것 등장", (r4["scooter"] or r4["bike"]) and "scooting" in r4["cls"], str(r4))
        chk("탈것 폭이 친구 몸에 비례 (킥보드 168%·자전거 192%)",
            abs(r4["scW"] / r4["petW"] - (1.92 if r4["bike"] else 1.68)) <= 0.06,
            f'{r4["scW"]}/{r4["petW"]}')
        chk("앉는 높이도 몸 크기에 비례 (lift > 0)", "translate(" in r4["lift"], r4["lift"])
        over = pg_n.evaluate(RIDE_OVER)
        print("    달리는 중:", over)
        chk("달리는 동안 친구가 마을 안에 있음", over["riding"] and over["insideStage"], str(over))
        pg_n.wait_for_url("**")  # noqa  (no-op)
        pg_n.locator("#vilStage").screenshot(path=f"{OUT}/_v2x_ride.png")
        pg_n.wait_for_timeout(9000)
        st = pg_n.evaluate("""() => { const el = [...document.querySelectorAll('.vil-pet')][5];
            return { riding: el.classList.contains('scooting'), left: !!el.querySelector('.vil-scoot,.vil-bike'),
                     inner: el.querySelector('.vil-in').style.transform, z: el.style.zIndex }; }""")
        print("    탈것 내린 뒤:", st)
        chk("탈것을 내리고 원래 자세로 돌아옴", (not st["riding"]) and (not st["left"]), str(st))

        # ── [5] 화면 크기별 · 인원별 ───────────────────────────────
        print("\n[5] 여러 화면·인원에서 깨짐 없는지")
        for label, vp, mob, n in [
            ("데스크톱 1280×800 · 13명", {"width": 1280, "height": 800}, False, 13),
            ("데스크톱 1600×1000 · 20명(5줄)", {"width": 1600, "height": 1000}, False, 20),
            ("데스크톱 1600×1000 · 32명(8줄)", {"width": 1600, "height": 1000}, False, 32),
            ("모바일 390×844 · 32명(8줄)", {"width": 390, "height": 844}, True, 32),
        ]:
            cx = b.new_context(viewport=vp, is_mobile=mob, has_touch=mob)
            pg, errs = boot(cx, NEW_PORT, [max(20, n - 3), 10])
            open_vil(pg)
            got = pg.evaluate(SETCOUNT, n)
            pg.wait_for_timeout(1000)
            mm = pg.evaluate(PETS)
            W2, H2 = mm["stage"]
            out2 = [x for x in mm["pets"] if x["l"] < -14 or x["r"] > W2 + 14 or x["t"] < -2 or x["b"] > H2 + 2]
            print(f"    {label}: 친구 {got} · 길 {mm['roads']} · u {mm['u']} · 스테이지 {mm['stage']} · 이탈 {len(out2)} · 넘침 {mm['stageOverflowX']}/{mm['docOverflow']}")
            chk(f"{label} — 친구 {n}명 그대로", got == n and len(mm["pets"]) == n, f'{got}/{len(mm["pets"])}')
            chk(f"{label} — 이탈·넘침 없음", not out2 and mm["stageOverflowX"] <= 0 and mm["docOverflow"] <= 0,
                f'{len(out2)}/{mm["stageOverflowX"]}/{mm["docOverflow"]}')
            chk(f"{label} — JS 오류 0", len(errs) == 0, str(errs[:2]))
            hd = pg.evaluate(HEAD)
            print(f"      머리가 위쪽 줄 도로를 파고드는 정도: {hd['worst']}px ({hd['who']})")
            chk(f"{label} — 머리가 위쪽 줄 도로를 가리지 않음(≤2px)", hd["worst"] <= 2.0, str(hd))
            if n == 32 and not mob:
                pg.locator("#vilStage").screenshot(path=f"{OUT}/_v2x_32.png")
            cx.close()

        # ── [5b] 하윤 빌리지 — 키 큰 공주 친구들 ─────────────────
        print("\n[5b] 하윤 빌리지(공주 6명 포함 32명) — 키 큰 친구들도 깨끗한지")
        cx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(cx, NEW_PORT, [10, 20])
        pg.click(".kid-card[data-kid=hayun] .dex-btn")
        pg.wait_for_timeout(400)
        got = pg.evaluate(HAYUN)
        pg.click("#villageBtn")
        pg.wait_for_timeout(1300)
        mm = pg.evaluate(PETS)
        hd = pg.evaluate(HEAD)
        W3, H3 = mm["stage"]
        out3 = [x for x in mm["pets"] if x["l"] < -14 or x["r"] > W3 + 14 or x["t"] < -2 or x["b"] > H3 + 2]
        big = sorted(mm["pets"], key=lambda x: -x["h"])[:4]
        print("    친구", len(mm["pets"]), "· u", mm["u"], "· 스테이지", mm["stage"], "· 가장 큰 친구",
              [(x["k"], x["w"], x["h"]) for x in big])
        print("    머리 침범", hd["worst"], "px (", hd["who"], ") · 이탈", len(out3))
        chk("하윤 — 이탈·넘침 없음", not out3 and mm["stageOverflowX"] <= 0 and mm["docOverflow"] <= 0,
            f'{len(out3)}/{mm["stageOverflowX"]}/{mm["docOverflow"]}')
        chk("하윤 — 머리가 위쪽 줄 도로를 가리지 않음(≤2px)", hd["worst"] <= 2.0, str(hd))
        chk("하윤 — JS 오류 0", len(errs) == 0, str(errs[:2]))
        pg.locator("#vilStage").screenshot(path=f"{OUT}/_v2x_hayun.png")
        cx.close()

        chk("데스크톱 JS 오류 0", len(errs_n) == 0, str(errs_n[:3]))
        chk("기존 빌드 JS 오류 0", len(errs_b) == 0, str(errs_b[:3]))
        pg_b.close()

        # ── [6] 확인용 스크린샷 ──────────────────────────────────
        print("\n[6] 확인 스크린샷 저장")
        pg_n.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_캐릭터_2배_확인.png")
        print("    ", f"{OUT}/빌리지_캐릭터_2배_확인.png")

        cx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg_m, errs_m = boot(cx, NEW_PORT, [10, 10])
        open_vil(pg_m)
        mm = pg_m.evaluate(PETS)
        print("    모바일 u", mm["u"], "· 스테이지", mm["stage"], "· 친구",
              [(x["k"], x["w"]) for x in mm["pets"]][:4], "…")
        pg_m.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_캐릭터_2배_모바일.png")
        print("    ", f"{OUT}/빌리지_캐릭터_2배_모바일.png")
        chk("모바일 JS 오류 0", len(errs_m) == 0, str(errs_m[:2]))
        cx.close()

        # ── 전후 비교용 — 같은 씨앗(seed)으로 같은 마을 두 장 ─────────
        FIXSEED = "() => { vilSeed = 777333; renderVillage(false); return true; }"
        for port, shot in ((BASE_PORT, "_cmp_base.png"), (NEW_PORT, "_cmp_new.png")):
            cxc = b.new_context(viewport={"width": 1600, "height": 1000})
            pgs, _ = boot(cxc, port, [10, 10])
            open_vil(pgs)
            pgs.evaluate(FIXSEED)
            pgs.wait_for_timeout(320)
            pgs.locator("#vilStage").screenshot(path=f"{OUT}/{shot}")
            cxc.close()

        b.close()
    srv_new.shutdown()
    srv_base.shutdown()

    # ── [7] 전후 비교 한 장 ───────────────────────────────────
    try:
        from PIL import Image, ImageDraw, ImageFont
        im_b = Image.open(f"{OUT}/_cmp_base.png").convert("RGB")
        im_n = Image.open(f"{OUT}/_cmp_new.png").convert("RGB")
        pad, bar = 16, 54
        w = im_b.width + im_n.width + pad * 3
        h = max(im_b.height, im_n.height) + bar + pad * 2
        cv = Image.new("RGB", (w, h), (246, 244, 252))
        cv.paste(im_b, (pad, bar + pad))
        cv.paste(im_n, (pad * 2 + im_b.width, bar + pad))
        font = ImageFont.truetype("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf", 26)
        d = ImageDraw.Draw(cv)
        d.text((pad + 8, 16), "기존 — 친구 평균 21.8px", font=font, fill=(96, 88, 128))
        d.text((pad * 2 + im_b.width + 8, 16), "지금 — 친구 평균 43.7px (정확히 2배)",
               font=font, fill=(108, 95, 208))
        cv.save(f"{OUT}/빌리지_캐릭터_2배_전후비교.png")
        print("\n[7] 전후 비교 저장:", f"{OUT}/빌리지_캐릭터_2배_전후비교.png", cv.size)
    except Exception as e:
        print("\n[7] 전후 비교 실패:", e)

    print("\n" + ("모두 통과 ✅" if not FAIL else "실패: " + ", ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
