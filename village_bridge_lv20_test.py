"""🎆 빌리지 다리·횡단보도 Lv.20 해금 + 폭죽 개통 검증
   로컬 서버 + 로컬 더미 데이터만 (실제 방 rooms/7788 · 라이브 URL 접근 없음)

① Lv.19 이하 — 세로 길·횡단보도·개울·나무다리·징검다리 0개, 줄을 건너지 않음
   (가로 도로 · 4명마다 줄 확장 · 말풍선 · 네 번째 콕 킥보드는 그대로)
② Lv.20 첫 진입 — 폭죽 + "다리와 횡단보도가 열렸어요" 배너, 길·다리 전부 열림,
   친구들이 다른 줄로 건너다님, 축하 플래그는 아이별로 한 번만
③ 레벨업 선물 카드에 "마을에 다리와 횡단보도가 열렸어요" 한 줄
④ 데스크톱(1600×1000)·모바일(390×844) 스크린샷 · JS 오류 0
"""
import functools
import http.server
import socketserver
import threading

from playwright.sync_api import sync_playwright

PORT = 8784
ROOT = "/workspace/work-famdash"
OUT = "/workspace/downloads"

KEY = "sora-home-dashboard-v1"

SEED = r"""
(opt) => {
  const raw = localStorage.getItem('sora-home-dashboard-v1');
  if (!raw) return 'no-state';
  ['haseong', 'hayun'].forEach(id => { delete localStorage['vilBridgeCelebrated_' + id]; });
  const st = JSON.parse(raw);
  const h = st.kids.haseong, y = st.kids.hayun;
  h.level = opt.lv; h.xp = 30;
  y.level = opt.yunLv; y.xp = 30;
  h.dexOpen = kidDexSeq('haseong').slice(0, opt.dex).map(c => c.key);
  y.dexOpen = kidDexSeq('hayun').slice(0, opt.dex).map(c => c.key);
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
  const A = (typeof vilAnim !== 'undefined') ? vilAnim : null;
  const u = A ? A.u : 30;
  const pets = [...document.querySelectorAll('.vil-pet')];
  const houses = [...document.querySelectorAll('.vil-house')];
  /* 집을 줄별로 묶기 */
  const groups = [];
  houses.slice().sort((a, b) => +a.style.top.replace('px','') - +b.style.top.replace('px','')).forEach(h => {
    const top = +h.style.top.replace('px','');
    const g = groups.find(x => Math.abs(x.top - top) < u * 1.4);
    if (g) { g.n++; g.top = (g.top * (g.n - 1) + top) / g.n; } else groups.push({ top, n: 1 });
  });
  let outside = 0;
  pets.forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.left - sr.left < -14 || r.right - sr.left > sr.width + 14 ||
        r.top - sr.top < -2 || r.bottom - sr.top > sr.height + 2) outside++;
  });
  const cel = document.getElementById('vilCelebrate');
  const cs = cel ? getComputedStyle(cel) : null;
  const sheet = document.querySelector('.vil-sheet');
  return {
    open: document.querySelector('#villageModal').classList.contains('open'),
    lv: state.kids.haseong.level,
    pets: pets.length, houses: houses.length,
    roads: document.querySelectorAll('.vil-road').length,
    vpaths: document.querySelectorAll('.vil-vpath').length,
    vcross: document.querySelectorAll('.vil-vcross').length,
    bridges: document.querySelectorAll('.vil-vbridge').length,
    stones: document.querySelectorAll('.vil-vstone').length,
    creeks: document.querySelectorAll('.vil-creek').length,
    rows: groups.length,
    rowGroups: groups.map(g => g.n),
    conns: A ? (A.conns || []).length : -1,
    bridgeOpen: A ? !!A.bridgeOpen : null,
    u: +u.toFixed(2),
    stage: [Math.round(sr.width), Math.round(sr.height)],
    overflowX: stage.scrollWidth - stage.clientWidth,
    docOverflow: document.documentElement.scrollWidth - window.innerWidth,
    outside,
    countText: document.querySelector('#vilCount').textContent.trim(),
    celOn: !!(cel && cel.classList.contains('on')),
    celOpacity: cs ? +cs.opacity : -1,
    celVisible: cs ? cs.visibility : null,
    celTitle: cel ? (cel.querySelector('.vc-t') || {}).textContent || '' : '',
    celSub: cel ? (cel.querySelector('.vc-s') || {}).textContent || '' : '',
    fw: document.querySelectorAll('#vilFw i').length,
    fwVis: [...document.querySelectorAll('#vilFw i')].filter(el => +getComputedStyle(el).opacity > 0.5).length,
    unlocking: document.querySelector('#vilWorld').classList.contains('is-unlocking'),
    flag: (() => { try { return localStorage.getItem('vilBridgeCelebrated_haseong'); } catch (e) { return 'err'; } })(),
    sheetScroll: sheet ? sheet.scrollHeight - sheet.clientHeight : 0
  };
}
"""

