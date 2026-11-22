"""진도표 연도 범위 검증 — 실제 Firebase/실제 가족 방은 쓰지 않습니다.
127.0.0.1 에 가짜 Firebase REST 서버(더미 방 'testroom')를 띄워 확인합니다.
  · 이전 해 하한 2025년(그 아래로 안 내려감, ‹ 비활성)
  · 다음 해 상한 없음(계속 넘어감)
  · 연도별 데이터 분리·저장(localStorage + /rooms/{room}/progress)
  · 3개 탭(하성·하윤·한눈에 보기) 연도별 추가·집계
"""
import json
import threading
import functools
import http.server
import socketserver

from playwright.sync_api import sync_playwright

ROOT = "/workspace/work-famdash"
WEB = 8791
DB = 8792

STATE = {"room": {}, "puts": []}

SEED_PROGRESS = {
    "v": 1,
    "years": {
        "2026": {"kids": {
            "haseong": {
                "subjects": [{"id": "k1", "name": "국어", "tone": "rose"}, {"id": "k2", "name": "수학1", "tone": "indigo"}],
                "items": [{"id": "x1", "subject": "k1", "title": "2026 국어 과정", "start": 2, "end": 5, "status": "done"}],
            },
            "hayun": {
                "subjects": [{"id": "y1", "name": "한글", "tone": "rose"}],
                "items": [{"id": "z1", "subject": "y1", "title": "2026 한글 과정", "start": 1, "end": 3, "status": "doing"}],
            },
        }},
        "2025": {"kids": {
            "haseong": {
                "subjects": [{"id": "k1", "name": "국어", "tone": "rose"}],
                "items": [{"id": "p1", "subject": "k1", "title": "2025 국어 과정", "start": 1, "end": 4, "status": "done"}],
            },
            "hayun": {"subjects": [{"id": "y1", "name": "한글", "tone": "rose"}], "items": []},
        }},
    },
    "meta": {"updatedAt": 1000, "by": "other-device"},
}


class DbHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, PUT, PATCH, POST, OPTIONS")

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if "text/event-stream" in (self.headers.get("Accept") or ""):
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            try:
                payload = STATE["room"].get("progress") if path.endswith("/progress.json") else STATE["room"]
                self.wfile.write(('event: put\ndata: ' + json.dumps({"path": "/", "data": payload}) + '\n\n').encode())
                self.wfile.flush()
            except Exception:
                pass
            return
        if path == "/rooms/testroom.json":
            return self._json(200, STATE["room"])
        if path == "/rooms/testroom/progress.json":
            return self._json(200, STATE["room"].get("progress"))
        return self._json(200, None)

    def do_PUT(self):
        path = self.path.split("?")[0]
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            body = json.loads(raw or b"null")
        except Exception:
            body = None
        STATE["puts"].append({"path": path, "body": body})
        if path == "/rooms/testroom.json":
            STATE["room"] = body or {}
        elif path == "/rooms/testroom/progress.json":
            STATE["room"]["progress"] = body
        return self._json(200, body)

    def do_PATCH(self):
        return self.do_PUT()


def serve(port, handler):
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def label(pg):
    return pg.inner_text("#yearLabel").replace("\n", " ").strip()


