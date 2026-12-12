"""index.html → 단독 실행 파일(downloads) 로 만들기
   · 그림은 data URI 로 넣고, PWA <link> 는 지웁니다
   · progress.html 을 base64 로 단독 파일 안에 넣어 📅 진도표 버튼이 file:// 에서도 새 창으로 열리게 합니다
   · news.html(+신문 자료·사진)도 같은 방식으로 넣어 📰 어린이 신문 버튼이 오프라인에서도 열립니다
"""
import base64
import glob
import io
import json
import os
import re

from PIL import Image

SRC = "index.html"
PROGRESS = "progress.html"
NEWS = "news.html"
NEWS_DATA = "news-data"
OUT = "/workspace/downloads/우리집_가족_대시보드.html"

DROP_LINE = re.compile(
    r'^\s*<link[^>]+(manifest\.webmanifest|icons/(icon-\d+|favicon-\d+|apple-touch-icon))[^>]*>\s*$'
    r'|^\s*<meta[^>]+(apple-mobile-web-app|mobile-web-app-capable)[^>]*>\s*$'
)
TPL = re.compile(r'(<script type="text/template" id="(progressPageB64|newsPageB64)">)(.*?)(</script>)', re.S)


def data_uri(path):
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def data_uri_opt(path, maxw=700, quality=82):
    """사진·캐릭터는 단독 파일이 너무 커지지 않게 줄여서 넣습니다."""
    if path.lower().endswith(".svg"):
        with open(path, "rb") as f:
            return "data:image/svg+xml;base64," + base64.b64encode(f.read()).decode()
    im = Image.open(path)
    if im.width > maxw:
        im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    if path.lower().endswith((".jpg", ".jpeg")):
        im.convert("RGB").save(buf, "JPEG", quality=quality, optimize=True)
        mime = "image/jpeg"
    else:
        im.save(buf, "PNG", optimize=True)
        mime = "image/png"
    return f"data:{mime};base64," + base64.b64encode(buf.getvalue()).decode()


def build_news_page():
    """news.html + 자료 + 사진을 한 장의 HTML 로 묶습니다 (file:// 에서도 동작)."""
    html = open(NEWS, encoding="utf-8").read()

    # 캐릭터 그림(assets/news/chars/...) 인라인
    n_char = 0
    for p in sorted(glob.glob("assets/news/chars/*")):
        key = p.replace(os.sep, "/")
        if key in html:
            html = html.replace(key, data_uri_opt(p, maxw=240))
            n_char += 1

    # 호별 자료: 사진 경로를 data URI 로 바꿔서 넣습니다
    editions = {}
    for f in sorted(glob.glob(os.path.join(NEWS_DATA, "20*.json"))):
        ed = json.load(open(f, encoding="utf-8"))
        for a in ed.get("articles", []):
            ph = a.get("photo")
            if ph and not ph["src"].startswith("data:"):
                ph["src"] = data_uri_opt(ph["src"])
        editions[ed["date"]] = ed

    payload = json.dumps({"editions": editions}, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    inject = '<script>window.__NEWS_ALL=' + payload + ";</script>\n"
    anchor = "<script>\n/* ============================================================\n   자료: news-data/index.json"
    assert anchor in html, "news.html 안에 자료 스크립트 자리를 찾지 못했어요"
    html = html.replace(anchor, inject + anchor, 1)
    return html, len(editions), n_char


def main():
    html = open(SRC, encoding="utf-8").read()
    lines = [ln for ln in html.split("\n") if not DROP_LINE.match(ln)]
    html = "\n".join(lines)

    n = 0
    for p in sorted(glob.glob("assets/**/*.png", recursive=True)):
        key = p.replace(os.sep, "/")
        if key in html:
            html = html.replace(key, data_uri(p))
            n += 1
    assert "assets/" not in html, "인라인되지 않은 그림이 남아 있어요"

    prog = open(PROGRESS, encoding="utf-8").read()
    news, n_ed, n_char = build_news_page()
    pages = {
        "progressPageB64": base64.b64encode(prog.encode("utf-8")).decode(),
        "newsPageB64": base64.b64encode(news.encode("utf-8")).decode(),
    }
    found = set()

    def sub(m):
        found.add(m.group(2))
        return m.group(1) + pages[m.group(2)] + m.group(4)

    html = TPL.sub(sub, html)
    assert found == {"progressPageB64", "newsPageB64"}, f"넣을 자리를 찾지 못했어요: {found}"

    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print("wrote", OUT, f"{len(html):,} bytes · 그림 {n}장 · 신문 {n_ed}호(캐릭터 {n_char}장) · "
          f"progress {len(prog):,}자 · news {len(news):,}자")


main()
