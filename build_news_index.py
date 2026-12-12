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
REQUIRED = ["date", "weekday", "kid", "issue", "headline", "dek", "cheer", "mission", "articles", "words", "idiom", "quiz", "proverb", "sources"]
SECTIONS = {"시사", "경제", "문화", "지리", "스포츠", "과학",
            "역사", "세계사", "세계사·위인", "역사·위인", "위인",
            "건강·몸", "신체기관", "영양", "영양소", "상식", "잡학", "자연", "동식물"}
HISTORY = {"역사", "세계사", "세계사·위인", "역사·위인", "위인"}
LIFE = {"건강·몸", "신체기관", "영양", "영양소", "상식", "잡학", "자연", "동식물"}
SECTIONS_SINCE = "2026-12-12"   # 이 날부터는 지리·역사(세계사·위인) 기사가 꼭 있어야 합니다
LIFE_SINCE = "2026-12-13"       # 이 날부터는 몸·영양·상식 같은 잡지식 기사도 꼭 있어야 합니다
QUIZ_CATS = {"사자성어", "경제", "지리", "과학", "문화", "스포츠"} | HISTORY
QUIZ_MUST = ["사자성어", "지리"]        # 퀴즈에 꼭 들어갈 영역
QUIZ_SINCE = "2026-12-12"   # 이 날부터는 '다 읽었어요' 퀴즈 4~5문제가 꼭 있어야 합니다


def check_quiz(path, ed):
    """quiz: 4~5문제 · 사자성어와 지리는 꼭, 나머지는 경제·역사(세계사·위인)·과학·문화·스포츠.

       O/X 2문제 이상 + 객관식 2문제 이상, 힌트는 오늘 신문 원문 발췌.
    """
    qs = ed.get("quiz")
    if not qs:
        if str(ed.get("date", "")) >= QUIZ_SINCE:
            raise SystemExit(f"{path}: 'quiz' 가 없어요 — 4~5문제(사자성어·지리 꼭, O/X 2 + 객관식 2 이상)")
        return
    if not (4 <= len(qs) <= 5):
        raise SystemExit(f"{path}: quiz 는 4~5문제여야 해요 ({len(qs)}문제)")
    cats = [str(q.get("category")) for q in qs]
    for c in cats:
        if c not in QUIZ_CATS:
            raise SystemExit(f"{path}: 퀴즈 영역 '{c}' 는 쓸 수 없어요 (가능: {sorted(QUIZ_CATS)})")
    for must in QUIZ_MUST:
        if cats.count(must) != 1:
            raise SystemExit(f"{path}: 퀴즈에 '{must}' 문제가 꼭 1개 있어야 해요 ({cats})")
    if not any(c in HISTORY for c in cats):
        raise SystemExit(f"{path}: 퀴즈에 역사·세계사·위인 문제가 꼭 1개 있어야 해요 ({cats})")
    for c in set(cats):
        if cats.count(c) > 1:
            raise SystemExit(f"{path}: 퀴즈 영역 '{c}' 가 두 번 나왔어요 ({cats})")
    types = [q.get("type") for q in qs]
    if types.count("ox") < 2 or types.count("choice") < 2:
        raise SystemExit(f"{path}: quiz 는 O/X 2문제 이상 + 객관식 2문제 이상이어야 해요 ({types})")
    for i, q in enumerate(qs, 1):
        for k in ("category", "type", "question", "options", "answer", "hint", "explain"):
            if k not in q:
                raise SystemExit(f"{path}: {i}번 퀴즈에 '{k}'가 없어요")
        opts = q["options"]
        if q["type"] == "ox":
            if list(opts) != ["O", "X"]:
                raise SystemExit(f"{path}: {i}번 O/X 보기는 [\"O\", \"X\"] 여야 해요 ({opts})")
        elif not (3 <= len(opts) <= 4):
            raise SystemExit(f"{path}: {i}번 객관식 보기는 3~4개여야 해요 ({len(opts)}개)")
        if not isinstance(q["answer"], int) or not (0 <= q["answer"] < len(opts)):
            raise SystemExit(f"{path}: {i}번 정답 번호가 보기 범위를 벗어났어요 ({q['answer']})")
        if len(str(q["hint"]).strip()) < 10:
            raise SystemExit(f"{path}: {i}번 힌트가 너무 짧아요 — 기사/사자성어 원문을 발췌해 주세요")
        if len(str(q["explain"]).strip()) < 5:
            raise SystemExit(f"{path}: {i}번 해설이 비어 있어요")



def check(path):
    ed = json.load(open(path, encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in ed]
    if missing:
        raise SystemExit(f"{path}: 빠진 항목 {missing}")
    if not (4 <= len(ed["articles"]) <= 7):
        raise SystemExit(f"{path}: 기사는 5~7개(4~7 허용)로 맞춰 주세요 ({len(ed['articles'])}개)")
    sections = [a["section"] for a in ed["articles"]]
    for s in sections:
        if s not in SECTIONS:
            raise SystemExit(f"{path}: 기사 분야 '{s}' 를 모르겠어요 (가능: {sorted(SECTIONS)})")
    if str(ed.get("date", "")) >= SECTIONS_SINCE:
        if "지리" not in sections:
            raise SystemExit(f"{path}: 지리 기사가 꼭 1개 있어야 해요 ({sections})")
        if not any(s in HISTORY for s in sections):
            raise SystemExit(f"{path}: 역사·세계사·위인 기사가 꼭 1개 있어야 해요 ({sections})")
    if str(ed.get("date", "")) >= LIFE_SINCE:
        if not any(s in LIFE for s in sections):
            raise SystemExit(f"{path}: 몸·영양·상식 같은 잡지식 기사가 꼭 1개 있어야 해요 ({sections})")
    if "trivia" in ed:
        tv = ed["trivia"]
        items = tv.get("items") or ([{"text": tv.get("text", "")}] if tv.get("text") else [])
        if not items or any(not str(i.get("text", "")).strip() for i in items):
            raise SystemExit(f"{path}: 'trivia'(오늘의 잡학) 상자의 text/items 가 비었어요")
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
    check_quiz(path, ed)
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
            "quiz": len(ed.get("quiz") or []),
        })
    editions.sort(key=lambda e: e["date"])
    out = {"updated": editions[-1]["date"] if editions else "", "editions": editions}
    json.dump(out, open(os.path.join(DATA, "index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"index.json 갱신 · 호 {len(editions)}개:", ", ".join(e["date"] for e in editions))


if __name__ == "__main__":
    main()