def main():
    STATE["room"] = {"v": 1, "title": "우리가족 대시보드", "kids": {}, "meta": {"updatedAt": 5000},
                     "progress": json.loads(json.dumps(SEED_PROGRESS))}
    web = serve(WEB, functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT))
    db = serve(DB, DbHandler)
    cfg = json.dumps({"url": "http://127.0.0.1:%d" % DB, "room": "testroom"})
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append("pageerror:" + str(e)))
        pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
        pg.add_init_script("localStorage.setItem('sora-home-dashboard-sync-v2', %s);" % json.dumps(cfg))
        pg.goto("http://127.0.0.1:%d/progress.html" % WEB)
        pg.wait_for_timeout(1800)

        out["처음_연도"] = label(pg)
        out["처음_동기화"] = pg.inner_text("#syncText")
        out["처음_2026_과정"] = pg.eval_on_selector_all("#view-haseong .bar .bt", "ns=>ns.map(n=>n.textContent)")

        # ── 하한 2025 ──
        pg.click("#prevYear")
        pg.wait_for_timeout(400)
        out["이전한번_연도"] = label(pg)
        out["2025_과정"] = pg.eval_on_selector_all("#view-haseong .bar .bt", "ns=>ns.map(n=>n.textContent)")
        out["2025_이전버튼_비활성"] = pg.eval_on_selector("#prevYear", "e=>e.disabled")
        out["2025_이전버튼_aria"] = pg.eval_on_selector("#prevYear", "e=>e.getAttribute('aria-disabled')")
        pg.screenshot(path="/workspace/work-famdash/_yr_2025_header.png", clip={"x": 0, "y": 0, "width": 390, "height": 130})
        # 비활성 버튼을 억지로 눌러도 2025 그대로
        pg.click("#prevYear", force=True)
        pg.wait_for_timeout(300)
        out["2025_억지이전_연도"] = label(pg)
        # 저장된 activeYear 가 2025 아래여도 2025로 올려서 열림(직접 함수 호출 대신 저장값으로 확인)
        pg.evaluate("()=>{const s=JSON.parse(localStorage.getItem('sora-progress-v1')||'{}');s.activeYear=2020;localStorage.setItem('sora-progress-v1',JSON.stringify(s));}")
        pg.reload()
        pg.wait_for_timeout(1500)
        out["로컬2020으로_열기"] = label(pg)
        pg.evaluate("()=>{const s=JSON.parse(localStorage.getItem('sora-progress-v1')||'{}');s.activeYear=2025;localStorage.setItem('sora-progress-v1',JSON.stringify(s));}")
        pg.reload()
        pg.wait_for_timeout(1500)

        # ── 상한 없음: 계속 다음 해로 ──
        seen = [label(pg)]
        for _ in range(10):
            pg.click("#nextYear")
            pg.wait_for_timeout(90)
            seen.append(label(pg))
        out["연속10번_연도들"] = seen
        out["2035_최종연도"] = label(pg)
        out["2035_이전버튼_활성"] = pg.eval_on_selector("#prevYear", "e=>!e.disabled")
        pg.screenshot(path="/workspace/work-famdash/_yr_2035_header.png", clip={"x": 0, "y": 0, "width": 390, "height": 130})

        # 더 멀리도 계속 (2035 → 2040)
        for _ in range(5):
            pg.click("#nextYear")
            pg.wait_for_timeout(70)
        out["2040_연도"] = label(pg)

        # ── 연도 드롭다운 ──
        pg.click("#yearLabel")
        pg.wait_for_timeout(250)
        out["팝업_옵션"] = pg.eval_on_selector_all("#yearPop button", "ns=>ns.map(n=>n.textContent.trim())")
        out["팝업_보임"] = pg.eval_on_selector("#yearPop", "e=>!e.hidden")
        pop_btn = pg.query_selector('#yearPop button[data-year="2026"]')
        if pop_btn:
            pop_btn.click()
        pg.wait_for_timeout(400)
        out["팝업에서_2026_선택"] = label(pg)

        # ── 연도별 데이터 분리: 2027 하성 추가 ──
        pg.click("#nextYear")   # 2027
        pg.wait_for_timeout(300)
        out["2027_시작_과정"] = pg.eval_on_selector_all("#view-haseong .bar .bt", "ns=>ns.map(n=>n.textContent)")
        pg.locator("#view-haseong .srow").first.locator(".gcell[data-month='3']").click()
        pg.wait_for_selector("#itemModal.open")
        out["추가모달_제목"] = pg.inner_text("#itemTitle")
        pg.fill("#itemName", "2027 국어 과정")
        pg.click("#itemStatusSeg button[data-status=done]")
        pg.click("#itemSave")
        pg.wait_for_timeout(900)
        out["2027_하성_과정"] = pg.eval_on_selector_all("#view-haseong .bar .bt", "ns=>ns.map(n=>n.textContent)")
        out["2027_하성_달성률"] = pg.inner_text("#view-haseong .rate-pct")

        # 하윤 탭에서 2027 추가
        pg.click(".tab[data-tab=hayun]")
        pg.wait_for_timeout(300)
        pg.locator("#view-hayun .srow").first.locator(".gcell[data-month='6']").click()
        pg.wait_for_selector("#itemModal.open")
        pg.fill("#itemName", "2027 한글 과정")
        pg.click("#itemSave")
        pg.wait_for_timeout(900)
        out["2027_하윤_과정"] = pg.eval_on_selector_all("#view-hayun .bar .bt", "ns=>ns.map(n=>n.textContent)")

        # 한눈에 보기
        pg.click(".tab[data-tab=all]")
        pg.wait_for_timeout(400)
        out["2027_한눈에_과정"] = pg.eval_on_selector_all("#view-all .bar .bt", "ns=>ns.map(n=>n.textContent)")
        out["2027_한눈에_아이들"] = pg.eval_on_selector_all("#view-all .kb-head .kb-name", "ns=>ns.map(n=>n.textContent.replace(/\\s+/g,' ').trim())")
        pg.screenshot(path="/workspace/work-famdash/_yr_2027_all.png", full_page=True)

        # 2026으로 돌아가면 2027 데이터가 안 보여야 함
        pg.click("#prevYear")
        pg.wait_for_timeout(400)
        out["2026_연도"] = label(pg)
        out["2026_한눈에_과정"] = pg.eval_on_selector_all("#view-all .bar .bt", "ns=>ns.map(n=>n.textContent)")
        out["2026엔_2027없음"] = not any("2027" in t for t in out["2026_한눈에_과정"])

        # localStorage 연도 분리
        out["로컬_연도키"] = pg.evaluate("()=>Object.keys(JSON.parse(localStorage.getItem('sora-progress-v1')||'{}').years||{}).sort()")
        out["로컬_2027_하성"] = pg.evaluate("()=>{const s=JSON.parse(localStorage.getItem('sora-progress-v1')||'{}');return ((s.years||{})['2027']||{}).kids?.haseong?.items?.map(i=>i.title+'/'+i.status)}")
        out["로컬_2027_하윤"] = pg.evaluate("()=>{const s=JSON.parse(localStorage.getItem('sora-progress-v1')||'{}');return ((s.years||{})['2027']||{}).kids?.hayun?.items?.map(i=>i.title)}")

        # ── 새로고침해도 연도/데이터 유지 ──
        pg.click("#nextYear")
        pg.wait_for_timeout(300)
        pg.reload()
        pg.wait_for_timeout(1800)
        out["새로고침_연도"] = label(pg)
        pg.click(".tab[data-tab=all]")
        pg.wait_for_timeout(300)
        out["새로고침_2027_과정"] = pg.eval_on_selector_all("#view-all .bar .bt", "ns=>ns.map(n=>n.textContent)")

        # ── 서버 저장 경로 ──
        prog_puts = [x for x in STATE["puts"] if x["path"] == "/rooms/testroom/progress.json"]
        out["PUT_경로들"] = sorted(set(x["path"] for x in STATE["puts"]))
        out["PUT_횟수"] = len(prog_puts)
        body = prog_puts[-1]["body"] if prog_puts else {}
        out["서버_연도키"] = sorted((body.get("years") or {}).keys())
        out["서버_2027_하성"] = [i["title"] for i in (((body.get("years") or {}).get("2027") or {}).get("kids", {}).get("haseong", {}).get("items") or [])]
        out["서버_2027_하윤"] = [i["title"] for i in (((body.get("years") or {}).get("2027") or {}).get("kids", {}).get("hayun", {}).get("items") or [])]
        out["서버_2026_유지"] = [i["title"] for i in (((body.get("years") or {}).get("2026") or {}).get("kids", {}).get("haseong", {}).get("items") or [])]
        out["실제방_호출없음"] = pg.evaluate("()=>!JSON.stringify(performance.getEntriesByType('resource').map(e=>e.name)).includes('firebasedatabase')")

        out["오류"] = errs
        ctx.close()
        b.close()
    web.shutdown()
    db.shutdown()
    print(json.dumps(out, ensure_ascii=False, indent=2))


main()