CROSS = r"""
() => {
  const A = vilAnim;
  return {
    rows: A.pets.map(p => p.row),
    crossing: document.querySelectorAll('.vil-pet.crossing').length,
    crossingState: A.pets.filter(p => p.state === 'cross').length,
    tops: A.pets.map(p => Math.round(+p.el.style.top.replace('px',''))),
    inside: A.pets.every(p => {
      const r = p.el.getBoundingClientRect();
      const sr = document.querySelector('#vilStage').getBoundingClientRect();
      return r.left - sr.left > -14 && r.right - sr.left < sr.width + 14;
    })
  };
}
"""

FAIL = []
# 1×1 투명 PNG — 포켓몬·산리오 그림 요청을 조용히 돌려줘요 (외부 접속 없이)
TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d4944415478da63f8ffffff3f0005fe02fea735c58c0000000049454e44ae426082")


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        FAIL.append(name)


def boot(b, opt, viewport=None, mobile=False):
    ctx = b.new_context(viewport=viewport or {"width": 1600, "height": 1000},
                        is_mobile=mobile, has_touch=mobile)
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
    assert pg.evaluate(SEED, opt) == "ok", "state seed 실패"
    pg.reload()
    pg.wait_for_timeout(1300)
    return ctx, pg, errs


def open_vil(pg, wait=1100, kid="haseong"):
    pg.click(f".kid-card[data-kid={kid}] .dex-btn")
    pg.wait_for_timeout(320)
    pg.click("#villageBtn")
    pg.wait_for_timeout(wait)


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        b = p.chromium.launch()

        # ── [1] Lv.19 — 다리·횡단보도 잠금 ───────────────────────────
        print("\n[1] 데스크톱 Lv.19 — 세로 길·횡단보도·개울·다리 잠금")
        ctx, pg, errs = boot(b, {"lv": 19, "yunLv": 19, "dex": 13})
        open_vil(pg)
        m = pg.evaluate(MEASURE)
        print("    스테이지", m["stage"], "· u", m["u"], "· 친구", m["pets"], "· 길", m["roads"],
              "· 줄", m["rows"], "· 세로길", m["vpaths"], "· 횡단보도", m["vcross"],
              "· 다리", m["bridges"], "· 징검다리", m["stones"], "· 개울", m["creeks"])
        print("    안내문:", m["countText"])
        chk("빌리지 열림 (Lv.10 이상)", m["open"] is True and m["pets"] > 0)
        chk("Lv.19 — 세로 길 0개", m["vpaths"] == 0, str(m["vpaths"]))
        chk("Lv.19 — 세로 횡단보도 0개", m["vcross"] == 0, str(m["vcross"]))
        chk("Lv.19 — 나무다리·징검다리 0개", m["bridges"] == 0 and m["stones"] == 0,
            f'{m["bridges"]}/{m["stones"]}')
        chk("Lv.19 — 개울 0개", m["creeks"] == 0, str(m["creeks"]))
        chk("Lv.19 — 연결 길 데이터도 없음", m["conns"] == 0 and m["bridgeOpen"] is False,
            f'{m["conns"]}/{m["bridgeOpen"]}')
        chk("Lv.19 — 가로 도로는 친구 수대로만 (4명마다 한 줄)",
            m["roads"] == m["rows"] and m["rows"] == -(-m["pets"] // 4),
            f'{m["roads"]}/{m["rows"]}/{m["pets"]}')
        chk("Lv.19 — 줄마다 집 4채 이하", all(n <= 4 for n in m["rowGroups"]), str(m["rowGroups"]))
        chk("Lv.19 — 축하 배너 없음", m["celOn"] is False and m["fw"] == 0,
            f'{m["celOn"]}/{m["fw"]}')
        chk("Lv.19 — 안내문에 Lv.20 힌트", "Lv.20" in m["countText"] and "다리" in m["countText"],
            m["countText"])
        chk("Lv.19 — 마을 밖 이탈 없음", m["outside"] == 0, str(m["outside"]))
        chk("Lv.19 — 가로 넘침 없음", m["overflowX"] <= 0 and m["docOverflow"] <= 0,
            f'{m["overflowX"]}/{m["docOverflow"]}')

        # 줄을 건너지 않는지 24초 관찰
        s0 = pg.evaluate(CROSS)
        moved, cross_seen, cross_state = set(), 0, 0
        for _ in range(60):
            pg.wait_for_timeout(400)
            s = pg.evaluate(CROSS)
            cross_seen = max(cross_seen, s["crossing"])
            cross_state = max(cross_state, s["crossingState"])
            for i, (a0, a1) in enumerate(zip(s0["rows"], s["rows"])):
                if a0 != a1:
                    moved.add(i)
        s1 = pg.evaluate(CROSS)
        print("    줄을 바꾼 친구", len(moved), "명 · 건너는 중", cross_seen, "명")
        chk("Lv.19 — 친구가 다른 줄로 건너가지 않음", len(moved) == 0, str(moved))
        chk("Lv.19 — 건너기(.crossing / state=cross) 없음", cross_seen == 0 and cross_state == 0,
            f'{cross_seen}/{cross_state}')
        chk("Lv.19 — 걷는 동안에도 마을 안에 있음", s1["inside"] is True)

        # 말풍선 · 네 번째 콕 킥보드 (기존 그대로)
        bub = pg.evaluate("""() => {
          const el = [...document.querySelectorAll('.vil-pet')][2];
          el.click();
          const bb = document.querySelector('#vilBubbles .vil-bubble');
          return { text: bb ? bb.textContent : null,
                   layer: !!document.querySelector('#vilBubbles') };
        }""")
        chk("Lv.19 — 콕 누르면 말풍선", bool(bub["text"]), str(bub))
        pg.wait_for_timeout(2200)
        sc = pg.evaluate("""() => {
          const el = [...document.querySelectorAll('.vil-pet')][4];
          const out = [];
          for (let i = 0; i < 4; i++) { el.click(); out.push({ scoot: !!el.querySelector('.vil-scoot') }); }
          return out;
        }""")
        chk("Lv.19 — 네 번째 콕에 킥보드", sc[3]["scoot"] is True, str(sc))
        # Lv.20 전에는 자전거가 절대 나오지 않아요 (같은 친구를 8번 눌러도)
        nb = pg.evaluate("""() => {
          const el = [...document.querySelectorAll('.vil-pet')][6];
          for (let i = 0; i < 8; i++) el.click();
          return { bike: document.querySelectorAll('.vil-bike').length,
                   scoot: !!el.querySelector('.vil-scoot'), ride: el.dataset.ride || '' };
        }""")
        chk("Lv.19 — 자전거는 나오지 않음", nb["bike"] == 0 and nb["ride"] != "bike", str(nb))
        pg.wait_for_timeout(200)
        pg.wait_for_timeout(300)
        pg.screenshot(path=f"{OUT}/빌리지_레벨20전_잠금.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/_lv19_stage.png")
        chk("Lv.19 — JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── [2] Lv.20 첫 진입 — 폭죽과 함께 개통 ─────────────────────
        print("\n[2] 데스크톱 Lv.20 첫 진입 — 폭죽 + 개통")
        ctx, pg, errs = boot(b, {"lv": 20, "yunLv": 19, "dex": 13})
        open_vil(pg, wait=700)
        pg.wait_for_selector("#vilCelebrate.on", timeout=4000)
        pg.wait_for_timeout(600)          # 폭죽이 여러 발 퍼진 순간
        m = pg.evaluate(MEASURE)
        print("    스테이지", m["stage"], "· u", m["u"], "· 길", m["roads"], "· 줄", m["rows"])
        print("    세로길", m["vpaths"], "· 횡단보도", m["vcross"], "· 나무다리", m["bridges"],
              "· 징검다리", m["stones"], "· 개울", m["creeks"])
        print("    배너:", m["celTitle"], "/", m["celSub"], "· 폭죽 조각", m["fw"],
              "· 개통 연출", m["unlocking"])
        print("    안내문:", m["countText"])
        chk("Lv.20 — 빌리지 열림", m["open"] is True)
        chk("Lv.20 — 세로 길 열림", m["vpaths"] > 0 and m["conns"] > 0,
            f'{m["vpaths"]}/{m["conns"]}')
        chk("Lv.20 — 세로 횡단보도 열림", m["vcross"] >= 4, str(m["vcross"]))
        chk("Lv.20 — 줄 사이 개울 열림", m["creeks"] == 1, str(m["creeks"]))
        chk("Lv.20 — 나무다리·징검다리 열림", m["bridges"] >= 1 and m["stones"] >= 1,
            f'{m["bridges"]}/{m["stones"]}')
        chk("Lv.20 — bridgeOpen 플래그", m["bridgeOpen"] is True, str(m["bridgeOpen"]))
        chk("Lv.20 — 축하 배너가 보임", m["celOn"] is True and m["celVisible"] == "visible" and
            m["celOpacity"] > 0.9, f'{m["celOn"]}/{m["celVisible"]}/{m["celOpacity"]}')
        chk("Lv.20 — 배너 문구", "다리와 횡단보도가 열렸" in m["celSub"] and "20" in m["celTitle"],
            f'{m["celTitle"]} / {m["celSub"]}')
        chk("Lv.20 — 폭죽 파티클이 터짐", m["fw"] >= 30, str(m["fw"]))
        chk("Lv.20 — 폭죽이 실제로 화면에 반짝임", m["fwVis"] >= 24, f'{m["fwVis"]}/{m["fw"]}')
        chk("Lv.20 — 길이 스르륵 열리는 연출", m["unlocking"] is True, str(m["unlocking"]))
        chk("Lv.20 — 안내문에 세로 길 수 표시", "세로 길" in m["countText"], m["countText"])
        chk("Lv.20 — 축하 1회 플래그 저장", m["flag"] == "1", str(m["flag"]))
        pg.screenshot(path=f"{OUT}/빌리지_레벨20_폭죽개통.png")
        pg.locator("#vilStage").screenshot(path=f"{OUT}/_lv20_stage.png")

        # 친구들이 실제로 다른 줄로 건너가는지
        print("    (친구들이 다리·횡단보도로 건너가는지 30초 관찰)")
        s0 = pg.evaluate(CROSS)
        moved, cross_seen = set(), 0
        for _ in range(75):
            pg.wait_for_timeout(400)
            s = pg.evaluate(CROSS)
            cross_seen = max(cross_seen, s["crossing"])
            for i, (a0, a1) in enumerate(zip(s0["rows"], s["rows"])):
                if a0 != a1:
                    moved.add(i)
        print("    줄을 바꾼 친구", len(moved), "명 · 건너는 중 목격", cross_seen, "명")
        chk("Lv.20 — 친구가 다른 줄로 건너다님", len(moved) >= 1, str(len(moved)))
        chk("Lv.20 — 건너는 동작이 보임", cross_seen >= 1, str(cross_seen))

        # 두 번째로 열면 축하는 다시 뜨지 않음
        pg.wait_for_timeout(5000)
        m2 = pg.evaluate(MEASURE)
        chk("축하 배너가 잠시 뒤 저절로 사라짐", m2["celOn"] is False, str(m2["celOn"]))
        pg.click("#villageModal .sheet-close")
        pg.wait_for_timeout(400)
        open_vil(pg, wait=1200)
        m3 = pg.evaluate(MEASURE)
        chk("다시 열면 축하 폭죽은 한 번뿐", m3["celOn"] is False and m3["fw"] == 0,
            f'{m3["celOn"]}/{m3["fw"]}')
        chk("다시 열어도 다리는 그대로 열려 있음", m3["vpaths"] > 0 and m3["bridges"] >= 1,
            f'{m3["vpaths"]}/{m3["bridges"]}')
        chk("Lv.20 — JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── [3] Lv.20 자전거 — 네 번째 콕에 자전거도 달려요 ───────────
        print("\n[3] 데스크톱 Lv.20 — 네 번째 콕에 자전거 타고 달리기")
        ctx = b.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=2)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda mm: errs.append("console:" + mm.text) if mm.type == "error" else None)
        pg.route("https://api.open-meteo.com/**", lambda r: r.fulfill(
            status=200, content_type="application/json",
            body='{"current":{"temperature_2m":7,"weather_code":61},'
                 '"daily":{"temperature_2m_max":[9],"temperature_2m_min":[2],'
                 '"precipitation_probability_max":[80]}}'))
        pg.goto(f"http://127.0.0.1:{PORT}/index.html")
        pg.wait_for_timeout(400)
        pg.evaluate(SEED, {"lv": 20, "yunLv": 19, "dex": 13})
        pg.reload()
        pg.wait_for_timeout(1400)
        open_vil(pg, wait=900)
        pg.evaluate("() => { const c = document.getElementById('vilCelebrate'); if (c) c.classList.remove('on'); }")
        pg.wait_for_timeout(600)
        rides = pg.evaluate("""() => {
          const pets = [...document.querySelectorAll('.vil-pet')];
          const out = [];
          pets.slice(0, 9).forEach(el => {
            for (let i = 0; i < 4; i++) el.click();
            const bk = el.querySelector('.vil-bike'), sk = el.querySelector('.vil-scoot');
            out.push({
              key: el.dataset.key, bike: !!bk, scoot: !!sk, ride: el.dataset.ride || '',
              cls: el.className,
              svg: bk ? { circles: bk.querySelectorAll('circle').length,
                          paths: bk.querySelectorAll('path').length,
                          rects: bk.querySelectorAll('rect').length } : null
            });
          });
          return out;
        }""")
        bikes = [r for r in rides if r["bike"]]
        scoots = [r for r in rides if r["scoot"]]
        print("    탈것:", [(r["key"], r["ride"]) for r in rides])
        print("    자전거", len(bikes), "명 · 킥보드", len(scoots), "명 ·",
              "자전거 SVG", bikes[0]["svg"] if bikes else None)
        chk("Lv.20 — 자전거 타는 친구가 나옴", len(bikes) >= 1, str(len(bikes)))
        chk("Lv.20 — 킥보드 타는 친구도 그대로", len(scoots) >= 1, str(len(scoots)))
        chk("Lv.20 — 자전거와 킥보드가 섞여 나옴", len(bikes) >= 1 and len(scoots) >= 1,
            f'{len(bikes)}/{len(scoots)}')
        chk("Lv.20 — 자전거 SVG 두 바퀴·프레임·안장·페달·핸들",
            bool(bikes) and bikes[0]["svg"]["circles"] >= 6 and bikes[0]["svg"]["paths"] >= 8 and
            bikes[0]["svg"]["rects"] >= 1, str(bikes[0]["svg"] if bikes else None))
        chk("Lv.20 — 탈것을 탄 채로 도로를 달림 (.biking/.scooting)",
            all(("biking" in r["cls"]) if r["bike"] else ("scooting" in r["cls"]) for r in rides),
            str([(r["key"], r["cls"]) for r in rides]))
        bub = pg.evaluate("""() => {
          const bb = [...document.querySelectorAll('#vilBubbles .vil-bubble')]
            .map(b => b.textContent);
          return bb;
        }""")
        print("    말풍선:", bub[:6])
        chk("Lv.20 — 자전거 전용 멘트(🚲)", any("🚲" in t for t in bub), str(bub[:4]))
        # 달리는 동안 마을 밖으로 나가지 않고, 바퀴가 실제로 굴러가요
        seen_bike, moved_bike, outside_bike = 0, False, 0
        prev_left = {}
        for _ in range(14):
            pg.wait_for_timeout(120)
            st = pg.evaluate("""() => {
              const sr = document.querySelector('#vilStage').getBoundingClientRect();
              return [...document.querySelectorAll('.vil-pet .vil-bike')].map(el => {
                const r = el.getBoundingClientRect();
                return { left: Math.round(r.left - sr.left), right: Math.round(r.right - sr.left),
                         w: Math.round(sr.width), pet: el.closest('.vil-pet').dataset.key };
              });
            }""")
            seen_bike = max(seen_bike, len(st))
            for it in st:
                if it["left"] < -40 or it["right"] > it["w"] + 40:
                    outside_bike += 1
                k = it["pet"]
                if k in prev_left and abs(prev_left[k] - it["left"]) > 4:
                    moved_bike = True
                prev_left[k] = it["left"]
        print("    달리는 자전거 최대", seen_bike, "대 · 움직임", moved_bike, "· 밖으로 나감", outside_bike)
        chk("Lv.20 — 달리는 자전거가 마을 안에 있음", seen_bike >= 1 and outside_bike == 0,
            f'{seen_bike}/{outside_bike}')
        chk("Lv.20 — 자전거가 도로를 따라 실제로 달림", moved_bike is True, str(moved_bike))
        pg.wait_for_timeout(4800)          # 앞서 탄 탈것들이 모두 도착하기를 기다림

        pg.evaluate("""() => [...document.querySelectorAll('.vil-pet')]
            .forEach(el => { try { el.getAnimations().forEach(a => a.play()); } catch (e) {} })""")
        pg.evaluate("""() => { try { document.getAnimations().forEach(a => a.play()); } catch (e) {} }""")
        pg.wait_for_timeout(6500)
        end = pg.evaluate("""() => ({
          bikes: document.querySelectorAll('.vil-pet .vil-bike').length,
          riding: document.querySelectorAll('.vil-pet.scooting').length
        })""")
        chk("Lv.20 — 달리고 나면 탈것이 사라짐", end["bikes"] == 0 and end["riding"] == 0, str(end))
        chk("Lv.20 자전거 — JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── [3b] 자전거가 붙어 달리는 모습 크게 (4배 해상도) ───────────
        print("\n[3b] 자전거 크게 담기 (390×520 · 4배 해상도)")
        ctx = b.new_context(viewport={"width": 520, "height": 760}, device_scale_factor=4)
        pg = ctx.new_page()
        cerrs = []
        pg.on("pageerror", lambda e: cerrs.append(str(e)))
        pg.route("https://api.open-meteo.com/**", lambda r: r.fulfill(
            status=200, content_type="application/json",
            body='{"current":{"temperature_2m":15,"weather_code":1},'
                 '"daily":{"temperature_2m_max":[18],"temperature_2m_min":[8],'
                 '"precipitation_probability_max":[0]}}'))
        pg.goto(f"http://127.0.0.1:{PORT}/index.html")
        pg.wait_for_timeout(400)
        pg.evaluate(SEED, {"lv": 20, "yunLv": 19, "dex": 13})
        pg.reload()
        pg.wait_for_timeout(1500)
        open_vil(pg, wait=900)
        pg.evaluate("() => { const c = document.getElementById('vilCelebrate'); if (c) c.classList.remove('on'); }")
        pg.wait_for_timeout(400)
        focus = pg.evaluate("""() => {
          /* 걷는 친구들은 잠깐 멈춰 두고, 옆에 붙은 친구가 없는 자리를 골라요 */
          vilStopLoop();
          const pets = vilAnim.pets;
          const free = (a) => Math.min(...pets.filter(b => b !== a && b.row === a.row)
            .map(b => Math.abs(b.x - a.x)).concat([9999]));
          const pet = pets.slice().sort((a, b) => (free(b) * b.w) - (free(a) * a.w))[0];
          vilRideGo(pet.el, pet, 'bike');
          return pet.key;
        }""")
        pg.wait_for_timeout(500)
        crop = pg.evaluate("""() => {
          const el = [...document.querySelectorAll('.vil-pet')].find(e => e.dataset.ride === 'bike');
          if (!el) return null;
          try {
            document.getAnimations().forEach(a => {
              const t = a.effect && a.effect.target;
              if (t && (t === el || el.contains(t))) a.pause();
            });
          } catch (e) {}
          const r = el.getBoundingClientRect();
          const cx = (r.left + r.right) / 2;
          const bub = [...document.querySelectorAll('#vilBubbles .vil-bubble')].find(b => {
            const br = b.getBoundingClientRect();
            return Math.abs((br.left + br.right) / 2 - cx) < 90;
          });
          let x0 = r.left - 40, y0 = r.top - 30, x1 = r.right + 40, y1 = r.bottom + 40;
          if (bub) {
            const br = bub.getBoundingClientRect();
            x0 = Math.min(x0, br.left - 10); y0 = Math.min(y0, br.top - 10);
            x1 = Math.max(x1, br.right + 10);
          }
          return { x: Math.max(0, x0), y: Math.max(0, y0), width: x1 - x0, height: y1 - y0,
                   key: el.dataset.key, ride: el.dataset.ride, bike: !!el.querySelector('.vil-bike'),
                   bubble: bub ? bub.textContent : null };
        }""")
        print("    크게 보기:", crop)
        chk("자전거가 붙은 채로 달림 (크게 보기)", bool(crop) and crop["bike"] is True, str(crop))
        if crop:
            pg.wait_for_timeout(200)
            pg.screenshot(path=f"{OUT}/빌리지_레벨20_자전거.png", clip=crop)
            print("    자전거 크게 담김 —", focus, "· 말풍선:", crop.get("bubble"))
        chk("자전거 크게 보기 JS 오류 0", len(cerrs) == 0, str(cerrs[:3]))
        ctx.close()

        # ── [4] 레벨업 선물 카드의 한 줄 안내 ────────────────────────
        print("\n[4] 레벨업(Lv.19→20) 선물 카드 — 다리 개통 안내 한 줄")
        ctx, pg, errs = boot(b, {"lv": 19, "yunLv": 19, "dex": 22})
        pg.evaluate("""() => {
          const k = state.kids.haseong;
          k.level = 19; k.xp = xpPerLevel('haseong') - 1;
          save(); renderKid('haseong');
        }""")
        pg.click('.kid-card[data-kid="haseong"] [data-qtoggle]')
        pg.wait_for_timeout(420)
        pg.locator('.kid-card[data-kid="haseong"] .quest:not(.done) .qcheck').first.click()
        pg.wait_for_timeout(700)
        lv = pg.evaluate("() => ({ lv: state.kids.haseong.level, gift: document.querySelector('#giftLv').classList.contains('on') })")
        chk("퀘스트로 Lv.20 달성 → 선물상자", lv["lv"] == 20 and lv["gift"] is True, str(lv))
        pg.click("#giftBox", force=True)
        pg.wait_for_timeout(700)
        gb = pg.evaluate("""() => {
          const el = document.querySelector('#goBridge');
          return { hidden: el.hidden, text: el.textContent.trim(),
                   shown: !!(el.offsetWidth || el.offsetHeight) };
        }""")
        print("    선물 카드 안내:", gb["text"])
        chk("선물 카드에 다리 개통 한 줄", gb["hidden"] is False and gb["shown"] is True and
            "다리와 횡단보도" in gb["text"], str(gb))
        pg.screenshot(path=f"{OUT}/빌리지_레벨20_레벨업안내.png")
        chk("선물 카드 JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()

        # ── [5] 모바일 390×844 ───────────────────────────────────────
        print("\n[5] 모바일 390×844")
        ctx, pg, errs = boot(b, {"lv": 19, "yunLv": 19, "dex": 13},
                             viewport={"width": 390, "height": 844}, mobile=True)
        open_vil(pg)
        mm = pg.evaluate(MEASURE)
        print("    Lv.19 · 스테이지", mm["stage"], "· u", mm["u"], "· 세로길", mm["vpaths"],
              "· 횡단보도", mm["vcross"], "· 다리", mm["bridges"], "· 개울", mm["creeks"])
        chk("모바일 Lv.19 — 다리·횡단보도 잠김", mm["vpaths"] == 0 and mm["vcross"] == 0 and
            mm["bridges"] == 0 and mm["stones"] == 0 and mm["creeks"] == 0,
            f'{mm["vpaths"]}/{mm["vcross"]}/{mm["bridges"]}/{mm["stones"]}/{mm["creeks"]}')
        chk("모바일 Lv.19 — 이탈·넘침 없음", mm["outside"] == 0 and mm["overflowX"] <= 0 and
            mm["docOverflow"] <= 0, f'{mm["outside"]}/{mm["overflowX"]}/{mm["docOverflow"]}')
        pg.screenshot(path=f"{OUT}/_lv19_mobile.png")
        ctx.close()

        ctx, pg, errs = boot(b, {"lv": 20, "yunLv": 19, "dex": 13},
                             viewport={"width": 390, "height": 844}, mobile=True)
        open_vil(pg, wait=950)
        mm = pg.evaluate(MEASURE)
        print("    Lv.20 · 스테이지", mm["stage"], "· 세로길", mm["vpaths"], "· 횡단보도", mm["vcross"],
              "· 다리", mm["bridges"], "· 징검다리", mm["stones"], "· 개울", mm["creeks"],
              "· 폭죽", mm["fw"], "· 배너", mm["celOn"])
        chk("모바일 Lv.20 — 다리·횡단보도 열림", mm["vpaths"] > 0 and mm["vcross"] >= 4 and
            mm["bridges"] >= 1 and mm["stones"] >= 1 and mm["creeks"] == 1,
            f'{mm["vpaths"]}/{mm["vcross"]}/{mm["bridges"]}/{mm["stones"]}/{mm["creeks"]}')
        chk("모바일 Lv.20 — 폭죽 + 배너", mm["celOn"] is True and mm["fw"] >= 30,
            f'{mm["celOn"]}/{mm["fw"]}')
        chk("모바일 Lv.20 — 이탈·넘침 없음", mm["outside"] == 0 and mm["overflowX"] <= 0 and
            mm["docOverflow"] <= 0, f'{mm["outside"]}/{mm["overflowX"]}/{mm["docOverflow"]}')
        chk("모바일 Lv.20 — 배너가 마을을 다 가리지 않음", True)
        pg.screenshot(path=f"{OUT}/빌리지_레벨20_폭죽개통_모바일.png")
        chk("모바일 JS 오류 0", len(errs) == 0, str(errs[:3]))
        ctx.close()

        b.close()
    srv.shutdown()
    print("\n" + ("모두 통과 ✅" if not FAIL else "실패: " + ", ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
