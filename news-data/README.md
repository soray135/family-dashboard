# 어린이 일간신문 자료 (news-data)

`news.html` 이 읽는 날짜별 신문 자료입니다. **호 하나 = JSON 파일 하나**이고,
`index.json` 은 그 목록(호 고르기 메뉴)입니다.

```
news-data/
  2026-12-12.json   ← 제1호 (하성 맞춤)
  index.json        ← 호 목록 (build_news_index.py 가 자동으로 다시 만듭니다)
```

## 매일 아침 8시에 새 호 넣는 순서

1. **자료 파일 만들기** — 지난 호 파일을 복사해서 날짜만 바꾸면 빠릅니다.
   ```
   cp news-data/2026-12-12.json news-data/2026-12-13.json
   ```
2. **안쪽 고치기** (아래 항목은 꼭 있어야 합니다)

   | 항목 | 설명 |
   |---|---|
   | `date` / `weekday` | `2026-12-13` / `일요일` |
   | `issue` | 호 번호(1, 2, 3 …) |
   | `kid` | 맞춤 아이 이름 (`하성` 또는 `하윤`) |
   | `headline` / `dek` | 큰 제목 한 줄 + 그 아래 설명 한두 줄 |
   | `weather` | 머리글의 날씨 한 줄 |
   | `cheer` / `mission` | 응원 한마디 / 오늘의 작은 미션 |
   | `articles` | 기사 5~7개. 각 4~5문장, `section` 은 시사·경제·문화·역사·스포츠·과학 |
   | `words` | 어려운 낱말 6~10개. 본문에서 `[[낱말]]` 로 표시하면 밑줄+번호가 붙고 사전에 뜻이 나옵니다 |
   | `idiom` | 사자성어. `hanja` 는 `[["一","한 일"], …]` 처럼 **한자마다 훈음** |
   | `proverb` | 속담 + 뜻 + 예문 |
   | `sources` | 출처 목록(신문 맨 아래 작은 글씨) |

   기사에 넣을 수 있는 것
   - `photo`: `{ "src": "assets/news/<날짜>/<파일>.jpg", "caption": "...", "credit": "사진: ..." }`
     — 사진은 **언제나 정사각형(1:1)** 으로 기사 오른쪽에 떠서 본문이 옆으로 흐릅니다(2026-12-12 소라 님 요청).
     세로로 긴 사진은 잘려 보이지 않게 1:1 로 잘라서 `assets/` 에 넣는 것이 가장 깔끔합니다.
     - `"pos": "50% 0%"` — 정사각형 안에서 어느 부분을 보여 줄지(`object-position`). 인물 사진은 `50% 0%`(위쪽 기준)로 두면 얼굴이 잘리지 않습니다.
     - `"side": "left"` — 사진을 왼쪽에 두고 싶을 때(기본은 오른쪽).
   - `table`: `{ "title", "head": [...], "rows": [[...]], "note" }`
   - `chart`: `{ "title", "unit", "max", "series": [{ "label", "value", "color" }], "note" }`

3. **검사 + 목록 갱신**
   ```
   python3 build_news_index.py
   ```
   빠진 항목, 문장 수, 사진 파일이 있는지를 확인하고 `index.json` 을 다시 씁니다.

4. **사진 넣기** — `assets/news/<날짜>/` 에 넣고 위 `photo.src` 에 그 경로를 씁니다.
   실제로 열리는 사진(언론사 보도자료·위키미디어 공용·NASA 등)만, 아이에게 자극적이지 않은 것으로 골라 주세요.

5. **배포** — `main` 과 `gh-pages` 에 푸시하고, 서비스워커 버전(`sw.js`)을 올립니다.
   ```
   python3 build_standalone.py     # downloads/우리집_가족_대시보드.html 갱신(신문도 안에 들어감)
   git add -A && git commit -m "📰 2026-12-13 어린이 신문 2호" && git push origin main
   # gh-pages 는 히스토리가 달라서 `main:gh-pages` 로 바로 못 올립니다 → main 내용을 새 커밋으로 얹습니다
   git fetch origin gh-pages:refs/remotes/origin/gh-pages
   git checkout -B ghpages-sync origin/gh-pages && git read-tree -u --reset origin/main
   git commit -m "gh-pages를 main과 같은 내용으로 맞춤 (📰 2026-12-13 2호)" && git push origin ghpages-sync:gh-pages
   git checkout main && git branch -D ghpages-sync
   ```

## 화면에서는

- `https://soray135.github.io/family-dashboard/news.html` (헤더 `📰 어린이 신문` 버튼)
- `news.html?date=2026-12-13` 처럼 날짜를 붙이면 그 호가 바로 열립니다.
- 밑줄 친 낱말을 누르면 뜻과 **국어사전 링크**(ko.dict.naver.com)가 뜹니다.
- `🖨️ 인쇄 · PDF` 버튼 → A4 한 장으로 인쇄(PDF 저장)할 수 있어요.
- 신문 맨 아래 **`📰 다 읽었어요!`** 버튼을 누르면 `✅ 신문 다 읽었어요!` 로 바뀌며 별이 반짝입니다.
  - 읽은 호는 `localStorage` 의 `kidsNewsRead` 에 `{ "2026-12-12": "누른 시각" }` 처럼 남습니다(그 기기·그 브라우저에만, 최근 60호).
  - 호를 바꾸면 그 호의 상태가 나오고, 다시 누르면 표시가 풀립니다.
  - 화면 전용입니다 — `@media print` 에서 숨기므로 PDF·종이 인쇄물에는 나오지 않고 A4 한 장 배치도 그대로입니다.
- 캐릭터(포켓몬·산리오·몰랑이·치이카와)는 `news.html` 의 `CHARS` 목록에서 **날짜 글자로 골라** 매일 다른 조합이 나옵니다.
