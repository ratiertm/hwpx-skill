---
name: hwpx
description: "Use this skill whenever the user wants to create, read, edit, analyze, or manipulate Hangul/Korean word processor documents (.hwpx, .hwp, .owpml files). Triggers include: any mention of 'hwpx', 'hwp', '한글 파일', '한글 문서', '한컴', 'OWPML', or requests to produce Korean government forms, fill templates, clone forms, or convert documents. Also use when converting HWP to HWPX (hwp2hwpx), extracting text from .hwpx files, filling form fields, checking/unchecking boxes, generating multiple filled documents, converting HTML/Markdown to .hwpx format, extracting images from HWP/HWPX documents, analyzing document contents (text, tables, images), or extracting/applying document themes and styles. If the user asks to '이미지 추출', '문서 분석', '표 데이터 추출', '이미지 내용 파악', or any Korean document operation, use this skill. Do NOT use for .docx Word documents, PDFs, or spreadsheets."
---

# HWPX creation, editing, and form automation

## 절대 규칙

1. **pyhwpxlib만 사용** — XML 직접 작성/다른 라이브러리 금지
2. `.hwp` → `pyhwpxlib.hwp2hwpx.convert()`로 HWPX 변환부터
3. `.hwpx` 읽기 → `pyhwpxlib.api.extract_text()`
4. 새 문서 → `from pyhwpxlib import HwpxBuilder`
5. 편집 → `unpack → 문자열 교체 → pack` (ET.tostring 금지)
6. 생성/편집 후 **validate + lint 필수**
7. **SVG 프리뷰 생성 → Read tool로 직접 확인** (생략 금지)

## 디자인 규칙

1. 주제에 맞는 테마 선택 — 파란색 디폴트 금지
2. **시각 요소는 내용에 맞을 때만** — 억지로 표를 만들지 않는다
3. 같은 레이아웃 반복 금지
4. 이미지 적극 활용 — 사용자가 제공하면 반드시 삽입
5. **문단 간격 필수** — `add_paragraph("")`로 헤딩/표/이미지 앞뒤에 빈 줄

---

## On Load — 스킬 로드 시 즉시 실행

**Step 1: 등록된 양식 자동 인식 (v0.17.0+, 채팅 간 컨텍스트 유지의 핵심)**
```python
from pyhwpxlib.templates import list_templates
items = list_templates()  # workspace 우선 + skill bundle 폴백
# items[i]: {name, name_kr, source, _meta:{description,...}, decisions_count, ...}
```
- 사용자가 양식명·한글명·기능 키워드를 언급하면 매칭되는 양식이 있는지 먼저 확인.
- 매칭되면 곧장 **Step 2: 컨텍스트 로드**.
- "양식이 등록돼 있다 / 새로 등록 / 검색" 중에 능동 안내.

**Step 2: 등록 양식 매칭 시 컨텍스트 자동 주입**
```python
from pyhwpxlib.templates.context import load_context
ctx = load_context(name)            # schema/_meta + decisions.md + history.json
print(ctx.to_markdown())            # 채팅에 그대로 포스트 — 모델이 즉시 흡수
```
이전 채팅의 결정사항 (`structure_type`/`page_standard`/`notes`/decisions) 과
최근 채우기 값 (`recent_data`) 이 자동 복원된다 → 사용자가 양식 다시 업로드하거나
설명 다시 할 필요 없음.

**Step 3: 사용자 메시지에 구체적 작업이 없으면 AskUserQuestion**
```
"어떤 작업을 하시겠어요?"
1. 새 문서 만들기
2. 기존 문서 편집
3. 양식 자동화 (등록된 양식 N개 — 이름 말씀하시면 컨텍스트 즉시 로드)
4. 문서 변환
5. 문서 분석 — 텍스트·표·이미지 추출 + Vision
```

**자동 감지**: `.hwp` → 변환 후 진행, `.hwpx` → 바로 진행, `.md` → md2hwpx

**SessionStart hook (선택)**: `pyhwpxlib install-hook` 한 번 실행하면 Claude Code 가
새 채팅 시작 시 등록 양식 목록을 자동으로 sessionContext 에 주입한다 → 매번
list_templates() 호출 없이도 모델이 바로 인식.

---

## 워크플로우 [1] 새 문서 만들기

Step A: 테마 선택
```python
from pyhwpxlib.themes import _THEMES_DIR, BUILTIN_THEMES, load_theme
customs = sorted(_THEMES_DIR.glob('*.json')) if _THEMES_DIR.exists() else []
```
저장된 양식이 있으면 먼저 제안. 없으면 주제에 맞는 내장 테마 선택 (10종).

Step B: 내용 확인 → AskUserQuestion

**Rich Mode 체크리스트** — "최대한 기능 활용", "풍부하게", 보고서/제안서 요청 시 점검:

| 분류 | Builder 메서드 | 언제 |
|------|---------------|------|
| 구조 | `add_heading` `add_paragraph` `add_page_break` `add_line` | 항상 |
| 강조 | `add_highlight` `add_footnote` `add_equation` | 핵심 메시지·각주·수식 |
| 리스트 | `add_bullet_list` `add_numbered_list` `add_nested_bullet_list` `add_nested_numbered_list` | 단계·항목·계층 |
| 시각 | `add_image` `add_image_from_url` `add_table` `add_rectangle` `add_draw_line` | 그래프·표·도형 |
| 결문 | `add_header` `add_footer` `add_page_number` | 보고서·공식 문서 |

→ 내용에 자연스러운 것만 선택. 디자인 규칙 #2 (억지 삽입 금지) 유지. 골든 샘플: [references/rich_document_example.md](references/rich_document_example.md).

Step C: 실행
```python
from pyhwpxlib import HwpxBuilder
doc = HwpxBuilder(theme='forest')
doc.add_heading("제목", level=1)
doc.add_paragraph("")                    # 간격 필수
doc.add_paragraph("본문")
doc.add_paragraph("")
doc.add_table([["A", "B"]])              # 필요할 때만
doc.add_paragraph("")
doc.add_image("photo.png", width=42520, height=23918)  # A4 전체 너비
doc.add_paragraph("")
doc.save("output.hwpx")
```

Step D: `pyhwpxlib validate` + `pyhwpxlib lint`

Step E: **시각 검토 (생략 금지)**
```python
# v0.17.3+ 권장: PNG 한 번 호출 (한글 깨짐 자동 회피)
from pyhwpxlib.api import render_to_png
png = render_to_png("output.hwpx", page=0)        # → output_preview_p0.png
# Read tool로 PNG 직접 확인

# 또는 SVG (브라우저 임베딩용)
from pyhwpxlib.rhwp_bridge import RhwpEngine
engine = RhwpEngine()
doc = engine.load("output.hwpx")
svg = doc.render_page_svg(0, embed_fonts=True)    # 브라우저 OK, cairosvg→PNG는 한글 깨짐
```
> ⚠️ **PNG 변환 함정**: `render_page_svg(embed_fonts=True)` + cairosvg 조합은 cairosvg 의 `@font-face` 한계로 한글이 □□□ (tofu) 로 깨진다. PNG 가 필요하면 `pyhwpxlib.api.render_to_png()` 또는 CLI `pyhwpxlib png <file>` 사용 (font-family 를 fontconfig 등록된 NanumGothic 으로 일괄 치환).

**rhwp 프리뷰 알려진 한계** (Whale에서는 정상):
- 이미지와 텍스트 겹침 — rhwp가 textWrap 미지원
- linesegarray 불일치 — 텍스트 교체 후 줄 뭉침
- cairosvg 로 PNG 변환 시 한글 깨짐 → `pyhwpxlib.api.render_to_png()` 사용 (v0.17.3+)

**보조 렌더 API** (용도별 선택):
```python
html = doc.render_page_html(0)               # HTML fragment — SVG/PNG보다 훨씬 가벼움(수십 KB)
tree = doc.get_page_render_tree(0)           # {type, bbox, children} — 좌표 기반 레이아웃 검증용
n    = doc.render_page_canvas_count(0)       # Canvas 명령 수 (sanity check)
# tree로 "결문이 page 1 body bbox 안에 있나" 프로그래매틱 판정 가능
# → 공문 autofit, 양식 fill 후 빈 셀 검증 등에 활용
```
브라우저 비트맵 렌더(`renderPageToCanvas`)는 `HtmlCanvasElement` 필요라 Python 불가.

**7가지 비주얼 체크포인트**:

**1. 시각적 계층 (Visual Hierarchy)**
- 제목/소제목/본문 크기 구분이 되는가? (공문서 기준: 본문 15pt, 소제목 16pt, 제목 18~20pt)
- 표지가 있으면: 제목이 충분히 크게 보이나? (22pt+)

