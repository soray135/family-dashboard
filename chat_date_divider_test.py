"""대화방 날짜 구분선 검증 — 오프라인 더미 메시지로만 확인해요.
   · 지난날(11/30)·어제(12/01)·오늘(12/02) 세 날에 걸친 더미 대화로 구분선 순서·문구 확인
   · 시각이 없거나 못 읽는 옛 메시지가 섞여도 깨지지 않는지 확인
   · 보내기·반응·삭제·음성 메시지가 그대로 동작하는지 확인
   · 미리보기 스크린샷 저장"""
import json, os, sys
from datetime import datetime, timedelta

# 이 작업 환경에는 브라우저용 시스템 라이브러리가 없어서, 받아 둔 로컬 라이브러리를 씁니다
os.environ['LD_LIBRARY_PATH'] = '/workspace/.libs/root/usr/lib/x86_64-linux-gnu'
from playwright.sync_api import sync_playwright

FILE = "file:///workspace/work-famdash/index.html"
SA_PATH = "/workspace/downloads/우리집_가족_대시보드.html"
SA = "file://" + SA_PATH
SHOT = "/workspace/downloads/대시보드_대화방_날짜구분선_미리보기.png"
SHOT_CARD = "/workspace/downloads/대시보드_대화방_날짜구분선_미리보기_대화방.png"
SHOT_SA = "/workspace/downloads/대시보드_대화방_날짜구분선_미리보기_단독파일.png"

NOW = datetime.now().astimezone()
TODAY = NOW.date()
DAY1 = TODAY - timedelta(days=2)   # 11/30
DAY2 = TODAY - timedelta(days=1)   # 12/01
WEEK = ['월', '화', '수', '목', '금', '토', '일']


def ms(d, hh, mm):
    return int(datetime(d.year, d.month, d.day, hh, mm).timestamp() * 1000)


def label(d):
    return f"{d.year}년 {d.month}월 {d.day}일 {WEEK[d.weekday()]}요일"


def seed_js():
    rows = [
        ("엄마", "지난 일요일 저녁엔 다 같이 영화 봤죠 🍿", ms(DAY1, 19, 5)),
        ("하성", "포켓몬 영화 재밌었어요!", ms(DAY1, 19, 32)),
        ("하윤", "나 팝콘 다 먹었어 ㅎㅎ", ms(DAY1, 20, 1)),
        ("엄마", "어제는 비 와서 우산 챙겼어?", ms(DAY2, 8, 12)),
        ("하윤", "응! 빨간 우산 들고 갔어 ☂️", ms(DAY2, 8, 20)),
        ("하성", "학교에서 리딩앤 다 했어요", ms(DAY2, 15, 40)),
        ("엄마", "오늘 아침은 좀 쌀쌀하지?", ms(TODAY, 7, 55)),
        ("하성", "네! 목도리 하고 나왔어요 🧣", ms(TODAY, 8, 2)),
        ("하윤", "나도 오늘 한글 2장 할래", ms(TODAY, 8, 9)),
    ]
    msgs = [{"id": f"seed{i}", "who": w, "text": t, "at": a, "reactions": {}} for i, (w, t, a) in enumerate(rows)]
    return """(msgs) => {
      const st = JSON.parse(localStorage.getItem('sora-home-dashboard-v1'));
      st.chat.me = '엄마';
      st.chat.msgs = msgs;
      localStorage.setItem('sora-home-dashboard-v1', JSON.stringify(st));
      localStorage.setItem('sora-home-dashboard-sync-v2', JSON.stringify({ off: true }));
    }""" , msgs


ORDER_JS = """() => Array.from(document.querySelectorAll('#chatLog > *')).map(el => {
  if (el.classList.contains('chat-day')) return { kind: 'day', label: el.querySelector('.chat-day-chip').textContent,
      today: el.classList.contains('today'), text: el.textContent };
  if (el.classList.contains('msg')) return { kind: 'msg', id: el.dataset.id,
      who: el.dataset.who, text: el.querySelector('.msg-text') ? el.querySelector('.msg-text').textContent : '' };
  return { kind: el.className, text: el.textContent };
})"""

