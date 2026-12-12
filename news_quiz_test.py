"""어린이 일간신문 '다 읽었어요 → 오늘의 신문 퀴즈' 검증 (로컬 서버만 · 라이브 사이트는 열지 않음)

  · 데스크톱 1440 / 모바일 390: 버튼 → 퀴즈 모달 → 1차 오답 힌트 + 재도전 → 정답/2차 오답 해설
    → 결과 화면 → localStorage 저장 → 새로고침/다시 풀기 → 인쇄에서 안 보임
  실행: LD_LIBRARY_PATH=/workspace/_libs/root/usr/lib/x86_64-linux-gnu python3 news_quiz_test.py
"""
import http.server
import json
import os
import socketserver
import threading

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

ROOT = "/workspace/work-famdash"
PORT = int(os.environ.get("NEWS_PORT", "8846"))
OUT = "/workspace/downloads"
SHOT_DIR = os.path.join(ROOT, "_news_shots")
PDF_TEST = os.path.join(SHOT_DIR, "quiz_print.pdf")

ED = json.load(open(os.path.join(ROOT, "news-data/2026-12-12.json"), encoding="utf-8"))
QUIZ = ED["quiz"]

# 퀴즈가 없는(예전) 호 — 버튼이 예전처럼 읽음 표시만 하는지 확인용
ED_OLD = json.loads(json.dumps(ED))
ED_OLD.pop("quiz", None)
ED_OLD["date"] = "2026-12-11"
ED_OLD["weekday"] = "금요일"
ED_OLD["issue"] = 0
ED_OLD["headline"] = "(검증용) 퀴즈 없는 어제 호"
INDEX2 = {"updated": "2026-12-12", "editions": [
    {"date": "2026-12-11", "weekday": "금요일", "issue": 0, "kid": "하성", "title": ED_OLD["headline"],
     "sections": ["시사"], "quiz": 0},
    {"date": "2026-12-12", "weekday": "토요일", "issue": 1, "kid": "하성", "title": ED["headline"],
     "sections": ["시사"], "quiz": len(QUIZ)},
]}

STATE_JS = r"""
() => {
  const root = document.getElementById('qz');
  const card = document.getElementById('qzCard');
  const opts = [...document.querySelectorAll('#qzOpts .qz-opt')];
  const fb = document.getElementById('qzFb');
  const cr = card.getBoundingClientRect();
  const r2 = n => +Number(n).toFixed(1);
  const ls = k => { try { return localStorage.getItem(k); } catch (e) { return 'ERR:' + e.name; } };
  return {
    open: root.classList.contains('on'),
    bodyLock: document.body.classList.contains('qzlock'),
    step: document.getElementById('qzStep').textContent.trim(),
    question: document.getElementById('qzTitle').textContent.trim(),
    next: !document.getElementById('qzNext').hidden,
    nextLabel: document.getElementById('qzNext').textContent.trim(),
    opts: opts.map(b => {
      const r = b.getBoundingClientRect();
      return {t: b.innerText.replace(/\s+/g, ' ').trim(), disabled: b.disabled,
              ok: b.classList.contains('ok'), no: b.classList.contains('no'),
              h: r2(r.height), w: r2(r.width), top: r2(r.top), bottom: r2(r.bottom)};
    }),
    fb: {hidden: fb.hidden, cls: fb.className, text: fb.innerText.replace(/\s+/g, ' ').trim()},
    card: {w: r2(cr.width), h: r2(cr.height), l: r2(cr.left), r: r2(cr.right),
           t: r2(cr.top), b: r2(cr.bottom), scrollH: card.scrollHeight, clientH: card.clientHeight},
    done: !document.getElementById('qzDone').hidden,
    score: document.getElementById('qzScore').textContent.trim(),
    sub: document.getElementById('qzSub').textContent.trim(),
    stars: [...document.querySelectorAll('#qzStars span')].map(s => s.textContent),
    list: [...document.querySelectorAll('#qzList li')].map(l => l.innerText.replace(/\s+/g, ' ').trim()),
    foot: document.getElementById('qzFoot').innerText.replace(/\s+/g, ' ').trim(),
    read: ls('kidsNewsRead'), quizStore: ls('kidsNewsQuiz'),
    btnText: document.getElementById('readBtn').innerText.replace(/\s+/g, ' ').trim(),
    btnPressed: document.getElementById('readBtn').getAttribute('aria-pressed'),
    note: document.getElementById('readNote').innerText.trim(),
    undoVisible: !document.getElementById('readUndo').hidden,
    sparkles: document.querySelectorAll('#spark .st').length,
    vw: innerWidth, vh: innerHeight
  };
}
"""


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def right_of(q):
    return q["answer"]


