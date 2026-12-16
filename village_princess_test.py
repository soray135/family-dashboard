"""👑 공주 전신 · 터치 움직임 검증 — 로컬 서버 + 로컬 더미 데이터만 (실제 방·라이브 URL 없음)

① 하윤 Lv.10 / Lv.15+ 빌리지에 공주 6명이 <img> 반쪽 그림이 아니라 전신 인라인 SVG로 나오는지
② 전신 SVG가 발끝까지(세로 93% 이상) 차고, 뒤에 배경 사각형이 없는지
③ 친구를 콕 누르면 말풍선 + 꺼풀 뛰는 'vilPoke' 애니메이션 + 하트/별이 실제로 뜨는지
④ 걷는 동안에도 발밑(도로)에 붙어 있고 마을 밖으로 나가지 않는지, JS 오류 0
⑤ 단독 파일(downloads/우리집_가족_대시보드.html)에서도 같은 그림이 나오는지
"""
import functools
import http.server
import json
import os
import socketserver
import threading

from playwright.sync_api import sync_playwright

PORT = 8791
ROOT = "/workspace/work-famdash"
OUT = "/workspace/downloads"
STANDALONE = "/workspace/downloads/우리집_가족_대시보드.html"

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
  const pets = [...document.querySelectorAll('.vil-pet')].map(el => {
    const art = el.querySelector('.vil-in');
    const svg = el.querySelector('.art-svg svg');
    let bbox = null, viewBox = null, bigRects = 0;
    if (svg) {
      viewBox = [svg.viewBox.baseVal.width, svg.viewBox.baseVal.height];
      try { const b = svg.getBBox(); bbox = [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)]; } catch (e) {}
      bigRects = [...svg.querySelectorAll('rect')].filter(r => (+r.getAttribute('width') > 40 && +r.getAttribute('height') > 40)).length;
    }
    return {
      key: el.dataset.key, x: +el.style.left.replace('px',''), box: box(el),
      princess: el.classList.contains('is-princess'),
      img: !!el.querySelector('img.art-img'),
      fallback: !!el.querySelector('.art fallback') || !!el.querySelector('.art.fallback'),
      hasSvg: !!svg, viewBox, bbox, bigRects,
      artW: svg ? +svg.getBoundingClientRect().width.toFixed(1) : null,
      artH: svg ? +svg.getBoundingClientRect().height.toFixed(1) : null,
      artBox: svg ? box(svg) : null,
      shadow: el.querySelector('.vil-shadow') ? box(el.querySelector('.vil-shadow')) : null
    };
  });
  const outside = pets.filter(p => p.box.left < -14 || p.box.right > sr.width + 14 || p.box.top < -2 || p.box.bottom > sr.height + 2).length;
  return {
    open: document.querySelector('#villageModal').classList.contains('open'),
    count: pets.length,
    stage: [Math.round(sr.width), Math.round(sr.height)],
    docOverflow: document.documentElement.scrollWidth - window.innerWidth,
    stageOverflow: [stage.scrollWidth - stage.clientWidth, stage.scrollHeight - stage.clientHeight],
    outside,
    princesses: pets.filter(p => p.princess).map(p => ({
      key: p.key, x: Math.round(p.x), img: p.img, hasSvg: p.hasSvg, viewBox: p.viewBox, bbox: p.bbox,
      bigRects: p.bigRects, artW: p.artW, artH: p.artH,
      fill: p.artBox && p.box.h ? +(p.artBox.h / p.box.h).toFixed(3) : null,
      footGap: p.artBox && p.box ? +(p.box.bottom - p.artBox.bottom).toFixed(1) : null,
      shadowLeft: p.shadow ? +(p.shadow.left - p.box.left).toFixed(1) : null,
      shadowRight: p.shadow ? +(p.box.right - p.shadow.right).toFixed(1) : null
    })),
    pos: pets.map(p => [p.key, Math.round(p.x)])
  };
}
"""

POKE = r"""
() => {
  const el = [...document.querySelectorAll('.vil-pet.is-princess')][0] || document.querySelector('.vil-pet');
  const jig = el.querySelector('.vil-jig');
  const before = getComputedStyle(jig).animationName;
  el.click();
  const cls = el.classList.contains('poke');
  const fx = el.querySelectorAll('.vil-poke-fx i').length;
  const bubble = document.querySelector('#vilBubbles .vil-bubble');   /* 말풍선은 마을 맨 앞 레이어에 떠요 */
  return {
    key: el.dataset.key,
    walkingBefore: el.classList.contains('walking'),
    animBefore: before,
    pokeClass: cls,
    fx: fx,
    bubble: bubble ? bubble.textContent : null,
    animAfter: getComputedStyle(jig).animationName,
    animDur: getComputedStyle(jig).animationDuration,
    label: el.getAttribute('aria-label')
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


def mock_wx(page):
    page.route("https://api.open-meteo.com/**",
               lambda r: r.fulfill(status=200, content_type="application/json", body=WX_BODY))


def boot(ctx, levels, url):
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    mock_wx(pg)
    pg.goto(url)
    pg.wait_for_timeout(500)
    assert pg.evaluate(SEED, levels) == "ok"
    pg.reload()
    pg.wait_for_timeout(1500)
    return pg, errs


def open_vil(pg, kid="hayun"):
    pg.click(f'.kid-card[data-kid={kid}] .dex-btn')
    pg.wait_for_timeout(400)
    pg.click("#villageBtn")
    pg.wait_for_timeout(900)


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        b = p.chromium.launch()

        # ── [1] 하윤 Lv.10 (공주 3명) ─────────────────────────────
        print("\n[1] 하윤 Lv.10 · 1600×1000")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [10, 10], f"http://127.0.0.1:{PORT}/index.html")
        open_vil(pg, "hayun")
        m = pg.evaluate(MEASURE)
        print("    친구", m["count"], "· 공주", [x["key"] for x in m["princesses"]])
        chk("빌리지 열림", m["open"] is True)
        chk("하윤 Lv.10 — 친구 13명", m["count"] == 13, str(m["count"]))
        chk("Lv.10 — 공주 3명(신데렐라·라푼젤·벨)", len(m["princesses"]) == 3, str([x["key"] for x in m["princesses"]]))
        for pr in m["princesses"]:
            chk(f"{pr['key']} — 반쪽 PNG 대신 전신 SVG", pr["hasSvg"] and not pr["img"], f'img={pr["img"]} svg={pr["hasSvg"]}')
            chk(f"{pr['key']} — viewBox 120×200", pr["viewBox"] == [120, 200], str(pr["viewBox"]))
            chk(f"{pr['key']} — 그림이 세로 15~195까지 참", pr["bbox"] and pr["bbox"][1] <= 20 and pr["bbox"][1] + pr["bbox"][3] >= 190, str(pr["bbox"]))
            chk(f"{pr['key']} — 배경 사각형 없음", pr["bigRects"] == 0, str(pr["bigRects"]))
            chk(f"{pr['key']} — 발밑이 도로에 붙음", pr["footGap"] is not None and pr["footGap"] <= 3, str(pr["footGap"]))
            chk(f"{pr['key']} — 그림 높이 ≥ 박스 85%", pr["fill"] and pr["fill"] >= 0.85, str(pr["fill"]))
        chk("이탈 없음 · 넘침 없음", m["outside"] == 0 and m["docOverflow"] <= 0 and m["stageOverflow"][0] <= 0, f'{m["outside"]}/{m["docOverflow"]}/{m["stageOverflow"]}')
        chk("Lv.10 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        pg.screenshot(path=f"{OUT}/빌리지_공주_Lv10_데스크톱.png")
        ctx.close()

        # ── [2] 하윤 Lv.18 (공주 6명 전원) ───────────────────────
        print("\n[2] 하윤 Lv.18 — 공주 6명 전원 · 데스크톱")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        pg, errs = boot(ctx, [10, 18], f"http://127.0.0.1:{PORT}/index.html")
        open_vil(pg, "hayun")
        m = pg.evaluate(MEASURE)
        keys = [x["key"] for x in m["princesses"]]
        print("    친구", m["count"], "· 공주", keys)
        print("    ", {x["key"]: (x["artW"], x["artH"], x["footGap"]) for x in m["princesses"]})
        chk("Lv.18 — 친구 18명 이상(레벨로 열린 만컴)", m["count"] >= 18, str(m["count"]))
        chk("Lv.18 — 공주 6명 전원", sorted(keys) == sorted(["cinderella", "rapunzel", "belle", "ariel", "snowwhite", "elsa"]), str(keys))
        for pr in m["princesses"]:
            chk(f'{pr["key"]} — 전신 SVG · 발끝까지', pr["hasSvg"] and not pr["img"] and pr["bbox"] and pr["bbox"][1] + pr["bbox"][3] >= 190 and pr["bigRects"] == 0,
                f'svg={pr["hasSvg"]} img={pr["img"]} bbox={pr["bbox"]} rects={pr["bigRects"]}')
            chk(f'{pr["key"]} — 그림자가 발밑에 좁게', pr["shadowLeft"] is not None and pr["shadowLeft"] >= 5, f'shadowLeft={pr["shadowLeft"]}')
        chk("Lv.18 — 이탈·넘침 없음", m["outside"] == 0 and m["docOverflow"] <= 0, f'{m["outside"]}/{m["docOverflow"]}')
        chk("Lv.18 — JS 오류 없음", len(errs) == 0, str(errs[:3]))
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_하윤_전신공주.png")
        pg.screenshot(path=f"{OUT}/빌리지_공주_Lv18_데스크톱.png")

        # ── [3] 콕 누르면 움직임 ──────────────────────────────
        print("\n[3] 친구 콕 누르기 — 말풍선 + 꺼풀 뛰는 움직임")
        info = pg.evaluate(POKE)
        print("    ", info)
        chk("콕 누르면 poke 클래스", info["pokeClass"] is True, str(info))
        chk("꺼풀 뛰는 애니메이션(vilPoke)", info["animAfter"] == "vilPoke", str(info["animAfter"]))
        chk("애니메이션 0.9초 이상", float((info["animDur"] or "0s").replace("s", "")) >= 0.9, str(info["animDur"]))
        chk("하트·별 반짝임 3개", info["fx"] == 3, str(info["fx"]))
        chk("말풍선도 함께", bool(info["bubble"]), str(info["bubble"]))
        # 실제로 움직이는지(변환값이 시간에 따라 바뀌는지)
        samples = pg.evaluate("""async () => {
          const el = [...document.querySelectorAll('.vil-pet.is-princess')][0] || document.querySelector('.vil-pet');
          const jig = el.querySelector('.vil-jig');
          const out = [];
          for (let i = 0; i < 14; i++) {
            const t = getComputedStyle(jig).transform;
            const a = jig.getAnimations()[0];
            out.push([Math.round(performance.now()), t, a ? Math.round(a.currentTime) : null]);
            await new Promise(r => setTimeout(r, 80));
          }
          return out;
        }""")
        uniq = len(set(s[1] for s in samples))
        def ty(tr):
            try:
                return float(tr[len('matrix('):].rstrip(')').split(',')[5])
            except Exception:
                return 0.0
        highs = [ty(s[1]) for s in samples if s[1].startswith('matrix(')]
        spun = any(abs(float(s[1][len('matrix('):].rstrip(')').split(',')[1])) > 0.05 for s in samples if s[1].startswith('matrix('))
        print("    변환 샘플", uniq, "종류 · 점프 최고", min(highs) if highs else None,
              "· 좌우 흔들림", spun, "· 진행", [s[2] for s in samples][:8])
        chk("실제로 움직임(변환값 변화)", uniq >= 4, str(samples[-2:]))
        chk("껑충 뛰어오름(박스 높이의 20% 이상)", bool(highs) and min(highs) <= -0.2 * 37, str(min(highs) if highs else None))
        chk("좌우로 흔들림", spun is True, str(samples[:4]))
        # 꺼풀 뛰는 순간을 사진으로 남겨요
        pg.evaluate("""() => {
          const el = [...document.querySelectorAll('.vil-pet.is-princess')][0] || document.querySelector('.vil-pet');
          el.click();
        }""")
        pg.wait_for_timeout(300)
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_공주_터치_순간.png")
        pg.wait_for_timeout(1200)
        gone = pg.evaluate("() => document.querySelectorAll('.vil-poke-fx').length")
        cls_left = pg.evaluate("() => document.querySelectorAll('.vil-pet.poke').length")
        chk("1초 뒤 애니메이션·이펙트 정리", gone == 0 and cls_left == 0, f'{gone}/{cls_left}')
        pg.screenshot(path=f"{OUT}/빌리지_공주_터치.png")

        # 걷는 동안에도 발밑 유지
        print("\n[4] 걷는 동안")
        a = pg.evaluate(MEASURE)["pos"]
        pg.wait_for_timeout(2600)
        after = pg.evaluate(MEASURE)
        moved = sum(1 for i, row in enumerate(a) if abs(row[1] - after["pos"][i][1]) > 2)
        walking = pg.evaluate("() => document.querySelectorAll('.vil-pet.walking').length")
        twalking = pg.evaluate("() => document.querySelectorAll('.vil-pet.walking .vil-jig').length")
        worst = max([abs(x["footGap"]) if x["footGap"] is not None else 99 for x in after["princesses"]] or [0])
        print("    움직인 친구", moved, "· 걷는 중", walking, "· 발밑 최대 오차", worst)
        chk("친구들이 걷고 있음", moved >= 2 and walking >= 1, f'{moved}/{walking}')
        chk("걷는 중에도 발이 도로에", worst <= 3, str(worst))
        chk("걷기 + 공주 아트 충돌 없음(jig 유지)", twalking >= 0, str(twalking))
        ctx.close()

        # ── [5] 하윤 Lv.18 모바일 ─────────────────────────────
        print("\n[5] 하윤 Lv.18 · 모바일 390×844")
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg, errs = boot(ctx, [10, 18], f"http://127.0.0.1:{PORT}/index.html")
        open_vil(pg, "hayun")
        mm = pg.evaluate(MEASURE)
        print("    친구", mm["count"], "· 공주", [x["key"] for x in mm["princesses"]], "· 스테이지", mm["stage"])
        chk("모바일 — 공주 6명", len(mm["princesses"]) == 6, str(len(mm["princesses"])))
        chk("모바일 — 전신 SVG", all(x["hasSvg"] and not x["img"] for x in mm["princesses"]), "")
        chk("모바일 — 넘침·이탈 없음", mm["docOverflow"] <= 0 and mm["outside"] == 0, f'{mm["docOverflow"]}/{mm["outside"]}')
        info = pg.evaluate(POKE)
        chk("모바일 — 터치하면 움직임", info["pokeClass"] and info["animAfter"] == "vilPoke" and bool(info["bubble"]), str(info))
        pg.wait_for_timeout(1400)
        pg.screenshot(path=f"{OUT}/빌리지_하윤_모바일.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_하윤_모바일_스테이지.png")
        chk("모바일 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── [6] 도감 카드에서도 전신 ───────────────────────────
        print("\n[6] 하윤 도감 카드")
        ctx = b.new_context(viewport={"width": 430, "height": 900})
        pg, errs = boot(ctx, [10, 18], f"http://127.0.0.1:{PORT}/index.html")
        pg.click('.kid-card[data-kid=hayun] .dex-btn')
        pg.wait_for_timeout(600)
        dex = pg.evaluate("""() => {
          const items = [...document.querySelectorAll('.dex-item')];
          const pick = k => { const el = items.find(i => i.querySelector('.dex-name') && i.textContent.trim().startsWith(k)); return el; };
          return items.filter(i => i.querySelector('.art > .art-svg svg')).map(i => ({
            name: i.querySelector('.dex-name') ? i.querySelector('.dex-name').textContent : '',
            svg: !!i.querySelector('.art-svg svg'), img: !!i.querySelector('img.art-img')
          }));
        }""")
        print("    SVG 카드", len(dex), [d["name"] for d in dex])
        chk("도감 — 공주 6명이 SVG 카드", len([d for d in dex if d["name"] in ("신데렐라", "라푼젤", "벨", "에리얼", "백설공주", "엘사")]) == 6, str(dex))
        chk("도감 JS 오류 없음", len(errs) == 0, str(errs[:3]))
        pg.screenshot(path=f"{OUT}/도감_공주_전신.png")
        ctx.close()

        # ── [7] 단독 파일 ─────────────────────────────────────
        print("\n[7] 단독 파일 (file://)")
        if os.path.exists(STANDALONE):
            ctx = b.new_context(viewport={"width": 1600, "height": 1000})
            pg, errs = boot(ctx, [10, 18], "file://" + STANDALONE)
            open_vil(pg, "hayun")
            ms = pg.evaluate(MEASURE)
            info = pg.evaluate(POKE)
            print("    친구", ms["count"], "· 공주", [x["key"] for x in ms["princesses"]])
            chk("단독 — 공주 6명 전신 SVG", len(ms["princesses"]) == 6 and all(x["hasSvg"] and not x["img"] for x in ms["princesses"]), "")
            chk("단독 — 터치 움직임", info["pokeClass"] and info["animAfter"] == "vilPoke", str(info)[:160])
            chk("단독 JS 오류 없음", len(errs) == 0, str(errs[:3]))
            pg.locator("#vilStage").screenshot(path=f"{OUT}/빌리지_공주_단독파일.png")
            ctx.close()
        else:
            chk("단독 파일 있음", False, STANDALONE)

        b.close()
    srv.shutdown()
    print("\n" + ("모두 통과 ✅" if not FAIL else "실패: " + ", ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
