"""LLM Quick Reference Guide for pyhwpxlib.

Usage: python -m pyhwpxlib guide
"""

GUIDE = r"""
# pyhwpxlib v0.20.2 — LLM Quick Reference Guide

## Installation
```
pip install pyhwpxlib              # core
pip install pyhwpxlib[preview]     # + rhwp WASM (SVG preview, page-guard)
pip install pyhwpxlib[lxml]        # + letter-spacing autofit (§15)
```

## When to use what (workflow router)

| User intent | Workflow |
|-------------|----------|
| "Create a new report / proposal" | §1 HwpxBuilder + §2 themes |
| "Fill this form / template" | §8 register → fill → save_session |
| "Verify the form fill is complete" | §13 check_fill (mid-cycle, ~10ms) — **not** PNG |
| "Render N pages efficiently" | §12.1 `render_to_png(engine=eng)` reuse loop |
| "Edit this existing document" | §7 overlay or §9 JSON round-trip |
| "Convert .hwp to .hwpx" | §6 hwp2hwpx.convert() |
| "Generate Korean 공문 (기안문)" | §11 GongmunBuilder |
| "Read text / tables / images" | §5 extract_text / extract_overlay |
| "Words are cut at line ends (정산 / 기)" | §15 autofit-spacing |

## CRITICAL RULES (must obey)

| # | Rule | Why |
|---|------|-----|
| 1 | No `\n` inside text — use separate `add_paragraph()` | Whale error |
| 2 | No `ET.tostring()` — use string replacement | Breaks namespace prefixes |
| 3 | Empty paragraph before/after heading, table, image | Spacing |
| 4 | Tables only when content is tabular | Don't force tables into prose |
| 5 | Always run `validate` + `lint` after create/edit | Catch breakage early |
| 6 | Pick a theme — never hardcode default blue | Visual variety |
| 7 | Render SVG/PNG preview, READ it before reporting "done" | Visual self-check |
| 8 | After edits, lineseg consistency required (v0.14.0+ opt-in) | Hancom security warning |
| 9 | We don't produce non-standard structures | rhwp alignment: detect, notify, never silent-rewrite |
| **10** | **Substitution-first edits** — replace text nodes, don't add new `<hp:p>` / `<hp:tbl>` | Format preservation |
| **11** | **Structural-change limits** — no add/delete/split/merge of `<hp:p>` / `<hp:tbl>` / `rowCnt` / `colCnt` without explicit user request | Reference fidelity |
| **12** | **Page count parity (when reference exists)** — output page count must equal reference | Form / 공문 trust |
| **13** | **`pyhwpxlib page-guard` must PASS before "done"** — `validate` passing is not enough | Mandatory gate (v0.16.0+) |

## 1. Create a new document
```python
from pyhwpxlib import HwpxBuilder

doc = HwpxBuilder(theme='forest')          # one of 10 themes
doc.add_heading("Title", level=1)
doc.add_paragraph("")                      # spacing (REQUIRED)
doc.add_paragraph("Body text.")
doc.add_paragraph("")
doc.add_table([["A", "B"], ["1", "2"]])    # only if data is tabular
doc.add_paragraph("")
doc.add_image("photo.png", width=42520, height=23918)  # full A4 width
doc.add_paragraph("")
doc.save("output.hwpx")
```

### Image size rule
Default width is **always 42520** (full A4). Compute height to keep aspect ratio:
```python
from PIL import Image
w, h = Image.open("photo.png").size
doc.add_image("photo.png", width=42520, height=int(42520 * h / w))
```
Logos/icons only: width 8000–12000.

## 2. Themes (10)

| Theme | Color | Use |
|-------|-------|-----|
| default | Blue #395da2 | Corporate / 공문 |
| forest | Green #2C5F2D | Environment / ESG |
| warm_executive | Brown #B85042 | Proposals |
| ocean_analytics | Teal #065A82 | Data |
| coral_energy | Coral #F96167 | Marketing |
| charcoal_minimal | Gray #36454F | Technical |
| teal_trust | Teal #028090 | Medical / finance |
| berry_cream | Wine #6D2E46 | Education |
| sage_calm | Sage #84B59F | Wellness |
| cherry_bold | Red #990011 | Warning / strong |

**Custom theme from existing doc**:
```python
from pyhwpxlib import extract_theme, save_theme, HwpxBuilder
theme = extract_theme("reference.hwpx", name="my_style")
save_theme(theme)                          # ~/.pyhwpxlib/themes/my_style.json
HwpxBuilder(theme='custom/my_style')
```

## 3. HwpxBuilder API — full surface (19 add_* methods, v0.15.0+)

| Group | Methods |
|-------|---------|
| Structure | `add_heading(text, level=1..4)` `add_paragraph(text, bold, italic, font_size, text_color, alignment)` `add_page_break()` `add_line()` |
| Emphasis | `add_highlight(text, color)` `add_footnote(text)` `add_equation(latex)` |
| Lists | `add_bullet_list(items)` `add_numbered_list(items)` `add_nested_bullet_list(items)` `add_nested_numbered_list(items)` |
| Visuals | `add_image(path, width, height)` `add_image_from_url(url, filename, width, height)` `add_table(data, header_bg, cell_colors, col_widths, row_heights, *, page_break="CELL", repeat_header=False)` `add_rectangle(...)` `add_draw_line(...)` |
| Decorum | `add_header(text)` `add_footer(text)` `add_page_number(pos="BOTTOM_CENTER")` |
| Save | `save(path)` |

`add_paragraph("")` is the spacing primitive — use liberally.

### 3.1 Long tables that span multiple pages (v0.18.1+)

```python
doc.add_table(
    [["헤더1", "헤더2"]] + [[f"r{r}c0", f"r{r}c1"] for r in range(50)],
    page_break="TABLE",   # "CELL" (default, split between rows) | "TABLE" | "NONE"
    repeat_header=True,   # repeat row 0 at top of every page
)
```

Hancom UI mapping: 표 속성 → "여러 쪽 지원" / "제목 줄 반복". Whale won't
visualize these — verify in Hancom Office (Critical Rule #12).

## 4. Read existing documents
```python
from pyhwpxlib.api import extract_text
text = extract_text("doc.hwpx")          # plain text (.hwp also accepted)

from pyhwpxlib.api import extract_markdown
md = extract_markdown("doc.hwpx")         # v0.19.3+: structure-aware Markdown
# - outline paragraphs (style "개요 N"/"Outline N", paraPr heading OUTLINE)
#   → "#"…"######" (font-size heuristic NOT applied; HwpxBuilder
#   add_heading output stays a plain line)
# - tables in reading order at their anchor paragraph (incl. nested /
#   text-box tables); table caption before (side=TOP) or after
# - picture/shape captions right after the paragraph text
# - footnotes/endnotes: "[^N]" at the anchor, "[^N]: text" at the end

from pyhwpxlib.json_io.overlay import extract_overlay
overlay = extract_overlay("doc.hwpx")
# overlay['texts'], overlay['tables'], overlay['images']
```

## 5. Edit existing — overlay (text replacement)
```python
from pyhwpxlib.json_io.overlay import extract_overlay, apply_overlay
o = extract_overlay("doc.hwpx")
for t in o['texts']:
    t['value'] = t['value'].replace('OLD', 'NEW')
apply_overlay("doc.hwpx", o, "out.hwpx")
```

Image replacement (base64 swap):
```python
import base64
o = extract_overlay("doc.hwpx")
for img in o['images']:
    with open("new.png", "rb") as f:
        img['new_data_b64'] = base64.b64encode(f.read()).decode()
apply_overlay("doc.hwpx", o, "out.hwpx")
```

## 6. Convert .hwp → .hwpx
```python
from pyhwpxlib.hwp2hwpx import convert
convert("old.hwp", "new.hwpx")
```
Converted: text, tables, header/footer, footnote/endnote contents (0.19.1+),
picture/shape captions (0.19.2+), and object placement — textWrap, horz/vert
align & relTo, flowWithText, allowOverlap, numberingType — read from the HWP
common object property bits (pictures/shapes 0.19.3+, tables 0.19.4+).

## 7. Forms — register, fill, persist (v0.17.0+)

The form-fill workflow is the most repeated. Each registered template owns
a workspace folder under `~/.local/share/pyhwpxlib/templates/<name>/` that
holds `original.hwpx`, `decisions.md` (free notes), `history.json` (last
fill payloads), and `outputs/`.

### Register once
```bash
pyhwpxlib template add <source.hwpx> --name <key>
pyhwpxlib template annotate <key> \
    --description "한 줄 설명" \
    --structure A|B \
    --page-standard 1page|free
```
- `--structure A` = label and value cells are adjacent (use `fill_template`)
- `--structure B` = label + value share one cell (use unpack→string-replace→pack)
- `--page-standard 1page` = strict 1-page output (지급조서 / 검수확인서 류)

### Each session: load, fill, save
```python
from pyhwpxlib.templates.context import load_context
ctx = load_context(name)                   # decisions + recent_data restored
print(ctx.to_markdown())                    # post into chat — model absorbs

from pyhwpxlib.api import fill_template
fill_template("template.hwpx",
              data={"성명": "홍길동", "생년월일": "1990-01-01"},
              output_path="filled.hwpx")
```

CLI alternatives:
```bash
pyhwpxlib template fill <key> -d data.json -o out.hwpx     # auto records
pyhwpxlib template context <key>                            # print restore md
pyhwpxlib template log-fill <key> -d data.json              # manual record
```

### Close the loop at session end (MCP, v0.17.1+)
```
hwpx_template_save_session(
  name="<key>",
  data='<filled JSON>',
  decision="이번 채팅에서 새로 합의한 규칙 (예: 'X 필드는 줄바꿈 금지')"
)
```
Single round-trip = `log_fill` + `annotate(add_decision=...)`. Either or both
fields may be empty; both empty → no-op.

### Page-guard mandatory gate (v0.16.0+, Critical Rule #13)
```bash
pyhwpxlib page-guard --reference original.hwpx --output filled.hwpx
# exit 0 (PASS) → done. exit 1 (FAIL) → autofit / shrink / retry.
```

## 8. JSON ↔ HWPX (v0.15.0+) — for external LLM/MCP

JSON expressivity now matches all 19 builder methods (heading, image,
header/footer, lists, footnote, equation, highlight, shapes, page_number,
page_break — full coverage).

```python
from pyhwpxlib.json_io import from_json, to_json

data = {
  "header": {"text": "Confidential"},
  "footer": {"text": "Acme"},
  "page_number": {"pos": "BOTTOM_CENTER"},
  "sections": [{
    "paragraphs": [
      {"runs": [{"content": {"type": "heading",
                              "heading": {"text": "1. Intro", "level": 1}}}]},
      {"runs": [{"content": {"type": "text", "text": "Body..."}}]},
      {"runs": [{"content": {"type": "bullet_list",
                              "bullet_list": {"items": ["a", "b", "c"]}}}]},
    ],
    "tables": [], "page_settings": {}
  }]
}
from_json(data, "out.hwpx")

parsed = to_json("out.hwpx")               # round-trip; image/footnote/
                                           # equation/shape detected
```

`RunContent.type` ∈ `text | table | heading | image | bullet_list |
numbered_list | nested_bullet_list | nested_numbered_list | footnote |
equation | highlight | shape_rect | shape_line | shape_draw_line`.
Unknown type → `ValueError` (rhwp policy: no silent skip).

## 9. CLI — validate / lint / doctor / page-guard / blueprint
```bash
# Health & rendering risks
pyhwpxlib validate <file>                          # default --mode both
pyhwpxlib validate <file> --mode strict            # OWPML spec strict (rhwp)
pyhwpxlib validate <file> --mode compat            # what Hancom accepts
pyhwpxlib lint <file>                              # rendering-risk check

# Diagnose / repair non-standard input (v0.14.0+, opt-in fix)
pyhwpxlib doctor <file>                            # report only
pyhwpxlib doctor <file> --fix                      # → <file>.fixed.hwpx
pyhwpxlib doctor <file> --fix --inplace            # overwrite

# Mandatory gate when a reference exists (v0.16.0+)
pyhwpxlib page-guard --reference REF --output OUT [--threshold N]

# Structural blueprint for understanding (v0.16.0+)
pyhwpxlib analyze <file> --blueprint --depth 1|2|3 [--json]

# Font resolution check — what the PNG preview draws each font with (v0.20.2+)
pyhwpxlib font-check <file> --json
pyhwpxlib font-check <file> --font-map fonts.json  # user override map
# status: ok (declared font installed, or NanumGothic) | alias (not installed →
#   drawn with bundled NanumGothic) | missing (resolved file absent)
# source: system | bundled | override.  Each entry also has `family`
#   (name Cairo draws with); a Latin-only font adds korean=false.
# All `alias` = preview line breaks / page count may differ from Hancom's.

# Theme management
pyhwpxlib themes list

# All commands above support --json for automation.
```

## 10. Image utilities
```python
# Insert image into existing document
from pyhwpxlib.api import insert_image_to_existing
insert_image_to_existing("doc.hwpx", "photo.png", "out.hwpx",
    width=21260, height=15000, position='end')
```

## 11. Korean 공문 / 기안문 — 행정업무운영 편람 2025 준수
```python
from pyhwpxlib.gongmun import (Gongmun, GongmunBuilder, signer,
                                validate_file, format_report)

doc = Gongmun(
    기관명="행정안전부",
    수신="수신자 참조",                  # or "내부결재"
    제목="2024년 정보공개 종합평가 계획 안내",
    본문=[
        "「공공기관의 정보공개에 관한 법률」 ...",
        ("계약 개요", [                          # nested 가./나./다.
            "계약명: ...",
            "계약 금액: ...",
        ]),
    ],
    붙임=["계획서 1부."],                        # auto "끝." marker
    발신명의="행정안전부장관",
    기안자=signer("행정사무관", "김OO"),
    결재권자=signer("과장", "박OO", 전결=True, 서명일자="2025. 9. 30."),
    시행_처리과명="정보공개과", 시행_일련번호="000", 시행일="2025. 9. 30.",
    우편번호="30112", 도로명주소="세종특별자치시 도움6로 42",
    전화="(044)205-0000", 공개구분="대국민공개",
)
GongmunBuilder(doc).save("output.hwpx")
GongmunBuilder(doc, autofit=True).save("output.hwpx")  # 1-page strict
print(format_report(validate_file("output.hwpx")))     # 10-rule check
```

Auto-applied per 편람: date `2025. 9. 20.`, item-symbol 8 levels
`1.→가.→1)→가)→(1)→(가)→①→㉮`, 2-tap indent, `VV끝.` end-marker, 발신명의
omission for internal approvals (영 §13③), grey separator, etc.

Auto-detected violations: `DATE_FORMAT`, `AUTHORITATIVE_TONE`,
`DISCRIMINATORY_TERM`, `HANGUL_COMPAT_CHAR` (㉮ etc.), `DUEUM_ERROR`,
`LOANWORD_ERROR`, `END_MARKER_MISSING`.

## 12. Preview (SVG / HTML / RenderTree / PNG)
```python
from pyhwpxlib.rhwp_bridge import RhwpEngine     # needs [preview] extra
engine = RhwpEngine()
doc = engine.load("output.hwpx")
svg  = doc.render_page_svg(0, embed_fonts=True)  # for browser embedding
html = doc.render_page_html(0)                   # lighter, tens of KB
tree = doc.get_page_render_tree(0)               # {type, bbox, children}
                                                  # use bbox to assert overflow

# PNG export (v0.17.3+) — handles the Korean-tofu pitfall automatically
from pyhwpxlib.api import render_to_png
png_path = render_to_png("output.hwpx", page=0)  # → output_preview_p0.png
# Pipeline: rhwp SVG → resolve each font-family stack to one family
# fontconfig can find → cairosvg.svg2png. The document's own font is
# used when it is installed (함초롬바탕 → "HCR Batang"); otherwise the
# bundled NanumGothic. Left as rhwp emits them the stacks render CJK
# text as tofu (□□□). render_to_png(..., force_font=True) draws
# everything in NanumGothic regardless of installed fonts (the
# pre-0.20.2 behaviour — host-independent output). Don't try
# render_page_svg(embed_fonts=True) + cairosvg — cairosvg's @font-face
# support fails for CJK even when the embedded subset is valid.
```

CLI:
```bash
pyhwpxlib png input.hwpx                          # → input_preview_p0.png
pyhwpxlib png input.hwpx --page 1 --scale 2.0    # higher DPI
pyhwpxlib png input.hwpx --json                   # machine-readable result
pyhwpxlib png input.hwpx --force-font             # NanumGothic only, ignore installed fonts
```

MCP: `hwpx_render_png(hwpx_path, output_path, page, scale, font_name, register_fonts)`.

### 12.1 Engine reuse for batch rendering (v0.18.0+)

The wasmtime Engine/Module is now cached at module level — second
`RhwpEngine()` instantiate hits the cache (~5ms instead of ~851ms cold).
For tight loops you can also pass a single engine to skip per-call
Store/Linker/Instance setup:

```python
from pyhwpxlib.api import render_to_png
from pyhwpxlib.font_resolver import FontResolver
from pyhwpxlib.rhwp_bridge import RhwpEngine

engine = RhwpEngine(font_resolver=FontResolver())  # measure = draw fonts
for path in many_files:
    render_to_png(path, engine=engine)   # 5 calls: ~70ms each instead of ~880ms
```

Effect (5 sequential calls): warm mean **70ms** vs cold **1.2s** per call —
~94% reduction. Output is byte-identical (sha256 verified).

For a single multi-page document, prefer the all-in-one batch helper:

```python
from pyhwpxlib.api import render_pages_to_png

paths = render_pages_to_png("4page.hwpx", out_dir="/tmp/out")
# Returns ["/tmp/out/4page_p0.png", ..., "/tmp/out/4page_p3.png"]
```

It (1) creates one `RhwpEngine` and reuses it across all pages,
(2) generates SVGs via `render_all_svgs_parallel`, (3) runs cairosvg
PNG conversion in a `ThreadPoolExecutor`. Output is byte-identical to
a sequential `render_to_png` loop. Speedup ~1.3× on 4-page docs (GIL
caps cairosvg parallelism); the primary win is API ergonomics.

## 13. Fill verification — check-fill (v0.18.0+)

For mid-cycle fill iteration, **don't render PNG every time** —
`render_to_png` is ~1s and ~5K response tokens. Use `check_fill` instead:
XML-level coverage check in ~10ms.

```bash
pyhwpxlib check-fill makers_test -d data.json --json
# exit 0 = is_complete (no empty fields, no leftover {{key}} or ___)
# exit 1 = something missing — JSON shows which keys
```

```python
from pyhwpxlib.templates.check_fill import check_fill
r = check_fill("makers_test", {"team_name": "테스트팀"})
print(r.is_complete, r.empty, r.placeholders)
# False, ['member_1_name', ...], ['{{notes}}']
```

MCP: `hwpx_check_fill(name, data_json)` — same interface, JSON return.

**Schema-driven** when the template is registered (compares schema fields
vs data keys). **Pattern fallback** otherwise (scans `<hp:t>` for `{{key}}`
and `___` runs). Both modes also surface residual placeholders in the
source HWPX so you know what the template still has unfilled.

**Workflow [3] gating**: middle steps use `check-fill`, only final visual
confirmation uses `render_to_png`. See `skill/hwpx-form/WORKFLOW.md` Step D.

## 14. MCP tools (Claude Code / external orchestration)

| Tool | Purpose |
|------|---------|
| `hwpx_guide` | Returns this guide |
| `hwpx_validate` / `hwpx_lint` / `hwpx_font_check` / `hwpx_page_guard` | CLI wrappers |
| `hwpx_template_workspace_list` | List registered forms (v0.17.0+) |
| `hwpx_template_context` | Restore decisions + recent_data for one form |
| `hwpx_template_log_fill` | Append a fill record |
| `hwpx_template_save_session` | log_fill + annotate in one call (v0.17.1+) |
| `hwpx_render_png` | Render an HWPX page to PNG (Korean-safe, v0.17.3+) |
| `hwpx_check_fill` | XML-level fill coverage check (~10ms, v0.18.0+) — use mid-cycle |
| `hwpx_autofit_spacing` | Remove line-end word splits by letter spacing (v0.20.0+, §15) |

## 15. Letter-spacing autofit — fix words cut at line ends (v0.20.0+)

Korean documents laid out per character break words across lines
("정산" / "기"). This adjusts letter spacing on the affected lines so the break
lands on a word boundary. No Hancom needed; needs `pyhwpxlib[lxml]`.

```python
from pyhwpxlib.autofit import autofit_spacing, detect_word_splits
detect_word_splits("doc.hwpx").summary()              # read-only
r = autofit_spacing("doc.hwpx", "out.hwpx")            # max_percent=15
r.splits_found, r.splits_fixed, r.manual_fix_needed    # report
```
```bash
pyhwpxlib autofit-spacing doc.hwpx -o out.hwpx [--report] [--dry-run]
                          [--max-percent N] [--allow-unverified] [--no-predict]
                          [--inplace] [--json]
# exit 0 = no paragraph left unadjusted, 1 = some left (see report)
```

How it decides, per paragraph that has a split in its line breaks:
- `fixed` → applied. `verified_by` says how it was verified (v0.20.1+):
  - `model` — the layout model reproduces the stored line breaks AND the
    adjusted paragraph re-wraps to the planned breaks.
  - `anchor` — the model cannot reproduce the stored breaks (old Hancom
    versions, substituted fonts) or the paragraph has items of unknown width,
    but the stored lines themselves prove the plan: the new line content is
    no wider than what Hancom fitted there, and the next chunk is no narrower
    than the chunk that overflowed.
  - `predicted` — the document has no stored linesegs (fresh `HwpxBuilder`
    output); line breaks are predicted from page / paragraph / table-cell
    widths. Single-column body and table cells only. No lineseg is written.
- `unverified` — neither check passes → NOT applied unless
  `allow_unverified=True`.
- `manual` — would need more than `max_percent` → not applied, reported.
- `unsupported` — an item of unknown width (tab, object, footnote number)
  would have to change lines, or the paragraph has an unknown element.

Paragraphs with tabs, objects, fields, footnotes or numbering are handled as
long as those items stay on their line (v0.20.1+); their elements are moved
untouched.

Rules for the LLM:
- The layout model approximates Hancom (v0.20.1: reproduces 98.7% of
  per-character paragraphs and 99.7% of per-word ones on 101 public HWPX).
  That is agreement with lines Hancom stored, not a check of the adjusted
  file in Hancom — always tell the user to check the result in Hancom Office;
  never claim the splits are gone in Hancom.
- Run it as the LAST step, after text edits / form fill — it relies on the
  line breaks Hancom stored, and any later text change invalidates them.
- Documents without stored linesegs are handled by prediction (see above);
  paragraphs it cannot predict (multi-column body, text boxes, headers,
  footnotes) are counted in `no_lineseg_paragraphs`. `.hwp` → convert first.
- Stored lineseg `horzsize` is the same on every line: it does NOT subtract
  the first-line indent nor the hanging indent of later lines.
- Typical adjustments are 3–15% on the affected line; mention it if the user
  cares about typographic evenness.
- `breakNonLatinWord="KEEP_WORD"` means per-CHARACTER breaking (names are
  inverted); splits only occur in those paragraphs.

## Common LLM mistakes — avoid

- Writing XML directly → use `HwpxBuilder`
- `\n` inside text → Whale error; split into paragraphs
- No spacing between blocks → text sticks
- Tables for narrative → only when tabular
- `from hwpx import ...` → wrong; it's `from pyhwpxlib import ...`
- Skipping `validate` / `lint` / `page-guard` → broken file delivered
- 공문 labels like '기안자: ' attached → 편람 위반; use `GongmunBuilder`
- Date `2025.9.20` (no spaces) → use `format_date()` (`2025. 9. 20.`)
- Saving form output with manual path then forgetting `save_session` → next
  session loses the decisions; use `hwpx_template_save_session`
- LLM choosing font sizes by mm to fit page → wrong domain; delegate to
  `GongmunBuilder(autofit=True)` or autofit utility (deterministic)

## Version history (recent)

| Version | Highlights |
|---------|-----------|
| **0.20.2** | PNG preview draws and measures each run with the document's own font when it is installed (was: everything in NanumGothic); NanumGothic only when it is not. `force_font=True` / `--force-font` = old behaviour. New `pyhwpxlib.font_resolver`. `font-check` now reports what the preview actually draws (status ok/alias/missing, source system/bundled/override, `family`). Faux bold for families without a bold face. |
| **0.20.1** | Autofit accuracy + coverage — layout model fixed (stored lineseg widths do not include first-line / hanging indent): reproduces 98.7% of per-character and 99.7% of per-word paragraphs (was 77% / 95%). New anchor verification from the stored lines, paragraphs with tabs / objects / fields / footnotes / numbering, and line prediction for documents without linesegs (`verified_by` = model / anchor / predicted, CLI `--no-predict`). Default mode now fixes 933 of 1,138 splits on 101 public HWPX (was 611). Still not checked in Hancom Office. |
| **0.20.0** | Letter-spacing autofit — `pyhwpxlib.autofit.autofit_spacing` / CLI `autofit-spacing` / MCP `hwpx_autofit_spacing` remove line-end word splits by adjusting letter spacing on the affected lines (width-preserving re-partition of the stored linesegs, verified by a Hancom layout model ported from kordoc, MIT). Needs `pyhwpxlib[lxml]`. On 101 public HWPX: 611 of 1,110 splits fixed by default, 994 with `--allow-unverified`. Not yet checked in Hancom Office. |
| **0.19.4** | HWP table placement — hwp2hwpx reads table numberingType/textWrap/textFlow/sz relTo/pos (treatAsChar, affectLSpacing, flowWithText, allowOverlap, vert·horz relTo & align) from the CTRL_HEADER property bits via the same `_apply_gso_layout` (was fixed TOP_AND_BOTTOM/PARA/LEFT). Synthetic corpus: 32 tables match the original HWPX on every placement attribute. |
| **0.19.3** | HWP object placement + structure-aware Markdown — hwp2hwpx reads textWrap/textFlow/horz·vert align & relTo/flowWithText/allowOverlap/sz relTo/numberingType from the GSO property bits (was hardcoded TOP_AND_BOTTOM/LEFT/COLUMN) for pictures, shapes, OLE, containers, textart, forms; `affectLSpacing` now written. `extract_markdown` (reader path) emits outline headings `#`, footnotes `[^N]`, captions, and tables in reading order. Synthetic markdown: all 26 cases 1.000. |
| **0.19.2** | HWP picture/shape captions — hwp2hwpx now converts the GSO caption (LIST_HEADER + paragraphs before SHAPE_COMPONENT) to `<hp:caption>` with side/fullSz/width/gap/lastWidth. Applies to pictures, drawing shapes, OLE and containers; a shape's caption is no longer mistaken for its drawText. Benchmark synthetic HWP text 95.2→100. |
| **0.19.1** | HWP footnote/endnote contents — hwp2hwpx now converts 'fn  '/'en  ' controls to `<hp:footNote>`/`<hp:endNote>` with their subList paragraphs (was: settings only, contents dropped). Benchmark synthetic HWP footnotes 0→100%. Floating-picture captions on HWP input still pending. |
| **0.19.0** | HWP 5.0 read support — `extract_text`/`extract_markdown`/`extract_html`/`HwpxDocument.open`/`convert_hwpx_to_html` and CLI `hwpx2html`/`text` accept .hwp directly (magic-byte detection, auto hwp2hwpx temp conversion; `pip install pyhwpxlib[hwp]` for olefile). Benchmark public HWP 93: text 98.6 / order 99.7. Known limits on HWP input: footnote contents and floating-picture captions are lost in conversion. |
| **0.18.6** | Caption + reading order — object `<hp:caption>` text now emitted as `<p class="caption">` (tables: side TOP before / BOTTOM after; pictures: right after the image); floating pictures (`treatAsChar="0"`) move after the paragraph text so sentences are not interrupted. HTML converter only. |
| **0.18.5** | HTML headings + footnotes — outline paragraphs (개요 N / Outline N style, or paraPr heading type=OUTLINE) now render as `<h1>`–`<h6>`; footnotes/endnotes emit inline `<sup>` markers plus a `<section class="footnotes">` list (were dropped). Benchmark synthetic: headings 0→100%, footnotes 0→100%. HTML converter only. |
| **0.18.4** | Merged-cell read fix — reader & HTML converter now read `<hp:cellSpan>` child element (was: tc attributes, always 1), so colspan/rowspan survive `extract_html`/`extract_markdown`/`HwpxDocument.open`; reader `col` index corrected. Benchmark-reported (table cell position 82.5% → merged headers preserved). |
| **0.18.3** | MCP entry-point fix — `python -m pyhwpxlib.mcp_server` now works (added missing `__main__.py`). Standard Claude Desktop / Cursor MCP configs work without `.server` suffix. License-doc cleanup. |
| **0.18.2** | License declaration — PolyForm Noncommercial 1.0.0 + Apache 2.0 (dual). No code changes; byte-identical to 0.18.1. Personal/academic/non-profit free; any commercial use (incl. small teams, freelancers) requires commercial license. Commercial inquiries: ratiertm@gmail.com |
| **0.18.1** | 표 자동 페이지 넘기기 — `add_table(page_break="CELL"|"TABLE"|"NONE", repeat_header=False)` 노출 (Hancom UI "여러 쪽 지원" / "제목 줄 반복"). Builder/api/writer 3-layer forward. 8 신규 단위 테스트. 자간 자동조정은 0.19.0으로 deferred. |
| **0.18.0** | render-perf-opt — wasmtime Engine/Module module-level cache (warm `render_to_png` 1.2s→70ms, -94%) + `_TextMeasurer` LRU + `_register_bundled_fonts` guard + `render_to_png(*, engine=)` DI + new `pyhwpxlib check-fill` CLI / MCP `hwpx_check_fill` (~10ms XML-level verify) + MCP docstring compression (-45%) + Workflow [3] Step D gating (mid: check-fill / final: PNG). All output byte-identical to 0.17.3 (sha256 verified). |
| **0.17.3** | PNG export — `pyhwpxlib.api.render_to_png()` + CLI `pyhwpxlib png` + MCP `hwpx_render_png`. Bypasses cairosvg `@font-face` CJK limitation by font-family substitution to bundled NanumGothic |
| 0.17.2 | docs — built-in LLM guide refreshed (was stuck at v0.10.0) covering 0.13.3–0.17.1 features |
| 0.17.1 | font-check `--font-map` + ok/alias/fallback/missing precision + lazy wasmtime fix + MCP `hwpx_template_save_session` |
| **0.17.0** | Workspace persistence — `template add/annotate/context/log-fill/install-hook` + outputs/decisions.md/history.json |
| 0.16.1 | Default fonts → 나눔고딕 (SIL OFL) for license safety |
| **0.16.0** | `page-guard` mandatory gate + `analyze --blueprint` + Critical Rules #10–#13 |
| 0.15.0 | JSON 19/19 builder methods (full expressivity, opt-A) |
| **0.14.0** | rhwp alignment — silent-fix opt-in, `doctor`, `validate --mode strict\|compat\|both` |
| 0.13.4 | auto_schema cellSpan-aware grid + row-group label + `template diagnose` |
| 0.13.3 | Template workflow (XDG hierarchy) — `add/fill/show/list` |
| 0.13.0 | Korean official-document standard fonts/sizes/margins |
"""


def print_guide():
    print(GUIDE)