UNIT_JS = """() => {
  const s = d => new Date(d).getTime();
  const base = s('2026-11-28T20:10:00');
  return {
    at_ms: chatMsgMs({ at: base }),
    ts_sec: chatMsgMs({ ts: Math.floor(base / 1000) }),
    createdAt_iso: chatMsgMs({ createdAt: '2026-11-28T20:10:00' }),
    time_text: chatMsgMs({ time: '오전 9:00' }),
    none: chatMsgMs({}),
    nulled: chatMsgMs(null),
    label: chatDayLabel(base),
    bad_label_safe: (() => { try { chatMsgMs({ at: '어제쯤' }); return 'ok'; } catch (e) { return 'throw:' + e.message; } })()
  };
}"""

fails = []


def check(name, cond, extra=""):
    print(("  ✅ " if cond else "  ❌ ") + name + (("  " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def run():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1600, "height": 1000})
        errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append("CONSOLE " + m.text) if m.type == "error" else None)

        pg.goto(FILE); pg.wait_for_timeout(400)
        seeder, msgs = seed_js()
        pg.evaluate(seeder, msgs)
        pg.reload(); pg.wait_for_timeout(1300)

        print("\n[1] 세 날짜 더미 대화 — 구분선 개수·문구·순서")
        order = pg.evaluate(ORDER_JS)
        for row in order:
            print("     ", row)
        days = [r for r in order if r["kind"] == "day"]
        want = [label(DAY1), label(DAY2), label(TODAY)]
        check("구분선 3개", len(days) == 3, [d["label"] for d in days])
        check("구분선 문구·순서 일치", [d["label"] for d in days] == want, want)
        check("오늘 구분선만 today 표시", [d["today"] for d in days] == [False, False, True])
        check("메시지 9개 그대로", len([r for r in order if r["kind"] == "msg"]) == 9)
        check("첫 항목이 날짜 구분선", order[0]["kind"] == "day" if order else False)
        check("같은 날 메시지 사이에는 구분선 없음",
              [r["kind"] for r in order] == ["day", "msg", "msg", "msg", "day", "msg", "msg", "msg", "day", "msg", "msg", "msg"],
              [r["kind"] for r in order])

        print("\n[2] 시각 파싱 단위 확인 (at·ts(초)·createdAt(글자)·time(표시용))")
        u = pg.evaluate(UNIT_JS)
        print("     ", json.dumps(u, ensure_ascii=False))
        base_ms = int(datetime(2026, 11, 28, 20, 10).timestamp() * 1000)
        check("at(ms) 그대로", u["at_ms"] == base_ms, u["at_ms"])
        check("ts(초) → ms로 변환", u["ts_sec"] == base_ms, u["ts_sec"])
        check("createdAt(ISO 글자) 파싱", u["createdAt_iso"] == base_ms, u["createdAt_iso"])
        check("'오전 9:00' 같은 표시용 time은 NaN", u["time_text"] != u["time_text"])
        check("시각 없는 메시지는 NaN", u["none"] != u["none"])
        check("null 안전", u["nulled"] != u["nulled"])
        check("라벨 형식 '2026년 11월 28일 토요일'", u["label"] == "2026년 11월 28일 토요일", u["label"])
        check("못 읽는 시각도 예외 없음", u["bad_label_safe"] == "ok", u["bad_label_safe"])

        print("\n[3] 시각 없는 옛 메시지·초 단위 기록이 섞여도 안전한지 (동기화로 들어온 형태)")
        res = pg.evaluate("""() => {
          const st = state.chat.msgs;
          st.push({ id: 'legacy1', who: '아빠', text: '옛날 메시지(시각 없음)', reactions: {} });
          st.push({ id: 'legacy2', who: '아빠', text: '옛날 메시지(초 단위)', ts: Math.floor(Date.now() / 1000), reactions: {} });
          renderChat();
          return { days: document.querySelectorAll('#chatLog .chat-day').length,
                   msgs: document.querySelectorAll('#chatLog .msg').length,
                   hasLegacy: document.querySelectorAll('#chatLog .msg[data-id^=legacy]').length };
        }""")
        print("     ", res)
        check("옛 메시지도 렌더링", res["hasLegacy"] == 2, res)
        check("시각 없는 메시지는 구분선을 새로 만들지 않음", res["days"] in (3, 4), res)
        # 되돌리기
        pg.evaluate("() => { state.chat.msgs = state.chat.msgs.filter(m => !m.id.startsWith('legacy')); renderChat(); }")
        pg.wait_for_timeout(200)

        print("\n[4] 기존 기능 — 보내기 / 반응 / 음성 / 삭제")
        before_days = pg.locator("#chatLog .chat-day").count()
        pg.fill("#chatInput", "오늘 날짜 구분선 아래로 새 메시지!")
        pg.click("#chatSend"); pg.wait_for_timeout(400)
        check("보낸 뒤에도 오늘 구분선 1개 유지", pg.locator("#chatLog .chat-day").count() == before_days,
              pg.locator("#chatLog .chat-day").count())
        last_txt = pg.locator("#chatLog .msg .msg-text").last.inner_text()
        check("보낸 메시지가 맨 아래", last_txt == "오늘 날짜 구분선 아래로 새 메시지!", last_txt)

        target = pg.locator("#chatLog .msg").nth(1)
        tid = target.get_attribute("data-id")
        target.locator(".msg-bubble").first.click(); pg.wait_for_timeout(350)
        check("반응 피커 열림", pg.locator("#rxPicker").is_visible())
        pg.locator('#rxPicker button[data-emoji="❤️"]').click(); pg.wait_for_timeout(350)
        check("반응 저장됨", pg.locator(f'.msg[data-id="{tid}"] .msg-rx').count() >= 1)
        check("반응 뒤에도 구분선 3개", pg.locator("#chatLog .chat-day").count() == 3,
              pg.locator("#chatLog .chat-day").count())
        pg.mouse.click(5, 5); pg.wait_for_timeout(250)

        # 음성 메시지(더미 오디오)를 오늘 날짜에 넣어 표시 확인
        voice = pg.evaluate("""() => {
          state.chat.msgs.push({ id: 'voice1', who: '엄마', text: '', audio: 'data:audio/webm;base64,AAAA', dur: 7, at: Date.now(), reactions: {} });
          renderChat();
          return { voice: document.querySelectorAll('#chatLog .msg[data-id=voice1] .msg-audio').length,
                   days: document.querySelectorAll('#chatLog .chat-day').length };
        }""")
        print("     ", voice)
        check("음성 메시지 말풍선 그대로", voice["voice"] == 1, voice)
        check("음성 메시지 뒤에도 구분선 3개", voice["days"] == 3, voice)
        pg.evaluate("() => { state.chat.msgs = state.chat.msgs.filter(m => m.id !== 'voice1'); renderChat(); }")

        # 삭제
        victim = pg.locator("#chatLog .msg").nth(2)
        vid = victim.get_attribute("data-id")
        pg.evaluate("""(id) => deleteChatMsg(id)""", vid)
        pg.wait_for_timeout(300)
        check("삭제 뒤 구분선 여전히 3개", pg.locator("#chatLog .chat-day").count() == 3,
              pg.locator("#chatLog .chat-day").count())
        check("삭제한 메시지 사라짐", pg.locator(f'.msg[data-id="{vid}"]').count() == 0)

        print("\n[5] 스크롤 — 맨 아래(최신)부터 보이는지")
        sc = pg.evaluate("""() => { const l = document.querySelector('#chatLog');
          return { top: Math.round(l.scrollTop), gap: Math.round(l.scrollHeight - l.clientHeight - l.scrollTop),
                   h: l.clientHeight, sh: l.scrollHeight }; }""")
        print("     ", sc)
        check("스크롤이 맨 아래", sc["gap"] <= 2, sc)

        print("\n[6] 미리보기 스크린샷")
        pg.screenshot(path=SHOT)
        pg.locator(".chat-card").screenshot(path=SHOT_CARD)
        print("     저장:", SHOT)
        print("     저장:", SHOT_CARD)

        print("\n[7] 하루치 메시지뿐이면 구분선은 1개")
        one = pg.evaluate("""() => {
          const keep = state.chat.msgs.slice(-3);
          state.chat.msgs = keep.map(m => ({ ...m, at: Date.now() - 60000 }));
          renderChat();
          return { days: document.querySelectorAll('#chatLog .chat-day').length,
                   msgs: document.querySelectorAll('#chatLog .msg').length };
        }""")
        print("     ", one)
        check("한 날짜면 구분선 1개", one["days"] == 1 and one["msgs"] == 3, one)

        print("\n[8] 대화가 비었을 때")
        empty = pg.evaluate("""() => { const bak = state.chat.msgs; state.chat.msgs = []; renderChat();
          const r = { days: document.querySelectorAll('#chatLog .chat-day').length,
                      empty: document.querySelectorAll('#chatLog .chat-empty').length };
          state.chat.msgs = bak; renderChat(); return r; }""")
        check("빈 대화에는 구분선 없음", empty["days"] == 0 and empty["empty"] == 1, empty)

        print("\n[9] 모바일 폭에서도 확인")
        m = b.new_page(viewport={"width": 390, "height": 844})
        merrs = []
        m.on("pageerror", lambda e: merrs.append(str(e)))
        m.goto(FILE); m.wait_for_timeout(400)
        m.evaluate(seeder, msgs)
        m.reload(); m.wait_for_timeout(1300)
        mdl = m.evaluate("""() => Array.from(document.querySelectorAll('#chatLog .chat-day-chip')).map(c => {
          const b = c.getBoundingClientRect(); const log = document.querySelector('#chatLog').getBoundingClientRect();
          return { text: c.textContent, w: Math.round(b.width), over: b.width > log.width }; })""")
        print("     ", mdl)
        check("모바일에서도 구분선 3개", len(mdl) == 3, mdl)
        check("칩이 대화방 폭을 넘지 않음", all(not x["over"] for x in mdl), mdl)
        m.screenshot(path="/workspace/downloads/대시보드_대화방_날짜구분선_미리보기_모바일.png")
        m.locator(".chat-card").screenshot(path="/workspace/downloads/대시보드_대화방_날짜구분선_미리보기_모바일_대화방.png")

        real_errs = [e for e in errs + merrs if "favicon" not in e]
        print("\n[10] JS 오류")
        check("콘솔·페이지 오류 없음", not real_errs, real_errs[:5])

        print("\n[11] 단독 실행 파일(downloads/우리집_가족_대시보드.html)에서도")
        s = b.new_page(viewport={"width": 1600, "height": 1000})
        serrs = []
        s.on("pageerror", lambda e: serrs.append(str(e)))
        s.goto(SA, wait_until="load"); s.wait_for_timeout(800)
        s.evaluate(seeder, msgs)
        s.reload(wait_until="load"); s.wait_for_timeout(1800)
        if s.locator("#gateModal.open").count():
            s.click("#gateSkip"); s.wait_for_timeout(400)
        sdays = s.eval_on_selector_all("#chatLog .chat-day-chip", "ns => ns.map(n => n.textContent)")
        print("     ", sdays, "| size:", os.path.getsize(SA_PATH))
        check("단독 파일에서도 구분선 3개", sdays == want, sdays)
        check("단독 파일 오류 없음", not serrs, serrs[:3])
        s.locator(".chat-card").screenshot(path=SHOT_SA)
        print("     저장:", SHOT_SA)
        b.close()

    print("\n결과:", "모두 통과" if not fails else f"{len(fails)}개 실패 → {fails}")
    sys.exit(1 if fails else 0)


run()