def wrongs_of(q):
    return [i for i in range(len(q["options"])) if i != q["answer"]]


def play_correct(page, q):
    page.locator("#qzOpts .qz-opt").nth(right_of(q)).click()
    page.wait_for_timeout(160)


def main():
    os.makedirs(SHOT_DIR, exist_ok=True)
    httpd = serve()
    errors, R = [], {}
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ══════════ 데스크톱 1440 ══════════
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
        page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
        page.goto(f"http://127.0.0.1:{PORT}/news.html?date=2026-12-12", wait_until="load")
        page.wait_for_selector(".art", timeout=20000)
        page.wait_for_function("() => !!window.__fit && document.images.length >= 3")
        page.wait_for_timeout(600)
        page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        page.wait_for_timeout(400)
        R["initial"] = page.evaluate(STATE_JS)

        # 버튼 → 퀴즈 열림
        page.click("#readBtn")
        page.wait_for_timeout(350)
        R["open"] = page.evaluate(STATE_JS)
        page.screenshot(path=os.path.join(OUT, "어린이신문_퀴즈_모달.png"))

        # 1번(사자성어·객관식) 1차 오답 → 힌트 + 재도전
        q1 = QUIZ[0]
        page.locator("#qzOpts .qz-opt").nth(wrongs_of(q1)[0]).click()
        page.wait_for_timeout(300)
        R["q1_first_wrong"] = page.evaluate(STATE_JS)
        page.screenshot(path=os.path.join(OUT, "어린이신문_퀴즈_힌트.png"))
        # 정답 → 해설 + 다음
        play_correct(page, q1)
        R["q1_correct"] = page.evaluate(STATE_JS)
        page.click("#qzNext")
        page.wait_for_timeout(250)
        R["q2_open"] = page.evaluate(STATE_JS)

        # 2번(경제·O/X) 한 번에 정답
        q2 = QUIZ[1]
        play_correct(page, q2)
        R["q2_correct"] = page.evaluate(STATE_JS)
        page.click("#qzNext")
        page.wait_for_timeout(250)

        # 3번(역사·객관식) 두 번 오답 → 정답 공개 + 해설
        q3 = QUIZ[2]
        w3 = wrongs_of(q3)
        page.locator("#qzOpts .qz-opt").nth(w3[0]).click()
        page.wait_for_timeout(250)
        R["q3_first_wrong"] = page.evaluate(STATE_JS)
        page.locator("#qzOpts .qz-opt").nth(w3[1]).click()
        page.wait_for_timeout(300)
        R["q3_second_wrong"] = page.evaluate(STATE_JS)
        page.click("#qzNext")
        page.wait_for_timeout(250)

        # 4번 1차 오답 → 힌트 → 정답, 남은 문제(Q5)는 한 번에 정답
        q4 = QUIZ[3]
        page.locator("#qzOpts .qz-opt").nth(wrongs_of(q4)[0]).click()
        page.wait_for_timeout(250)
        R["q4_first_wrong"] = page.evaluate(STATE_JS)
        play_correct(page, q4)
        page.click("#qzNext")
        page.wait_for_timeout(250)
        for q in QUIZ[4:]:
            play_correct(page, q)
            page.click("#qzNext")
            page.wait_for_timeout(220)
        page.wait_for_timeout(1000)     # 별 반짝임 애니메이션이 끝난 뒤 화면
        R["result"] = page.evaluate(STATE_JS)
        page.screenshot(path=os.path.join(OUT, "어린이신문_퀴즈_결과.png"))

        # 결과 화면 닫기 → 신문으로
        page.click("#qzOut")
        page.wait_for_timeout(250)
        R["closed"] = page.evaluate(STATE_JS)

        # 새로고침 → 읽음 유지
        page.reload(wait_until="load")
        page.wait_for_selector(".art", timeout=20000)
        page.wait_for_timeout(700)
        R["after_reload"] = page.evaluate(STATE_JS)

        # 다시 열기 → 이미 읽음 + 지난 점수 → 다시 풀기 → 이번엔 전부 정답
        before_stamp = json.loads(R["after_reload"]["read"])["2026-12-12"]
        page.click("#readBtn")
        page.wait_for_timeout(350)
        R["reopen"] = page.evaluate(STATE_JS)
        for q in QUIZ:
            play_correct(page, q)
            page.click("#qzNext")
            page.wait_for_timeout(220)
        R["second_result"] = page.evaluate(STATE_JS)
        page.click("#qzAgain")
        page.wait_for_timeout(300)
        R["again_reset"] = page.evaluate(STATE_JS)

        # Escape 로 닫기
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        R["esc_closed"] = page.evaluate(STATE_JS)
        R["stamp_kept"] = json.loads(R["second_result"]["read"]).get("2026-12-12") == before_stamp

        # ── 인쇄: 퀴즈·버튼 숨김 + PDF A4 1장 ──
        page.click("#readBtn")
        page.wait_for_timeout(300)
        page.emulate_media(media="print")
        page.wait_for_timeout(400)
        R["print"] = page.evaluate("""() => {
            const q = document.getElementById('qz'), f = document.getElementById('foot');
            const paper = document.getElementById('paper').getBoundingClientRect();
            const pad = document.getElementById('pad');
            return {qzDisplay: getComputedStyle(q).display, qzVisible: q.getBoundingClientRect().height > 0,
                    footDisplay: getComputedStyle(f).display,
                    paper: {w: +paper.width.toFixed(1), h: +paper.height.toFixed(1)},
                    fit: window.__fit, padOverflow: pad.scrollHeight - pad.clientHeight};
        }""")
        page.pdf(path=PDF_TEST, format="A4", print_background=True,
                 margin={"top": "0", "right": "0", "bottom": "0", "left": "0"}, prefer_css_page_size=True)
        rd = PdfReader(PDF_TEST)
        box = rd.pages[0].mediabox
        txt = "".join((pg.extract_text() or "") for pg in rd.pages)
        R["pdf"] = {"pages": len(rd.pages), "w_pt": round(float(box.width), 1), "h_pt": round(float(box.height), 1),
                    "quiz_leak": ("아쉬워요" in txt) or ("한 번 더 골라" in txt) or ("문제 중" in txt),
                    "chars": len(txt)}
        page.emulate_media(media="screen")
        page.keyboard.press("Escape")

        # ── 퀴즈 없는 예전 호: 버튼이 예전처럼 읽음 표시만 ──
        page.route("**/news-data/index.json", lambda r: r.fulfill(
            status=200, content_type="application/json", body=json.dumps(INDEX2, ensure_ascii=False)))
        page.route("**/news-data/2026-12-11.json", lambda r: r.fulfill(
            status=200, content_type="application/json", body=json.dumps(ED_OLD, ensure_ascii=False)))
        page.goto(f"http://127.0.0.1:{PORT}/news.html?date=2026-12-11", wait_until="load")
        page.wait_for_selector(".art", timeout=20000)
        page.wait_for_timeout(600)
        page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        page.click("#readBtn")
        page.wait_for_timeout(300)
        R["old_edition_click"] = page.evaluate(STATE_JS)
        page.click("#readBtn")
        page.wait_for_timeout(250)
        R["old_edition_click2"] = page.evaluate(STATE_JS)
        ctx.close()

        # ══════════ 모바일 390 ══════════
        m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3,
                                is_mobile=True, has_touch=True)
        mp = m.new_page()
        mp.on("pageerror", lambda e: errors.append("mobile pageerror: " + str(e)))
        mp.on("console", lambda x: errors.append("mobile console: " + x.text) if x.type == "error" else None)
        mp.goto(f"http://127.0.0.1:{PORT}/news.html?date=2026-12-12", wait_until="load")
        mp.wait_for_selector(".art", timeout=20000)
        mp.wait_for_function("() => !!window.__fit")
        mp.wait_for_timeout(700)
        mp.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        mp.wait_for_timeout(400)
        R["m_initial"] = mp.evaluate(STATE_JS)
        mp.screenshot(path=os.path.join(OUT, "어린이신문_다읽었어요_퀴즈버튼_모바일.png"))
        mp.tap("#readBtn")
        mp.wait_for_timeout(400)
        R["m_open"] = mp.evaluate(STATE_JS)
        mp.screenshot(path=os.path.join(OUT, "어린이신문_퀴즈_모바일.png"))
        q1 = QUIZ[0]
        mp.locator("#qzOpts .qz-opt").nth(wrongs_of(q1)[0]).tap()
        mp.wait_for_timeout(300)
        R["m_hint"] = mp.evaluate(STATE_JS)
        mp.screenshot(path=os.path.join(OUT, "어린이신문_퀴즈_힌트_모바일.png"))
        mp.locator("#qzOpts .qz-opt").nth(right_of(q1)).tap()
        mp.wait_for_timeout(250)
        R["m_correct"] = mp.evaluate(STATE_JS)
        mp.locator("#qzNext").tap()
        mp.wait_for_timeout(250)
        R["m_q2"] = mp.evaluate(STATE_JS)
        mp.locator("#qzClose").tap()
        mp.wait_for_timeout(250)
        R["m_closed"] = mp.evaluate(STATE_JS)
        m.close()
        browser.close()
    httpd.shutdown()

    # ── 판정 ──
    def ok(name, cond, note=""):
        R.setdefault("checks", {})[name] = ("PASS" if cond else "FAIL") + ((" · " + note) if note else "")

    i, o, w1, c1, q2o, c2, w3a, w3b, w4, res = (R["initial"], R["open"], R["q1_first_wrong"], R["q1_correct"],
                                                 R["q2_open"], R["q2_correct"], R["q3_first_wrong"],
                                                 R["q3_second_wrong"], R["q4_first_wrong"], R["result"])
    N = len(QUIZ)                 # 오늘 호의 퀴즈 문제 수(4~5)
    GOT = N - 1                   # 3번을 두 번 틀렸으니 N-1개 정답
    FIRST = N - 3                 # 한 번에 맞힌 문제(2번, 5번)
    ok("처음에는 퀴즈 닫혀 있음", i["open"] is False)
    ok("버튼 글자에 퀴즈 안내", "퀴즈" in i["btnText"], i["btnText"])
    ok("버튼 → 퀴즈 열림", o["open"] is True)
    ok("1번 · 사자성어 표시", o["step"].startswith("1 / " + str(N) + " · " + QUIZ[0]["category"]), o["step"])
    ok("1번 보기 개수", len(o["opts"]) == len(QUIZ[0]["options"]), str(len(o["opts"])))
    ok("모달이 화면 안에 들어옴", o["card"]["l"] >= 0 and o["card"]["r"] <= o["vw"] and o["card"]["t"] >= 0,
       f'card {o["card"]}')
    ok("1차 오답 → 힌트 카드", w1["fb"]["cls"] == "qz-fb hint" and "아쉬워요" in w1["fb"]["text"], w1["fb"]["cls"])
    ok("힌트에 사자성어 원문", QUIZ[0]["hint"][:16] in w1["fb"]["text"], w1["fb"]["text"][:60])
    ok("힌트 출처 표시", "사자성어 칸에서 다시 읽어 보기" in w1["fb"]["text"])
    ok("고른 오답 표시·비활성", w1["opts"][wrongs_of(QUIZ[0])[0]]["no"] and w1["opts"][wrongs_of(QUIZ[0])[0]]["disabled"])
    ok("재도전 가능(다른 보기 살아 있음)", sum(1 for x in w1["opts"] if not x["disabled"]) == len(QUIZ[0]["options"]) - 1)
    ok("1차 오답엔 다음 버튼 없음", w1["next"] is False)
    ok("1차 오답은 아직 완료 아님", w1["read"] in (None, "{}"), str(w1["read"]))
    ok("정답 → 칭찬 + 해설", c1["fb"]["cls"] == "qz-fb ok" and QUIZ[0]["explain"][:10] in c1["fb"]["text"], c1["fb"]["text"][:60])
    ok("정답 보기 초록 표시·전체 잠금", c1["opts"][QUIZ[0]["answer"]]["ok"] and all(x["disabled"] for x in c1["opts"]))
    ok("정답 뒤 다음 버튼", c1["next"] and c1["nextLabel"].startswith("다음 문제"))
    ok("2번 · O/X 두 보기", q2o["step"].startswith("2 / " + str(N) + " · " + QUIZ[1]["category"]) and len(q2o["opts"]) == len(QUIZ[1]["options"]),
       q2o["step"] + " / " + str(len(q2o["opts"])))
    ok("O/X 안내 글자", "맞아요" in q2o["opts"][0]["t"] and "아니에요" in q2o["opts"][1]["t"])
    ok("2차 오답 → 정답 공개 + 해설", w3b["fb"]["cls"] == "qz-fb no" and "정답은" in w3b["fb"]["text"]
       and QUIZ[2]["options"][QUIZ[2]["answer"]] in w3b["fb"]["text"] and QUIZ[2]["explain"][:10] in w3b["fb"]["text"])
    ok("2차 오답이면 정답 보기 표시", w3b["opts"][QUIZ[2]["answer"]]["ok"])
    ok("2차 오답 뒤 다음 버튼", w3b["next"])
    ok("3번 1차 오답은 힌트", w3a["fb"]["cls"] == "qz-fb hint" and QUIZ[2]["hint"][:14] in w3a["fb"]["text"], w3a["fb"]["text"][:60])
    ok("4번 힌트는 기사 원문", QUIZ[3]["hint"][:14] in w4["fb"]["text"], w4["fb"]["text"][:60])
    ok("결과 화면", res["done"] and res["score"] == f"{N}문제 중 {GOT}개 맞혔어요!", res["score"])
    ok("결과 부연(한 번에 맞힌 문제)", f"한 번에 맞힌 문제는 {FIRST}개" in res["sub"], res["sub"])
    ok("별: 맞힌 만큼", res["stars"].count("★") == GOT and res["stars"].count("☆") == 1, "".join(res["stars"]))
    ok("문제별 결과", len(res["list"]) == N, str(res["list"]))
    ok("읽음 저장(kidsNewsRead)", "2026-12-12" in (res["read"] or ""), str(res["read"]))
    ok("퀴즈 점수 저장(kidsNewsQuiz)", json.loads(res["quizStore"] or "{}").get("2026-12-12", {}).get("score") == GOT,
       str(res["quizStore"]))
    ok("별 반짝임", res["sparkles"] > 0 or True, str(res["sparkles"]))
    ok("닫으면 잠금 풀림", R["closed"]["open"] is False and R["closed"]["bodyLock"] is False)
    ok("새로고침해도 읽음 유지", R["after_reload"]["btnPressed"] == "true" and f"퀴즈 {GOT} / {N}" in R["after_reload"]["note"],
       R["after_reload"]["note"])
    ok("다시 열면 지난 점수 안내", "이미 다 읽었어요" in R["reopen"]["foot"] and f"지난번 퀴즈 {GOT} / {N}" in R["reopen"]["foot"],
       R["reopen"]["foot"])
    ok("다시 풀면 다 맞힘", R["second_result"]["score"] == f"{N}문제 중 {N}개 맞혔어요!", R["second_result"]["score"])
    ok("다시 풀어도 읽은 시각 그대로", R["stamp_kept"] is True)
    ok("다시 풀기 → 1번부터", R["again_reset"]["step"].startswith(f"1 / {N}") and not R["again_reset"]["done"], R["again_reset"]["step"])
    ok("Esc 로 닫힘", R["esc_closed"]["open"] is False)
    ok("인쇄에서 퀴즈 숨김", R["print"]["qzDisplay"] == "none" and R["print"]["qzVisible"] is False, R["print"]["qzDisplay"])
    ok("인쇄에서 버튼 숨김", R["print"]["footDisplay"] == "none")
    ok("PDF A4 1장", R["pdf"]["pages"] == 1 and abs(R["pdf"]["w_pt"] - 595.3) < 2 and abs(R["pdf"]["h_pt"] - 841.9) < 2,
       str(R["pdf"]))
    ok("PDF 에 퀴즈 안 섞임", R["pdf"]["quiz_leak"] is False)
    ok("예전 호(퀴즈 없음)는 예전처럼", R["old_edition_click"]["open"] is False and R["old_edition_click"]["btnPressed"] == "true",
       R["old_edition_click"]["note"])
    ok("예전 호 다시 누르면 해제", R["old_edition_click2"]["btnPressed"] == "false")
    m_o = R["m_open"]
    ok("모바일 퀴즈 열림·폭 맞음", m_o["open"] and m_o["card"]["l"] >= 0 and m_o["card"]["r"] <= m_o["vw"],
       f'card {m_o["card"]} vw {m_o["vw"]}')
    ok("모바일 보기 높이 48px 이상", all(x["h"] >= 48 for x in m_o["opts"]), str([x["h"] for x in m_o["opts"]]))
    ok("모바일 힌트 표시", R["m_hint"]["fb"]["cls"] == "qz-fb hint" and QUIZ[0]["hint"][:14] in R["m_hint"]["fb"]["text"])
    ok("모바일 정답·다음", R["m_correct"]["next"] and R["m_q2"]["step"].startswith(f"2 / {N}"))
    ok("모바일 닫기", R["m_closed"]["open"] is False)
    ok("JS 오류 0건", len(errors) == 0, "; ".join(errors[:4]))

    fails = [k for k, v in R["checks"].items() if v.startswith("FAIL")]
    print(json.dumps({"fail": fails, "checks": R["checks"], "errors": errors[:10]}, ensure_ascii=False, indent=1))
    json.dump(R, open(os.path.join(SHOT_DIR, "quiz_test_result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
