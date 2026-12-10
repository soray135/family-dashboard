"""단독 실행 파일(downloads/우리집_가족_대시보드.html)에서도 빌리지 마을이 그대로 동작하는지 (로컬 파일·오프라인)."""
import sys
from playwright.sync_api import sync_playwright

FILE = "file:///workspace/downloads/우리집_가족_대시보드.html"
SEED = """
(() => {
  if (localStorage.getItem('vil-standalone-seed') === '2') return;
  localStorage.clear();
  localStorage.setItem('sora-home-dashboard-sync-v2', JSON.stringify({ off: true }));
  const mk = (n, pre) => Array.from({ length: n }, (_, i) => ({ id: pre + i, text: pre + ' 퀘스트 ' + (i + 1), xp: 10, done: false }));
  localStorage.setItem('sora-home-dashboard-v1', JSON.stringify({ v: 1, kids: {
    haseong: { name: '하성', tag: '9살', partner: 'charmander', level: 10, xp: 30,
      dexOpen: ['charmander','pichu','cinnamoroll','mymelody','squirtle','hellokitty','bulbasaur','pompompurin','eevee','pochacco','pikachu','kuromi','jigglypuff'],
      quests: mk(10, '하성') },
    hayun: { name: '하윤', tag: '7살', partner: 'pichu', level: 10, xp: 30, dexOpen: [], quests: mk(5, '하윤') } },
    events: {}, ddays: [], wishes: [], chat: { me: '엄마', msgs: [] } }));
  localStorage.setItem('vil-standalone-seed', '2');
})();
"""

fail = []


def chk(name, cond, extra=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"   {extra}"))
    if not cond:
        fail.append(name)


with sync_playwright() as p:
    b = p.chromium.launch()
    for W, H in [(1600, 1000), (390, 844)]:
        ctx = b.new_context(viewport={"width": W, "height": H}, is_mobile=(W < 500), has_touch=(W < 500))
        ctx.route("http*://**/*", lambda r: r.abort())
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(SEED)
        pg.goto(FILE)
        pg.wait_for_timeout(1400)
        pg.click('.kid-card[data-kid=haseong] .dex-btn')
        pg.wait_for_timeout(500)
        pg.click("#villageBtn")
        pg.wait_for_timeout(1200)
        out = pg.evaluate("""() => {
          const stage = document.querySelector('#vilStage');
          const sr = stage.getBoundingClientRect();
          const pets = [...document.querySelectorAll('.vil-pet')];
          return {
            open: document.querySelector('#villageModal').classList.contains('open'),
            pets: pets.length,
            houses: document.querySelectorAll('.vil-house').length,
            roads: document.querySelectorAll('.vil-road').length,
            lake: document.querySelectorAll('.vil-prop[data-kind=lake],.vil-prop[data-kind=pond]').length,
            plaza: document.querySelectorAll('.vil-plaza').length,
            fountain: document.querySelectorAll('.vil-prop[data-kind=fountain]').length,
            styles: new Set([...document.querySelectorAll('.vil-house')].map(e => e.dataset.style)).size,
            imgs: pets.filter(el => { const i = el.querySelector('img'); return i && i.src.startsWith('data:'); }).length,
            fb: pets.filter(el => el.querySelector('.art.fallback') || el.querySelector('.art-svg[style]')).length,
            empty: pets.filter(el => !el.querySelector('img') && !el.querySelector('.art-svg')).length,
            outside: pets.filter(el => { const r = el.getBoundingClientRect();
              return r.left < sr.left - 14 || r.right > sr.right + 14 || r.top < sr.top - 2 || r.bottom > sr.bottom + 2; }).length,
            stage: [Math.round(sr.width), Math.round(sr.height)],
            docOverflow: document.documentElement.scrollWidth - window.innerWidth,
            walk: document.querySelectorAll('.vil-pet.walking').length
          };
        }""")
        print("   ", W, "×", H, out["stage"], "친구", out["pets"], "집", out["houses"])
        chk(f"{W}×{H} 단독 파일: 빌리지 열림", out["open"])
        chk(f"{W}×{H} 단독 파일: 친구 13 · 집 13", out["pets"] == 13 and out["houses"] == 13, f'{out["pets"]}/{out["houses"]}')
        chk(f"{W}×{H} 단독 파일: 길·광장·분수대·연못", out["roads"] >= 2 and out["plaza"] >= 1 and out["fountain"] >= 1 and out["lake"] >= 1, f'{out["roads"]}/{out["plaza"]}/{out["fountain"]}/{out["lake"]}')
        chk(f"{W}×{H} 단독 파일: 집 스타일 6가지 이상", out["styles"] >= 6, str(out["styles"]))
        chk(f"{W}×{H} 단독 파일: 산리오 그림이 파일 안에 들어 있음", out["imgs"] >= 4, str(out["imgs"]))
        chk(f"{W}×{H} 단독 파일: 나머지는 그림 대신 이모지로 표시", out["empty"] == 0, str(out["empty"]))
        chk(f"{W}×{H} 단독 파일: 마을 밖 이탈 없음", out["outside"] == 0, str(out["outside"]))
        chk(f"{W}×{H} 단독 파일: 넘침 없음", out["docOverflow"] <= 0, str(out["docOverflow"]))
        chk(f"{W}×{H} 단독 파일: 걷고 있음", out["walk"] >= 1, str(out["walk"]))
        if W > 500:
            pg.screenshot(path="/workspace/downloads/빌리지_마을_단독파일.png")
        chk(f"{W}×{H} 단독 파일: 오류 없음", not errs, errs[:2])
        ctx.close()
    b.close()
print("실패:", len(fail))
sys.exit(1 if fail else 0)
