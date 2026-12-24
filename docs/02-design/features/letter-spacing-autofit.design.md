---
template: design
feature: letter-spacing-autofit
date: 2026-12-24
project: hwpx-skill / pyhwpxlib
target_version: 0.20.0
status: Implemented (한컴 실물 검증 대기)
plan: docs/01-plan/features/letter-spacing-autofit.plan.md
---

# letter-spacing-autofit 설계 (구현 반영)

계획서(2026-05-07)의 "자체 simulator 반복 보정 + rhwp fallback"은 실측 결과 성립하지
않아 방식을 바꿨다. 이 문서는 실제로 구현한 방식과 근거 수치를 적는다.

## 1. 계획서에서 바뀐 점

| 계획서 | 구현 | 이유 |
|---|---|---|
| 자체 simulator(`_measure_text_cached`)로 줄 나눔 재계산·반복 | kordoc(MIT)의 한컴 조판 모델을 Python으로 이식해 검증에 사용 | 자체 폭 모델의 한컴 줄 끝 재현율 57%. 이식 모델은 글자 단위 문단 77%, 어절 단위 95% |
| ±1% 반복 탐색 | 폭 보존 재분할 — 줄마다 필요한 자간을 한 번에 계산 | 한컴 없이 반복하면 오차가 누적된다. 저장된 줄 경계를 기준으로 삼으면 옮겨지는 글자만 폭 추정이 필요하다 |
| lineseg 없으면 rhwp로 생성 | 미지원(보고만) | 가용 폭을 쪽·문단·표 기하에서 계산해야 한다 — 다음 사이클 |
| 본문+표+글상자 전부 | 글자만 있는 문단(위치 무관) | 탭·개체·필드·번호 문단은 폭 계산 규칙이 더 필요 — 건너뛰고 보고 |
| 한도 도달 시 undo+skip | 동일 (문단 단위, 처음부터 계획만 세우고 통과한 것만 적용) | — |

## 2. 실측 (공공 HWPX 101개, 한컴 저장 lineseg = 정답)

- 줄 끝 단어 분할 1,110건 / 문단 715개.
- 조판 모델 재현율: 글자 단위(`breakNonLatinWord="KEEP_WORD"`) 문단 전체 일치 77.3%,
  어절 단위(`BREAK_WORD`) 95.5%. 글꼴별: 맑은 고딕 95%, 바탕 86%, 휴먼명조 59%, 한양신명조 49%.
- 자간 자동조정 결과: 기본(검증된 문단만) 611건(55%) 조정, `allow_unverified` 994건(90%),
  나머지 116건은 자간 한도 15% 초과.
- 안전성: 101개 모두 오류 없음, 본문 텍스트 동일, validate 결과 원본과 동일,
  textpos 초과(보안 경고 트리거) 증가 없음. 전체 11.7초.

## 3. 방식 — 폭 보존 재분할

1. **탐지** — `<hp:lineseg textpos>` 경계의 앞뒤 글자가 모두 글자·숫자면 단어 분할.
2. **경계 이동** — 잘린 단어의 앞부분 ≥ 뒷부분이면 뒷부분을 윗줄로 당기고(자간 −),
   아니면 앞부분을 아랫줄로 민다(자간 +). 줄 머리/줄 끝 금칙 문자는 함께 옮긴다.
   받은 COM 스크립트의 휴리스틱과 같다. 여러 후보(경계별 반대 선택, 전부 당김, 전부 밀기)를
   만들어 검증을 통과한 것 중 최대 자간이 가장 작은 것을 고른다.
3. **자간 결정** — 줄 j 의 새 내용 폭 ≤ 줄 j 에 원래 들어 있던 내용의 폭. 좁힐 때는 가장 작은
   t 로 −t 를 주고 뒤쪽부터 −(t−1) 로 풀며, 넓힐 때는 넘지 않는 가장 큰 +t 에 앞쪽부터
   +(t+1). 마지막 줄은 가용 폭 × 0.98 을 한도로 쓴다.
4. **검증** — 이식한 `simulate_wrap` 으로 문단을 다시 조판해 계획한 줄 경계와 같아야 한다.
   - 조정 전 문단을 모델이 재현하고 조정 후도 일치 → `fixed` (적용)
   - 모델이 원본을 재현하지 못함 / 조정 후 불일치 → `unverified` (기본 미적용)
   - 한도 초과·경계 이동 불가 → `manual`
5. **적용** — run 을 (원래 run, 자간 증감) 단위로 다시 만들고, charPr 를 자간만 바꿔 복제
   (`charProperties itemCnt` 갱신), lineseg textpos 를 새 경계로 갱신.

## 4. 모듈 (`pyhwpxlib/autofit/`)

| 파일 | 역할 | 출처 |
|---|---|---|
| `metrics.py` | 한컴 글자 폭(4단위 양자화, 자간 = 폭의 %, 공백 반각 고정), 언어 칸, 글꼴 폭 클래스 | kordoc `text-metrics.ts`, `font-metrics.ts`, `reflow.ts glyphWidth` |
| `kordoc_width_tables.json.gz` | 글꼴 181종 폭 표 | kordoc 데이터 파일 4개를 평가한 최종 표 |
| `wrap.py` | 줄 나눔 시뮬레이션, 한컴 금칙 표 | kordoc `simulateWrap` |
| `styles.py` | header.xml → 글자 모양·문단 속성, 저장 판(version.xml) 판별 | kordoc `head-styles.ts` 규칙 |
| `para.py` | `<hp:p>` → 문단 모델(지원 여부 판정) | 자체 |
| `engine.py` | 탐지·경계 이동·자간 결정·검증 | 자체 |
| `apply.py` | XML 적용 | 자체 |
| `LICENSE.kordoc` | MIT 고지 | kordoc |

lxml 필요(`pyhwpxlib[lxml]`). lxml 파싱→직렬화는 HWPX XML 을 바이트 그대로 보존한다.

## 5. 인터페이스

- Python: `autofit_spacing(input, output, max_percent=15, allow_unverified=False, dry_run=False)`,
  `detect_word_splits(path)` → `AutofitReport`.
- CLI: `pyhwpxlib autofit-spacing INPUT [-o OUT] [--inplace] [--max-percent N]
  [--allow-unverified] [--dry-run] [--report] [--json]` — exit 0 = 미조정 문단 없음, 1 = 있음.
- MCP: `hwpx_autofit_spacing(file, output="", max_percent=15, allow_unverified=False)`.

## 6. 알려진 한계

- **한컴 실물 검증 없음.** 조판 모델 일치는 한컴 결과의 근사 증거일 뿐이다. 결과는 한컴에서 확인.
- 저장된 줄 나눔이 모델과 맞지 않는 문서(구판 저장본, 글꼴 대체된 문서 등)는 전부 `unverified`.
  예: `Test/2021년_AFC설비_1분기_정기점검_계획서.hwpx`(한글 2018, 휴먼고딕) 9건.
- 자간 5~15% 조정은 눈에 띌 수 있다(받은 스크립트와 같은 한도).
- "단어" = 글자·숫자 연속열. 가운뎃점(ㆍ U+318D)은 한글 자모로 분류돼 단어 안으로 본다.
- 줄 수가 줄어든 문단 뒤 문단의 vertpos 는 갱신하지 않는다(한컴은 열 때 다시 조판,
  rhwp 미리보기는 빈 줄이 남을 수 있다).
- lineseg 없는 문서(HwpxBuilder 출력), 탭·개체·필드·각주·번호 문단은 미지원.