**2. 색상 & 대비 (Color & Contrast)**
- 테마 primary 색상이 적용되었나?
- 표 헤더 위 텍스트가 읽히는가?
- 기본 파란색(#395da2)이 아닌 주제에 맞는 색상인가?

**3. 타이포그래피 (Typography)**
- 폰트 깨짐(□) 없는가?
- 글자 간격이 겹치지 않는가?

**4. 레이아웃 & 공간 (Layout & Spacing)**
- 넘침/잘림/빈 페이지 없나?
- 여백이 균등한가?

**5. 표 스타일 (Table)**
- 헤더 배경색 적용, 셀 패딩 적절, 컬럼 너비 분배

**6. 원본 대조 (편집/양식 시)**
- 원본과 같은 구조인가? 교체 안 된 텍스트 없나?

**7. AI 패턴 피하기 (Anti-Slop)**
- 모든 섹션 동일 레이아웃 아닌가?
- 텍스트만 있는 섹션에 억지로 표 넣지 않았나?

Step F: AskUserQuestion — "Whale에서도 확인해주세요"
Step G: **양식 저장 제안** — 완성 시 `extract_theme` + `save_theme`

---

## 워크플로우 [2] 기존 문서 편집

**Step 0: 메타 인지 (생략 금지)** — 편집 전 반드시 시각 확인 + 5질문 답하기.
- 모든 페이지 PNG 렌더링 → Read tool로 직접 확인
- ① 이 문서는 무엇인가? (양식·보고서·공문·계약·증빙·교재…)
- ② 누가 작성·수신하는가?
- ③ 페이지 표준이 있는가? ("1건 1매" / "1페이지 원칙" / 자유)
- ④ 보존할 부분 vs 변경할 부분? (예시·서명란·기관명·도장은 보존)
- ⑤ 결과물의 사용처? (제출·저장·인쇄·전자결재)
- → AskUserQuestion으로 분석 결과 확인 후 진행. 메타 인지 건너뛰면 단순 텍스트 치환에 머물러 사용자 의도와 어긋남.

Step A: 파일 경로 → HWP면 HWPX 변환
Step B: `extract_text()` → 내용 보여주기
Step C: 편집 유형 확인 → 텍스트 교체/양식 채우기
Step D: `unpack → 원본 문자열 교체 → pack → validate`

---

## 워크플로우 [3] 양식 채우기 → 전용 워크플로우 문서

기존 양식(.hwpx)에 데이터를 채우는 작업은 **워크플로우 전용 문서 [`hwpx-form/WORKFLOW.md`](hwpx-form/WORKFLOW.md)** 에 분리되어 있다 (페이지 표준·1매 강제·구조 A/B 판정·page-guard·다이어리제이션 등 고유 절차 + 학습 루프 다이어그램 + 최초 등록 복붙 블록을 한 페이지에 응집).

**요약 절차** (자세한 내용은 `hwpx-form` 스킬):
- Step 0: `template context <name>` — 등록 양식이면 결정사항·이전 값 자동 복원
- Step 0': 메타 인지 (5질문) — 미등록 양식 한정
- Step A→D: 프리뷰 렌더링 → 필드 입력 → 구조 A/B 판정 → 채우기 → 검증
- Step E: 1페이지 fit (필요 시 `GongmunBuilder(autofit=True)` — 알고리즘 영역)
- Step F: `page-guard` 통과 게이트 (Critical Rule #13)
- Step G: `hwpx_template_save_session(name, data, decision)` — 다음 세션 위해 박제

---

## 워크플로우 [4] 문서 변환

```python
from pyhwpxlib.hwp2hwpx import convert         # HWP→HWPX
from pyhwpxlib.api import convert_html_file_to_hwpx  # HTML→HWPX
# pyhwpxlib md2hwpx input.md -o output.hwpx    # MD→HWPX
```

---

## 워크플로우 [5] 공문(기안문) 생성 — 편람 준수

행정안전부 「2025 행정업무운영 편람」 규정 자동 준수. 일반기안문 / 간이기안문 / 일괄기안 / 공동기안 지원.

```python
from pyhwpxlib.gongmun import Gongmun, GongmunBuilder, signer, validate_file

doc = Gongmun(
    기관명="행정안전부",
    수신="수신자 참조",           # "내부결재" 가능
    제목="2024년 정보공개 종합평가 계획 안내",
    본문=["...", "..."],           # 자동 1. 2. 3. 번호
    붙임=["계획서 1부."],          # 자동 "끝." 표시
    발신명의="행정안전부장관",
    기안자=signer("행정사무관", "김OO"),
    결재권자=signer("정보공개과장", "김OO", 전결=True, 서명일자="2025. 9. 30."),
    시행_처리과명="정보공개과", 시행_일련번호="000", 시행일="2025. 9. 30.",
    우편번호="30112", 도로명주소="세종특별자치시 도움6로 42",
    전화="(044)205-0000", 공개구분="대국민공개",
)
GongmunBuilder(doc).save("output.hwpx")

# 1페이지 자동 맞춤 (공문 1건-1매 원칙) — rhwp RenderTree 기반
GongmunBuilder(doc, autofit=True).save("output.hwpx")
# overflow 감지 시 spacer(6→4pt) → lineSpacing×0.9 → 상·하여백(-2mm)
# 순서로 최대 3회 자동 조정. 실패 시 WARN 로그 + 마지막 조정본 유지.

# 규정 검증 (ERROR/WARNING/INFO)
from pyhwpxlib.gongmun import format_report
print(format_report(validate_file("output.hwpx")))
```

자동 적용: 날짜 포맷(`2025. 9. 20.`) · 2타 들여쓰기 · 항목기호 8단계 · 끝표시 · 두문/본문/결문 순서 · '기안자·결재권자' 용어 생략 · 회색 구분선.

자동 검사: 위압적 어투("할 것", "~바람") · 권위적 표현("치하했다") · 차별적 표현("결손가정") · 한글호환영역 특수문자(㉮ 등) · 두음법칙 오류 · 외래어 오표기 · 끝표시 누락.

> 상세: [references/gongmun.md](references/gongmun.md) · 편람 규칙 YAML: [pyhwpxlib/gongmun/rules.yaml](../pyhwpxlib/gongmun/rules.yaml)

---

## 워크플로우 [6] 문서 분석

```python
from pyhwpxlib.json_io.overlay import extract_overlay
overlay = extract_overlay(hwpx_path)
# overlay['texts'], overlay['tables'], overlay['images']
```
BinData에서 이미지 추출 → Read tool로 내용 파악 (Vision)

---

## 워크플로우 [7] JSON ↔ HWPX (v0.15.0+, 외부 LLM/MCP 친화)

JSON 한 덩어리로 builder 19개 add_* 메서드 **전부** 표현 가능 (19/19, 100%).
heading, image, image_from_url, header/footer, lists, footnotes, equation,
highlight, shapes, page_number, page_break 모두 dispatch. v0.14.0
paragraphs/tables-only JSON 도 그대로 동작 (back-compat).

```python
from pyhwpxlib.json_io import from_json, to_json

# JSON → HWPX
data = {
    "header": {"text": "기밀"}, "footer": {"text": "회사 X"},
    "page_number": {"pos": "BOTTOM_CENTER"},
    "sections": [{
        "paragraphs": [
            {"runs": [{"content": {
                "type": "heading",
                "heading": {"text": "1. 서론", "level": 1}}}]},
            {"runs": [{"content": {"type": "text", "text": "본문..."}}]},
            {"runs": [{"content": {
                "type": "bullet_list",
                "bullet_list": {"items": ["배경", "목적", "범위"]}}}]},
            {"runs": [{"content": {
                "type": "footnote",
                "footnote": {"text": "참조", "number": 1}}}]},
        ],
        "tables": [], "page_settings": {}
    }]
}
from_json(data, "out.hwpx")

# HWPX → JSON (round-trip)
parsed = to_json("out.hwpx")
# parsed["sections"][0]["paragraphs"][...]["runs"][...]["content"]["type"] 에
# image/footnote/equation/shape_rect 자동 식별 (heading/list/highlight 는
# style-table 의존이라 0.15.0 에서는 best-effort 미지원)
```

**RunContent.type 14종**: text, table, heading, image, bullet_list,
numbered_list, nested_bullet_list, nested_numbered_list, footnote,
equation, highlight, shape_rect, shape_line, shape_draw_line.
**Paragraph flag**: `page_break: true` → `add_page_break()`.
**Top-level 3종 (deferred)**: header, footer, page_number.
**Unknown type → ValueError** (rhwp 노선: silent skip 금지).

MCP `hwpx_from_json` 도 새 schema 자동 지원 (signature 무변경).

---

## Quick Reference

| Task | Approach |
|------|----------|
| 새 문서 | `HwpxBuilder(theme='forest')` |
| 공문(기안문) | `GongmunBuilder(Gongmun(...)).save()` (편람 준수) |
| 공문 1페이지 자동 맞춤 | `GongmunBuilder(doc, autofit=True).save()` |
| 공문 규정 검증 | `validate_file("doc.hwpx")` (ERROR/WARNING/INFO) |
| 텍스트 읽기 | `extract_text()` |
| 구조 유지 Markdown (v0.19.3+) | `extract_markdown()` — 개요 제목 `#`, 표 읽기 순서+캡션, 각주 `[^N]` |
| 편집 | `unpack → replace → pack` |
| **JSON → HWPX (v0.15.0+)** | `from_json(data, "out.hwpx")` — 19/19 builder 메서드 전부 도달 |
| **HWPX → JSON** | `to_json("doc.hwpx")` — image/footnote/equation/shape 자동 식별 |
| 양식 등록 (v0.13.3+) | `pyhwpxlib template add my_form.hwp --name my_form` |
| 양식 채우기 (schema) | `pyhwpxlib template fill <name> -d data.json -o out.hwpx` |
| 양식 자동 schema 진단 | `pyhwpxlib template diagnose <hwpx> --schema MANUAL.json` |
| 양식 채우기 ({{key}}) | `fill_template(data={"key": "val"})` — {{key}} 패턴 |
| 체크박스 | `fill_template_checkbox(checks=["동의함"])` |
| 이미지 삽입 | `add_image(path, width=42520, height=비율)` |
| 기존 문서에 이미지 | `insert_image_to_existing()` |
| 이미지 교체 | overlay `new_data_b64` |
| HWP→HWPX | `hwp2hwpx.convert()` |
| **검증 (dual-mode, v0.14.0+)** | `pyhwpxlib validate --mode {strict\|compat\|both}` |
| **비표준 진단/보정 (v0.14.0+)** | `pyhwpxlib doctor <file> [--fix]` |
| **자간 자동조정 (v0.20.0+)** | `pyhwpxlib autofit-spacing IN -o OUT [--report] [--allow-unverified]` — 줄 끝에서 잘린 단어("정산\|기")를 자간으로 해소. 편집·채우기가 끝난 **마지막 단계**에 실행, 결과는 한컴에서 확인 |
| **page-guard (v0.16.0+)** | `pyhwpxlib page-guard --reference REF --output OUT [--threshold N]` — 강제 게이트 |
| **check-fill (v0.18.0+)** | `pyhwpxlib check-fill <name> -d data.json --json` — XML-level 빈칸/placeholder 검증 (~10ms, 중간 검증 권장. 최종에만 PNG) |
| **check-fill MCP** | `hwpx_check_fill(name, data_json)` — schema 우선 + 패턴 폴백, `is_complete` 반환 |
| **render_to_png 캐시 DI (v0.18.0+)** | `render_to_png(path, engine=eng)` — N장 배치 시 RhwpEngine 1회만 init |
| **render_pages_to_png (v0.18.0+)** | `render_pages_to_png(file, out_dir)` — 1 engine + 병렬 SVG + 병렬 cairosvg, byte-identical |
| **표 자동 페이지 넘김 (v0.18.1+)** | `add_table(data, page_break="TABLE", repeat_header=True)` — Hancom "여러 쪽 지원"/"제목 줄 반복" |
| **structure 청사진 (v0.16.0+)** | `pyhwpxlib analyze FILE --blueprint [--depth 1\|2\|3] [--json]` |
| Lint | `pyhwpxlib lint <file>` |
| Font check | `pyhwpxlib font-check <file>` |
| 테마 추출 | `extract_theme() → save_theme()` |
| 테마 목록 | `pyhwpxlib themes list` |
| 프리뷰 (SVG) | `RhwpEngine().load().render_page_svg()` |
| **프리뷰 (PNG, v0.17.3+)** | `render_to_png(file, page=0)` 또는 CLI `pyhwpxlib png file` — 한글 안전 |
| 프리뷰 (HTML, 경량) | `doc.render_page_html(0)` |
| 레이아웃 검증 | `doc.get_page_render_tree(0)` → bbox 좌표로 overflow 판정 |

---

## 테마 (10종)

| 테마명 | Primary | 용도 |
|--------|---------|------|
| `default` | `#395da2` | 공문서 |
| `forest` | `#2C5F2D` | 환경, ESG |
| `warm_executive` | `#B85042` | 제안서 |
| `ocean_analytics` | `#065A82` | 데이터 |
| `coral_energy` | `#F96167` | 마케팅 |
| `charcoal_minimal` | `#36454F` | 기술 |
| `teal_trust` | `#028090` | 의료, 금융 |
| `berry_cream` | `#6D2E46` | 교육 |
| `sage_calm` | `#84B59F` | 웰빙 |
| `cherry_bold` | `#990011` | 경고 |

커스텀: `extract_theme("ref.hwpx") → save_theme() → HwpxBuilder(theme='custom/name')`

---

## 이미지 크기 규칙

기본값은 **항상 전체 너비(42520)**. 비율 유지:
```python
from PIL import Image
img = Image.open("photo.png")
width = 42520
height = int(42520 * img.size[1] / img.size[0])
doc.add_image("photo.png", width=width, height=height)
```
로고/아이콘만 8000~12000. **이미지 앞뒤 빈 줄 필수.**

---

## Critical Rules

| # | Rule | Consequence |
|---|------|-------------|
| 1 | `<hp:t>` 안에 `\n` 금지 | Whale 에러 |
| 2 | ET.tostring 금지 | 네임스페이스 변경 |
| 3 | 원본 문자열 직접 교체 | 서식 보존 유일한 방법 |
| 4 | mimetype STORED | OPC 규격 |
| 5 | condense 보존 | JUSTIFY 벌어짐 방지 |
| 6 | 헤딩/표/이미지 앞뒤 빈 줄 | 간격 없으면 붙음 |
| 7 | 표는 필요할 때만 | 억지 삽입 금지 |
| 8 | hwpx 편집 후 lineseg 정합성 검증 | 한컴 보안경고 회피 (v0.14.0+ opt-in) |
| 9 | 우리도 비표준 새로 생산 안 함 | rhwp 노선: 감지+고지+동의 후 보정 |
| **10** | **치환 우선 편집** — 양식·기존 문서 편집 시 새 문단/표 추가 대신 텍스트 노드 치환 우선 | 서식 보존, 페이지 변동 최소화 |
| **11** | **구조 변경 제한** — 사용자 명시 요청 없이 `<hp:p>` `<hp:tbl>` `rowCnt` `colCnt` 추가/삭제/분할/병합 금지 | 레퍼런스 충실도 |
| **12** | **페이지 동일 필수 (레퍼런스 작업)** — 레퍼런스 있으면 결과 쪽수 동일 | 양식·공문 신뢰도 |
| **13** | **page-guard 통과 필수** — `validate` 통과 ≠ 완료. `pyhwpxlib page-guard` 도 통과해야 완료 처리 | 강제 게이트 (v0.16.0+) |

> 상세 API, 프리셋, 표 파라미터, 편집 세부사항 → [references/](references/) 참조

### 한컴 보안경고 + rhwp 노선 (Rule 8/9 상세)

**진짜 트리거 (확정 2026-04-27)**: section*.xml 안에서 다음 조건이 단 한 번이라도
나타나면 한컴이 "문서 보안 설정을 낮춤" 경고를 띄운다:

```
<hp:lineseg textpos="N"/>  AND  N > UTF-16(paragraph 안 hp:t 텍스트 합)
```

(외부 도구가 텍스트를 짧게 바꿨는데 lineseg 캐시는 그대로 → 한컴이 외부 수정으로 판정)

**v0.14.0 정책 변경 (rhwp 노선)**: 한컴 자체가 silent reflow 로 비표준 lineseg
를 덮어 후발주자에게 비용 전가하는 구조에 동조하지 않음. `write_zip_archive` 의
silent precise fix 를 **opt-in 으로 전환**. 사용자가 명시 동의(`--fix` / `strip_linesegs="precise"`)할 때만 보정.

```python
# v0.14.0+ default — 비표준 lineseg 그대로 보존
from pyhwpxlib.package_ops import read_zip_archive, write_zip_archive
arch = read_zip_archive(input_path)
n_fixed = write_zip_archive(output_path, arch)
# n_fixed == 0 (보정 안 함). 비표준이면 한컴 보안경고 발생 가능 → CLI는 stderr 경고

# 명시 보정 (이전 0.13.x default 동작)
n_fixed = write_zip_archive(output_path, arch, strip_linesegs="precise")
# precise = lineseg.textpos > text_len 인 lineseg 만 제거
# 다른 lineseg 는 모두 보존 → rhwp 등 외부 렌더러 캐시 유지

# 강한 망치 — linesegarray 통째 제거
write_zip_archive(output_path, arch, strip_linesegs="remove")
```

**검증 + 진단 + 보정 워크플로 (v0.14.0+)**:
```bash
# 1. 검증 (spec/compat 두 계층 분리)
pyhwpxlib validate <file>                     # default --mode both
pyhwpxlib validate <file> --mode strict       # OWPML 명세 엄격 (rhwp 정렬)
pyhwpxlib validate <file> --mode compat       # 한컴 받아들이는 범위

# 2. 진단 (감지만, 자동 fix 안 함)
pyhwpxlib doctor <file>                       # 비표준 항목 보고

# 3. 보정 (사용자 명시 동의 후)
pyhwpxlib doctor <file> --fix                 # → <file>.fixed.hwpx
pyhwpxlib doctor <file> --fix --inplace       # 같은 파일에 덮어쓰기
pyhwpxlib doctor <file> --fix -o out.hwpx     # 명시 출력 경로

# CLI 명령에 직접 --fix 플래그도 사용 가능
pyhwpxlib template fill <name> -d data.json -o out.hwpx --fix
pyhwpxlib reflow-linesegs <file>              # default --mode precise (legacy)
```

**우리 자신의 원칙** (Rule 9):
- HwpxBuilder 가 만드는 새 문서는 항상 정확한 lineseg 출력
- 외부 입력의 비표준 구조는 lint/doctor 로 **감지+고지** 하되 자동 보정 안 함
- 잘못된 입력 (unknown JSON type 등) 은 silent skip 금지 — 명시 ValueError

---

## Reference Files

| File | Contents |
|------|----------|
| [references/api_full.md](references/api_full.md) | HwpxBuilder 전체 메서드, 표 파라미터, 크기 변환 |
| [references/design_guide.md](references/design_guide.md) | 주제별 팔레트 10종, 레이아웃, QA |
| [references/editing.md](references/editing.md) | unpack/pack 상세, XML 규칙, 고급 편집 |
| [references/form_automation.md](references/form_automation.md) | fill_template, batch, schema, checkbox |
| [references/document_types.md](references/document_types.md) | 문서 유형, 프리셋, 표지, 결문 |
| [templates/README.md](templates/README.md) | 번들 양식 모음 (전정Makers 결과보고서 등) + schema |
| [references/gongmun.md](references/gongmun.md) | 공문 생성 (편람 준수) — 일반/간이/일괄/공동기안 + validator |
| [references/HWPX_RULEBOOK.md](references/HWPX_RULEBOOK.md) | Critical Rules 전체 + 상세 설명 |
| [references/rich_document_example.md](references/rich_document_example.md) | Rich Mode 골든 샘플 — 14/15 builder 메서드 활용 보고서 |

## Versions

| Version | Highlights |
|---------|------------|
| **0.20.2** | PNG 미리보기 글꼴 매핑 — 문서 글꼴이 설치돼 있으면 그 글꼴로 측정·그리기(기존: 전부 나눔고딕), 없을 때만 나눔고딕. `force_font=True` / `--force-font` 가 예전 동작. 새 모듈 `pyhwpxlib.font_resolver`. `font-check` 가 미리보기가 실제로 쓰는 글꼴을 보고(status ok/alias/missing, source system/bundled/override, `family`). 굵은 face 없는 글꼴의 bold 는 얇은 stroke 로 보완 |
| **0.20.1** | 자간 자동조정 정확도·범위 보강 — 조판 모델 수정(저장된 줄 폭에는 첫 줄 들여쓰기·내어쓰기가 빠져 있지 않음)으로 한컴 줄 나눔 재현율 글자 단위 98.7%·어절 단위 99.7%(기존 77%·95%). 저장된 줄을 근거로 한 기준선 검증, 탭·개체·필드·각주·번호 문단, 줄 정보 없는 문서의 줄 예측 추가(`verified_by`: model/anchor/predicted, CLI `--no-predict`). 공공 HWPX 101개 기본 모드 조정 611 → 933건(1,138건 중). 한컴 실물 검증 전 |
| **0.20.0** | 자간 자동조정 — `autofit_spacing()` / CLI `autofit-spacing` / MCP `hwpx_autofit_spacing`. 한컴이 저장한 줄 경계를 단어 경계로 옮기고 그 줄의 자간을 조정(폭 보존 재분할), kordoc(MIT)에서 이식한 한컴 조판 모델로 검증된 문단만 기본 적용. `pyhwpxlib[lxml]` 필요. 공공 HWPX 101개: 분할 1,110건 중 기본 611건·`--allow-unverified` 994건 조정. 한컴 실물 검증 전 |
| **0.19.4** | HWP 표 배치 속성 — hwp2hwpx가 표의 번호 종류/배치 방식/크기·위치 기준/정렬/본문과 함께 이동/겹침을 CTRL_HEADER 속성 비트에서 읽음(기존 TOP_AND_BOTTOM/PARA/LEFT 고정). synthetic 표 32개 원본 HWPX와 전 속성 일치 |
| **0.19.3** | HWP 개체 배치 속성 + 구조 유지 Markdown — hwp2hwpx가 GSO 속성 비트에서 배치 방식/정렬/기준/겹침/번호 종류를 읽음(기존 TOP_AND_BOTTOM/LEFT/COLUMN 고정), `affectLSpacing` 출력. `extract_markdown`에 개요 제목 `#`·각주 `[^N]`·캡션·표 읽기 순서 반영 |
| **0.19.2** | HWP 그림·도형 캡션 변환 — hwp2hwpx가 GSO 캡션(SHAPE_COMPONENT 앞 LIST_HEADER+문단)을 `<hp:caption>`(side/fullSz/width/gap/lastWidth)으로 변환. 그림·도형·OLE·묶음 개체 공통, 도형 캡션이 글상자로 오인되던 문제도 방지. 벤치 synthetic HWP text 95.2→100 |
| **0.19.1** | HWP 각주/미주 내용 변환 — hwp2hwpx가 'fn  '/'en  ' 컨트롤을 `<hp:footNote>`/`<hp:endNote>`+subList 문단으로 변환 (기존: 속성만 변환, 내용 유실). 벤치 synthetic HWP footnotes 0→100%. HWP 입력의 떠 있는 그림 캡션은 여전히 미변환 |
| **0.19.0** | HWP 5.0 읽기 — extract_text/markdown/html·HwpxDocument.open·CLI hwpx2html/text가 .hwp 직접 수용 (매직 바이트 판별 → hwp2hwpx 임시 변환, `pip install pyhwpxlib[hwp]`). 벤치 공공 HWP 93건 text 98.6/order 99.7. 한계: HWP 입력의 각주 내용·떠 있는 그림 캡션은 변환 중 유실 |
| **0.18.6** | 캡션·읽기 순서 — 개체 `<hp:caption>` 텍스트를 `<p class="caption">`으로 출력 (표: side TOP 앞/BOTTOM 뒤, 그림: 이미지 바로 뒤), 떠 있는 그림(treatAsChar=0)은 문단 텍스트 뒤로 이동해 문장이 끊기지 않음. 벤치마크 synthetic 13번 text 0.667→1.000 |
| **0.18.5** | HTML 제목·각주 — 개요 N/Outline N 스타일 또는 paraPr heading type=OUTLINE 문단을 `<h1>`~`<h6>`로 출력, 각주/미주는 anchor에 `<sup>` 마커 + 문서 끝 `<section class="footnotes">` 목록으로 보존 (기존엔 통째로 누락). 벤치마크 synthetic 제목 0→100%, 각주 0→100% |
| **0.18.4** | 병합 셀 읽기 수정 — reader·HTML 변환기가 `<hp:cellSpan>` 자식 요소를 읽도록 수정 (기존: tc 속성이라 항상 1). colspan/rowspan이 `extract_html`/`extract_markdown`/`HwpxDocument.open`에 보존, reader `col` 인덱스 교정. 벤치마크 지적 (표 셀 위치 82.5%) 해결 |
| **0.18.3** | MCP entry-point fix — `python -m pyhwpxlib.mcp_server` 이제 동작 (`__main__.py` 추가). Claude Desktop/Cursor MCP 설정에서 `.server` 접미어 불필요. 라이선스 문서 통일 (ratiertm@gmail.com) |
| **0.18.2** | License declaration — PolyForm Noncommercial 1.0.0 + Apache 2.0 (dual). 코드 무변경, 0.18.1 과 byte-identical. 개인/학술/비영리 무료, 영리 활동 (인원 무관) 상업 라이선스 필요 |
| **0.18.1** | 표 자동 페이지 넘기기 — `add_table(page_break, repeat_header)` keyword-only 노출 (Hancom UI "여러 쪽 지원"/"제목 줄 반복"). 자간 자동조정은 0.19.0 deferred |
| **0.18.0** | render-perf-opt — wasmtime Engine/Module 모듈-레벨 캐시 (`render_to_png` warm 1.2s → 70ms, -94%) + `_TextMeasurer` LRU + `_register_bundled_fonts` 가드 + `render_to_png(*, engine=)` DI + 신규 `pyhwpxlib check-fill` CLI / MCP `hwpx_check_fill` (~10ms XML-level 검증) + MCP docstring 압축 (-45%) + Workflow [3] Step D 게이팅 (중간 check-fill / 최종 PNG) |
| **0.17.3** | PNG export — `pyhwpxlib.api.render_to_png()` + CLI `pyhwpxlib png` + MCP `hwpx_render_png`. cairosvg 의 `@font-face` 한글 한계를 font-family 일괄 치환으로 우회. 번들 NanumGothic 자동 등록 |
| 0.17.2 | docs — 내장 LLM 가이드 (`pyhwpxlib.llm_guide.GUIDE`, MCP `hwpx_guide()`) v0.10.0 → v0.17.2 갱신 + chatgpt_hwpx_guide.md 제거 |
| 0.17.1 | font-check 강화 — `--font-map <path>` 사용자 매핑 + 상태 ok/alias/fallback/missing 정밀화 + `rhwp_bridge` lazy wasmtime (`[preview]` 미설치 사용자 font-check 정상 동작) + MCP `hwpx_template_save_session` (log_fill+annotate 한 번 호출) |
| **0.17.0** | 컨텍스트 지속성 — 양식별 워크스페이스 폴더 (`~/.local/share/pyhwpxlib/templates/<name>/`) + `decisions.md` / `history.json` / `outputs/` 자동 누적 + `template context/annotate/log-fill/open/migrate/install-hook` CLI + MCP `hwpx_template_context / workspace_list / log_fill / save_session` |
| 0.16.1 | 라이선스 안전 — default 폰트 함초롬/맑은 고딕 → 나눔고딕 (SIL OFL 1.1), `pyhwpxlib/font/` 148 MB 제거, vendor NanumGothic 보존 |
| **0.16.0** | reference-fidelity-toolkit — `pyhwpxlib page-guard` 강제 게이트 (rhwp+static 이중 경로) + `pyhwpxlib analyze --blueprint` 청사진 + Critical Rules 의도 룰 4개 (#10~#13) |
| 0.15.0 | JSON 경로 19/19 builder 메서드 전부 도달 (옵션 A) — heading/image/image_from_url/list/footnote/equation/shape/header/footer/page_number/page_break, encoder rich-type emission |
| **0.14.0** | rhwp 노선 채택 — silent fix opt-in, `pyhwpxlib doctor`, `validate --mode strict\|compat\|both` |
| 0.13.4 | auto_schema cellSpan-aware grid + row-group label, `template diagnose` |
| 0.13.3 | template workflow (옵션 B) — add/fill/show/list/diagnose, XDG 계층 |
| 0.13.2 | precise textpos-overflow fix |
| 0.13.0 | 한국 공문서 표준 — 폰트/크기/여백/줄간격 |
