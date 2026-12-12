"""news-data 폴더를 훑어 index.json(호 목록)을 다시 만들고, 각 호 자료를 검사합니다.

  새 호를 추가하는 순서(매일 아침 8시)
   1) news-data/YYYY-MM-DD.json 을 만든다 (기존 호 파일을 복사해 날짜·기사만 바꾸면 빨라요)
   2) python3 build_news_index.py     ← 호 목록 갱신 + 빠진 항목 검사
   3) git add -A && git commit && git push (main, gh-pages)
"""
import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "news-data")
REQUIRED = ["date", "weekday", "kid", "issue", "headline", "dek", "cheer", "mission", "articles", "words", "idiom", "proverb", "sources"]
SECTIONS = {"시사", "경제", "문화", "역사", "스포츠", "과학"}


def check(path):
    ed = json.load(open(path, encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in ed]
    if missing:
        raise SystemExit(f"{path}: 빠진 항목 {missing}")
    if not (4 <= len(ed["articles"]) <= 7):
        raise SystemExit(f"{path}: 기사는 5~7개(4~7 허용)로 맞춰 주세요 ({len(ed['articles'])}개)")
    for a in ed["articles"]:
        if not (4 <= len(a["body"]) <= 5):
            raise SystemExit(f"{path}: '{a['title']}' 문장이 {len(a['body'])}개 — 4~5문장으로 맞춰 주세요")
        for key in ("photo",):
            if key in a:
                p = os.path.join(HERE, a[key]["src"])
                if not os.path.exists(p):
                    raise SystemExit(f"{path}: 사진 파일이 없어요 {a[key]['src']}")
    for w in ed["words"]:
        if "w" not in w or "mean" not in w:
            raise SystemExit(f"{path}: 낱말 사전 항목이 이상해요 {w}")
    for h in ed["idiom"]["hanja"]:
        if len(h) != 2:
            raise SystemExit(f"{path}: 사자성어 한자에 훈음이 빠졌어요 {h}")
    return ed


def main():
    files = sorted(glob.glob(os.path.join(DATA, "20*.json")))
    editions = []
    for f in files:
        ed = check(f)
        editions.append({
            "date": ed["date"],
            "weekday": ed["weekday"],
            "issue": ed["issue"],
            "kid": ed["kid"],
            "title": ed["headline"],
            "sections": [a["section"] for a in ed["articles"]],
        })
    editions.sort(key=lambda e: e["date"])
    out = {"updated": editions[-1]["date"] if editions else "", "editions": editions}
    json.dump(out, open(os.path.join(DATA, "index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"index.json 갱신 · 호 {len(editions)}개:", ", ".join(e["date"] for e in editions))


if __name__ == "__main__":
    main()
