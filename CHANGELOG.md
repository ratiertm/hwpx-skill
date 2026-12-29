# Changelog

All notable changes to pyhwpxlib are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## Unreleased

### Fixed

- The `preview` and `all` extras now install `cairosvg`, which the PNG
  preview (`render_to_png`, `pyhwpxlib png`) needs. Before,
  `pip install "pyhwpxlib[preview]"` left `pyhwpxlib png` failing with
  "render_to_png requires cairosvg".

- Legacy harness (`hwpx-harness/agent-harness`, `cli-anything-hwpx`):
  a fresh install failed on `document new` and `convert`, because it
  pulled `python-hwpx` 7.x from PyPI while the code needs the
  `ratiertm/python-hwpx` fork. The dependency now points at that fork,
  pinned to a commit. `structure code-block`, `nested-bullet-list`,
  `nested-numbered-list` and Markdown conversion fall back to plain
  paragraphs where the fork lacks the native method;
  `table set-gradient` reports that it is unavailable.

### Docs

- `README.md`: installation and quick start now describe `pyhwpxlib`
  (`pip install pyhwpxlib`); the `cli-anything-hwpx` sections are marked
  as the legacy harness with its real path.
- `README_KO.md`: the CLI section listed commands the `pyhwpxlib` CLI
  does not have (`document new`, `style add`, ...) and `unpack` / `pack`
  without `-o`. Both now show commands that run.

---

## 0.20.2 — 2026-12-28

> **PNG preview uses the document's own fonts.**

### Changed

- PNG preview (`render_to_png`, `render_pages_to_png`, `pyhwpxlib png`, MCP
  `hwpx_render_png`) no longer replaces every font with NanumGothic. Each run
  is drawn — and measured — with the document's own font when fontconfig has
  it installed (`함초롬바탕` → `HCR Batang`, `맑은 고딕` → `Malgun Gothic`), and
  with NanumGothic only when it does not. On a host without the document's
  fonts the drawn output is as before. New module `pyhwpxlib.font_resolver`
  (`FontResolver`, `rewrite_svg_fonts`), `RhwpEngine(font_resolver=...)`.
- `font_name` / `--font` is now the fallback family rather than the family
  for everything. `force_font=True` / `--force-font` restores the old
  behaviour for output that must not depend on the host's fonts.
- Bold text in a family without a bold face is thickened with a thin stroke
  (Cairo does not synthesize bold).
- `pyhwpxlib font-check` reports what the PNG preview draws each declared
  font with, using the same resolver. `status` is `ok` (the font is
  installed, or is NanumGothic), `alias` (not installed — drawn with bundled
  NanumGothic) or `missing`; `source` is `system`, `bundled` or `override`
  (was `map` / `override` / `fallback`); each entry gains `family`. The
  `fallback` status is no longer reported. `--font-map` is unchanged.

### Fixed

- Measuring and drawing could use different fonts in the PNG path (a
  `맑은 고딕` run was measured with the platform gothic but drawn with
  NanumGothic). Both now come from the same resolver.

---

## 0.20.1 — 2026-12-24

> **Letter-spacing autofit: accuracy and coverage.**

### Fixed

- Layout model: the line width Hancom stores (`lineseg horzsize`) is the
  same on every line — it subtracts neither the first-line indent nor the
  hanging indent of later lines. 0.20.0 used it as-is, so paragraphs with a
  hanging indent wrapped too wide. Lines now get `engine.line_capacity`
  (first line minus indent, later lines minus hanging indent), read from the
  new `ParaGeom.margin_left / margin_right / intent`.
  Agreement with Hancom's stored line starts on 101 public HWPX: per-character
  paragraphs 77.3% → 98.7%, per-word paragraphs 95.5% → 99.7%
  (휴먼명조 59% → 96%, 한양신명조 49% → 100%).
- A trailing lineseg pointing at the paragraph end is ignored and kept.

### Added

- **Anchor verification.** When the model cannot reproduce the stored lines
  (old Hancom versions, substituted fonts) or the paragraph has items of
  unknown width, the stored lines themselves are the evidence: the plan is
  accepted when each new line is no wider than the content Hancom fitted on
  that line and the next chunk is no narrower than the chunk that overflowed
  (effective widths, incl. `condense`). On paragraphs where both checks
  apply, 438 of 441 anchor passes are also model passes (99.3%).
- **Paragraphs with tabs, objects, fields, footnotes, numbering.** The
  paragraph model is now a list of items (extended controls, objects and tabs
  count 8 UTF-16 units). Items of unknown width are fine as long as they stay
  on their line; a plan that would move one, or change a line containing a
  tab, is dropped. Only runs whose spacing changes are rebuilt, and their
  non-text elements are moved untouched.
- **Documents without stored linesegs** (fresh `HwpxBuilder` output): line
  widths are computed from page / paragraph / table-cell geometry
  (`autofit/geometry.py`; matches stored widths for 98.7% of body and 97.5%
  of cell paragraphs) and line breaks are predicted (98.9% of multi-line
  paragraphs match Hancom). Single-column body and table cells only; no
  lineseg is written. `autofit_spacing(..., predict_lines=True)`, CLI
  `--no-predict`.
- `ParaResult.verified_by` (`model` / `anchor` / `predicted`) and
  `fixed_by_*` counts in the report; shown by `--report`.

### Measured (101 public HWPX, 1,138 line-end word splits)

- Default mode: 611 → 933 fixed (82%); with `--allow-unverified` 1,019;
  119 over the 15% limit. No errors; document text, element counts and
  validation results unchanged.

### Known limits

- Still not checked in Hancom Office: the percentages are agreement with
  lines Hancom stored, not a check of the adjusted files.
- Without stored linesegs, paragraphs in multi-column bodies, text boxes,
  headers/footers and footnotes are not predicted.
- Few corpus paragraphs with splits contain tabs or objects (36), so that
  path is lightly exercised.

## 0.20.0 — 2026-12-24

> **Letter-spacing autofit.** Remove words cut at line ends ("정산" / "기") by
> adjusting letter spacing — without Hancom Office.

### Added

- `pyhwpxlib.autofit` package (needs the `lxml` extra):
  `autofit_spacing(input, output, max_percent=15, allow_unverified=False,
  dry_run=False)` and `detect_word_splits(path)` → `AutofitReport`.
- CLI `pyhwpxlib autofit-spacing INPUT [-o OUT] [--inplace] [--max-percent N]
  [--allow-unverified] [--dry-run] [--report] [--json]` (exit 1 when a
  paragraph with a split was left unadjusted).
- MCP tool `hwpx_autofit_spacing`.
- Method — width-preserving re-partition: line boundaries that fall inside a
  word in the stored `<hp:lineseg>` are moved to a word boundary (pull the
  tail up when the head is at least as long, otherwise push the head down;
  kinsoku characters travel with the word), and each affected line gets the
  smallest letter-spacing change that keeps its new content within the width
  of the content Hancom originally put on that line. Runs are split per line
  with cloned `charPr` entries; lineseg `textpos` is updated.
- Verification by a Hancom layout model ported from
  [kordoc](https://github.com/chrisryugj/kordoc) 4.25.41 (MIT): character
  widths with Hancom's integer arithmetic, 181 font width tables, kinsoku and
  line-wrap simulation (`autofit/metrics.py`, `wrap.py`, `styles.py`,
  `kordoc_width_tables.json.gz`, `LICENSE.kordoc`). A paragraph is changed by
  default only when the model reproduces its stored line breaks and the
  adjusted paragraph re-wraps to the planned breaks.

### Measured (101 public HWPX press releases, Hancom's stored linesegs as truth)

- Layout model reproduces every line start in 77.3% of per-character
  paragraphs and 95.5% of per-word paragraphs.
- 1,110 line-end word splits: 611 fixed by default, 994 with
  `--allow-unverified`, 116 over the 15% limit. No errors, document text
  unchanged, validation results unchanged, no new textpos overflow.

### Known limits

- Not yet checked in Hancom Office — the model is an approximation; verify
  the output visually.
- Documents whose stored line breaks do not match the model (old Hancom
  versions, substituted fonts) are all `unverified`.
- Paragraphs with tabs, objects, fields, footnotes or numbering, and
  documents without stored linesegs (fresh `HwpxBuilder` output) are skipped
  and reported.
- `breakNonLatinWord` names are inverted in Hancom HWPX: `KEEP_WORD` breaks
  per character, `BREAK_WORD` per word.

## 0.19.4 — 2026-12-24

> **HWP table placement.** Tables now get their placement from the HWP
> property bits, like pictures and shapes since 0.19.3.

### Fixed

- hwp2hwpx used fixed table placement (textWrap TOP_AND_BOTTOM,
  horzRelTo PARA, horzAlign LEFT, numberingType TABLE, flowWithText =
  treatAsChar). The table CTRL_HEADER shares the common object property
  layout, so `_build_table_object` now calls `_apply_gso_layout`.
- Checked against ground truth: all 32 tables in the synthetic corpus
  match the original HWPX on every placement attribute. On 108 real HWP
  files (1,090 tables): no conversion errors, strict validation
  unchanged. 805 tables keep the old values; changes are mostly
  horzRelTo COLUMN (205), numberingType NONE (31), textWrap SQUARE (12)
  and flowWithText on floating tables.

## 0.19.3 — 2026-12-24

> **HWP object placement and structure-aware Markdown.**

### Fixed

- hwp2hwpx hardcoded object placement (textWrap TOP_AND_BOTTOM,
  horzAlign LEFT, horzRelTo COLUMN, flowWithText 0, allowOverlap 1).
  New `_apply_gso_layout` reads the GSO CTRL_HEADER property bits
  (treatAsChar, affectLSpacing, vert/horz relTo and align, flowWithText,
  allowOverlap, width/height relTo, protect, textWrap, textFlow,
  numberingType) for pictures, drawing shapes, OLE, containers, textart
  and form objects. affectLSpacing was read from the wrong bit (0x02 →
  0x04). Tables keep fixed placement for now.
- The section writer never emitted `affectLSpacing` (looked up
  `affect_l_spacing`, model field is `affect_line_spacing`).
- Checked on 108 real HWP files: no conversion errors, strict validation
  unchanged (78/108); 87 of 696 objects now keep their own wrap mode.

### Changed

- `extract_markdown` (reader path) now emits outline headings as
  `#`…`######` (header.xml outline style / paraPr heading OUTLINE — no
  font-size heuristic), footnotes/endnotes as `[^N]` markers plus
  `[^N]: text` at the end, table captions (before for side=TOP, else
  after), picture/shape captions after the paragraph text, and tables at
  their anchor paragraph in reading order instead of at the end of the
  section (same table set as before, including nested and text-box
  tables).
- New reader fields: `HwpxParagraph.heading_level / tables / captions /
  notes`, `HwpxRun.notes`, `HwpxTable.caption / caption_side`,
  `HwpxNote`. `extract_text` and `HwpxParagraph.text` are unchanged.
- Benchmark checker on the synthetic corpus via `extract_markdown`:
  all 26 HWP/HWPX cases score 1.000 (headings 0 → 1, footnotes 0 → 1,
  case 13 text 0.667 → 1).

## 0.19.2 — 2026-12-24

> **HWP picture/shape captions.** The hwp2hwpx converter now emits
> `<hp:caption>` for graphic objects that carry a caption.

### Fixed

- hwp2hwpx dropped GSO captions: the caption LIST_HEADER and its
  paragraphs (stored between the GSO CTRL_HEADER and SHAPE_COMPONENT)
  were ignored. Added `_attach_caption` — reads caption side (L/R/T/B),
  fullSz, width, gap and lastWidth, and builds the subList paragraphs.
  Applied to pictures, drawing shapes, OLE objects and containers.
- Caption records are now split off before dispatch, so a drawing shape
  with a caption no longer has the caption taken as its drawText.
- Benchmark: synthetic HWP text 95.2 → 100 (case 13_floating_caption
  0.667 → 1.0); every synthetic HWP metric is now 100. Public HWPX/HWP
  scores unchanged.

### Known limits

- Picture placement on HWP input still uses fixed values
  (textWrap TOP_AND_BOTTOM, horzAlign LEFT, horzRelTo COLUMN) instead of
  the GSO property bits, so floating pictures may sit in a different
  place than in the original.

## 0.19.1 — 2026-12-24

> **HWP footnote/endnote contents.** The hwp2hwpx converter now emits
> `<hp:footNote>`/`<hp:endNote>` controls with their content paragraphs.

### Fixed

- hwp2hwpx converted footnote *settings* (FootNotePr) but dropped the
  footnote/endnote *contents*: the `'fn  '`/`'en  '` CTRL_HEADER and the
  inline control char 17 were not dispatched. Added `_build_note_object`
  (FootNote/EndNote + subList paragraphs, same pattern as header/footer)
  and included char 17 in both ctrl-processing gates
  (`needs_ctrl_processing`, `has_table` in `_build_runs_with_secpr` —
  the second gate was why anchor paragraphs bypassed the ctrl-aware
  run builder).
- Benchmark: synthetic HWP footnotes 0% → 100% (with 0.18.5's HTML
  footnote output). Floating-picture captions on HWP input remain
  unconverted (tracked separately).

## 0.19.0 — 2026-12-24

> **HWP 5.0 read support.** The read paths now accept binary .hwp files
> directly: `extract_text` / `extract_markdown` / `extract_html` /
> `HwpxDocument.open` / `convert_hwpx_to_html`, and the CLI
> `hwpx2html` / `text` subcommands. Install with
> `pip install pyhwpxlib[hwp]` (adds `olefile`).

### Added

- `pyhwpxlib/hwp_compat.py`: detects HWP 5.x by OLE2 magic bytes (not
  extension) and converts to a temporary HWPX via the existing
  `hwp2hwpx` port before parsing; the temp file is removed afterwards.
  `HwpxDocument.open` and `convert_hwpx_to_html` route through it.
- New optional dependency extra `hwp = ["olefile>=0.46"]` (also in
  `all`). Without olefile, HWPX behavior is unchanged and HWP input
  raises ImportError with install guidance.
- Tests: `tests/test_hwp_read_support.py` (5 cases; HWP-file cases are
  gated on `HWP_BENCH_CORPUS`).

### Benchmark (hwp-parser-bench, measured locally)

- Public HWP 93/93 converted without failures: text 98.6 / order 99.7
  / 123ms (unhwp 98.6, rhwp-python 98.9, kordoc 99.6).
- Synthetic HWP: tables and headings 100%.

### Known limitations (HWP input only)

- The hwp2hwpx conversion currently converts footnote *settings* but
  not footnote *contents*, and drops floating-picture captions
  (synthetic HWP footnotes 0%, `13_floating_caption` text 0.667).
  HWPX input is unaffected. Planned as a follow-up.

## 0.18.6 — 2026-12-24

> **Captions + floating-object reading order.** `convert_hwpx_to_html` /
> `extract_html` now keep sentences intact around floating pictures and
> emit object captions.

### Added

- **Captions**: an object's direct `<hp:caption>` text was dropped.
  It is now emitted as `<p class="caption">` — for tables before the
  table when `side="TOP"`, after it otherwise; for pictures right
  after the image. `.caption` CSS added to the HTML template.

### Fixed

- **Reading order**: a floating picture (`<hp:pos treatAsChar="0">`)
  anchored mid-paragraph was emitted *before* the paragraph text.
  Floating pictures (with their captions) now follow the paragraph
  text, so an anchored-mid-sentence image no longer precedes the
  sentence it interrupts. Inline pictures (`treatAsChar="1"`) keep
  their position. Benchmark (hwp-parser-bench) synthetic
  `13_floating_caption`: text 0.667 → 1.000; with 0.18.4/0.18.5 this
  completes the gaps the 12-parser benchmark surfaced.
- New tests: `tests/test_caption_reading_order.py` (5 cases).

## 0.18.5 — 2026-12-24

> **HTML heading structure + footnotes.** `convert_hwpx_to_html` /
> `extract_html` now emit `<h1>`–`<h6>` for outline paragraphs and
> include footnote/endnote text (inline `<sup>` marker + a
> `<section class="footnotes">` list at the end of the document).

### Added

- **Heading structure**: paragraphs whose `styleIDRef` points to a
  "개요 N"/"Outline N" PARA style, or whose `paraPrIDRef` points to a
  paraPr with `<hh:heading type="OUTLINE" level="N">`, are rendered as
  `<hN>` (clamped to h6). The old font-size heuristic stays as a
  fallback for documents without outline styles.
- **Footnotes/endnotes**: `<hp:ctrl><hp:footNote>`/`<hp:endNote>` were
  silently dropped. Their text is now collected, an inline
  `<sup class="footnote-ref">N)</sup>` marker is placed at the anchor
  position, and the contents are emitted in document order inside
  `<section class="footnotes">` at the end.
- Benchmark (hwp-parser-bench synthetic corpus): headings 0% → 100%,
  footnotes 0% → 100%. Scope: HTML converter only; `extract_markdown`
  (reader-based) is unchanged.
- New tests: `tests/test_heading_footnote_html.py` (6 cases; set
  `HWP_BENCH_CORPUS` to also verify against the benchmark's synthetic
  corpus).

## 0.18.4 — 2026-12-24

> **Merged-cell read fix.** Reader and HTML converter now honor
> `<hp:cellSpan>` when reading tables, so merged cells (colspan/rowspan)
> survive `extract_html` / `extract_markdown` / `HwpxDocument.open`.

### Fixed

- `html_converter.py` and `reader.py` read `colSpan`/`rowSpan` from the
  `<hp:tc>` **attributes**, which the HWPX standard (and our own writer)
  never sets — merge info lives in the `<hp:cellSpan>` **child element**.
  Result: every cell parsed as span 1, `colspan`/`rowspan` missing from
  HTML output, and `col_idx` accumulation drifting in the reader. A
  two-tier header like `2025년`/`2026년` (each spanning 2 columns)
  collapsed so the second-year header shifted left — an LLM reading the
  output would attribute H2 values to the wrong year.
  Both paths now read the `<hp:cellSpan>` child first and fall back to
  the tc attributes for non-standard variant files.
  Reported indirectly via the AI Dev blog's 12-parser HWP benchmark
  (2026-12-04), where pyhwpxlib 0.18.3 scored 82.5% on table cell
  position / 55.5% on exact table match despite 100% content retention.
- New regression tests: `tests/test_merged_cell_span.py` (writer emits
  `cellSpan` child; reader parses colspan + rowspan + corrected `col`
  index; HTML output contains `colspan`/`rowspan`).

## 0.18.3 — 2026-05-10

> **MCP entry-point fix.** No behavior changes beyond the new entry point
> for `python -m pyhwpxlib.mcp_server`.

### Fixed

- `python -m pyhwpxlib.mcp_server` previously failed with
  `'pyhwpxlib.mcp_server' is a package and cannot be directly executed`
  because the package had no `__main__.py`. Added a 2-line `__main__.py`
  that delegates to `server.mcp.run()`. Standard Claude Desktop / Cursor /
  generic MCP-client config now works:
  ```json
  "hwpx": {
    "command": "python",
    "args": ["-m", "pyhwpxlib.mcp_server"]
  }
  ```

### Docs

- Commercial-inquiry contact unified to `ratiertm@gmail.com` across
  `LICENSE.md` / `README.md` / `README_KO.md` / `CHANGELOG.md`.
- License narrative simplified — the project ships under PolyForm
  Noncommercial 1.0.0 + Apache 2.0 (dual) as a single, retroactively
  unified statement across all user-facing docs.

### Compatibility

- 0.18.2 ↔ 0.18.3 byte-identical for everything except the new
  `__main__.py` (1 file added) and the version string.

### Commercial inquiries

ratiertm@gmail.com

---

## 0.18.2 — 2026-05-10

> **License declaration update.** No code changes; byte-identical to 0.18.1.

### Licensing

- `LICENSE.md` declares **PolyForm Noncommercial 1.0.0** (with Apache 2.0
  dual-license retained for 3 derived files: `hwp2hwpx.py`, `hwp_reader.py`,
  `value_convertor.py`).
- `pyproject.toml` `license` field is now PEP 639 SPDX expression:
  `LicenseRef-PolyForm-Noncommercial-1.0.0 AND Apache-2.0`.

### Policy summary

- Personal / academic / non-profit / non-commercial open-source: **Free**
- Any commercial use (regardless of team size, including freelancers and
  internal use): **Commercial license required**
- Source available — view, study, modify under noncommercial terms
- Commercial inquiries: ratiertm@gmail.com

### Compatibility

- No code or API changes — `pyhwpxlib==0.18.1` and `pyhwpxlib==0.18.2`
  produce byte-identical outputs.
- Test count: **189** (no test changes).

---

## 0.18.1 — 2026-05-06

> **표 자동 페이지 넘기기.** Hancom UI의 "여러 쪽 지원" / "제목 줄 반복"
> 옵션을 builder API로 노출. 새 keyword-only 파라미터만 추가, 기존 호출자
> 무영향.

### Added

- `HwpxBuilder.add_table(..., page_break="CELL"|"TABLE"|"NONE",
  repeat_header=False)` (keyword-only). 동일 파라미터가 `pyhwpxlib.api.add_table()`
  과 `pyhwpxlib.writer.shape_writer.build_table_xml()` 에도 forward 된다.
  - `page_break="CELL"` (default) — 행 단위 분할, 다음 페이지로 흐름.
  - `page_break="TABLE"` — 표가 1페이지에 안 들어가면 통째 다음 페이지로.
  - `page_break="NONE"` — 분할 금지 (overflow 시 잘림).
  - `repeat_header=True` — 0행을 매 페이지 상단에 자동 반복.
- `tests/test_table_pagebreak.py` (8 cases) — 단위 + builder end-to-end +
  default 보존 + 잘못된 값 ValueError 검증.

### Internal

- `pyhwpxlib/writer/shape_writer.py::build_table_xml`: 하드코딩된
  `pageBreak="CELL" repeatHeader="0"` 제거, 새 keyword 파라미터에서 emit.
  잘못된 `page_break` 값은 `ValueError` 발생 (silent skip 금지 — Critical Rules 정책).

### Compatibility

- 0.18.0 호출자 무수정 동작 (default 값이 기존 하드코딩과 동일).
- 새 keyword args 는 keyword-only (positional 호출 영향 0).
- Test count: 189 → **197** (+8).

### Verification limits

- Whale 뷰어는 `pageBreak`/`repeatHeader` 시각 반영 안 함 (한컴 한정 기능).
- pyhwpxlib는 XML attribute 정확성만 보장. 실제 페이지 분할/헤더 반복 시각
  확인은 한컴오피스에서 직접 열어보세요 (Critical Rule #12 reference fidelity).

### Deferred

- `from_json` 의 table action에 `page_break`/`repeat_header` 노출 — `Section.tables`
  schema 확장 필요. 별도 사이클.
- 자간 자동조정 (line-end 단어 분할 방지) — Hancom의 권위 있는 레이아웃에
  의존하는 기능. 0.19.0 PDCA cycle에서 architecture 결정 후 구현.

---

## 0.18.0 — 2026-05-05

> **render-perf-opt.** Caching layer + XML-level fill verification +
> workflow gating. Cuts 5-page fill-and-verify cycle compute by 83%
> and MCP tool-list response by 45%, all with byte-identical PNG output
> (sha256 anchor verified). PDCA-driven cycle (Plan/Design/Do/Check/Act).

### Added

- `pyhwpxlib.templates.check_fill(name, data) -> CheckResult` —
  schema-driven (when registered) or pattern-fallback fill verification
  in ~10ms. Returns `filled / empty / placeholders / schema_used /
  is_complete`. No rendering.
- CLI: `pyhwpxlib check-fill <name> -d data.json [-o report.json] [--json]`.
  Exit 0 when complete, 1 when any field empty or `{{key}}`/`___`
  placeholder remains. Use mid-cycle instead of `pyhwpxlib png`.
- MCP tool: `hwpx_check_fill(name, data)` — same payload as CLI.
- `render_to_png(*, engine=None)` keyword-only DI parameter. When the
  caller supplies a pre-built `RhwpEngine`, no new engine is constructed
  inside the call (saves Store/Linker/Instance setup in batch loops on
  top of the new Engine cache).
- `pyhwpxlib.api.render_pages_to_png(hwpx_path, out_dir=None, *, scale=1.2,
  font_name="NanumGothic", register_fonts=True, max_workers=None)` —
  multi-page batch renderer that combines (1) shared `RhwpEngine` (created
  once, reused across pages — sits on top of the module-level Engine cache),
  (2) `render_all_svgs_parallel` for SVG generation, (3) parallel
  `cairosvg.svg2png` via `ThreadPoolExecutor`. Output is byte-identical to
  a sequential `render_to_png` loop (asserted by
  `test_render_pages_to_png_byte_identical`). Speedup is workload-dependent
  (~1.3× on 4-page documents under Python's GIL); the primary win is API
  ergonomics — one call for "render all pages", no per-page loop.
- `scripts/bench_render.py` — 5-run sequential benchmark reporting cold
  / warm mean / p50 / p95 + LRU stats + sha256 anchor verification.
- `tests/test_text_measurer_cache.py`, `tests/test_render_consistency.py`,
  `tests/test_check_fill.py` — 21 new tests (engine singleton, PID
  fork-detection, LRU hits, font-register guard, DI tripwire, byte-identical
  regression for default/DI/serial-vs-parallel paths, schema/pattern
  check_fill paths, CLI exit codes).

### Performance (5 sequential `render_to_png`, byte-identical PNG)

- `RhwpEngine()` instantiate: 851ms → ~5ms warm (-99%).
- `render_to_png` warm mean: 879ms → 72ms (-92%).
- 5-cycle fill-and-verify compute estimate: ~6s → ~1s (-83%).
- MCP `tools-list` response: 7,841 → 4,300 chars (-45%) while
  preserving `Example:` lines in every retained docstring.

### Internal

- `pyhwpxlib/rhwp_bridge.py`:
  - Module-level `_ENGINE_CACHE: dict[wasm_path, (Engine, Module)]`
    with `_ENGINE_CACHE_PID` fork-safety guard. `RhwpEngine.__init__`
    now reuses the cached pair instead of compiling WASM per instance.
    Per-call `Store` / `Linker` / `Instance` remain isolated.
  - Module-level `@functools.lru_cache(maxsize=4096)
    _measure_text_cached(font_path, size_int, text, is_bold)` — pure
    function, thread-safe via stdlib. `_TextMeasurer.measure` delegates.
  - Lazy `wasmtime` import preserved from 0.17.1.
  - `RhwpDocument.render_all_svgs_parallel(*, embed_fonts=False,
    max_workers=None)` — bonus thread-pool batch SVG renderer (WASM
    serialised via lock, font embedding parallelised). Out of the
    primary scope but verified byte-equal to serial output by
    `test_parallel_svg_equals_serial`.
- `pyhwpxlib/api.py`:
  - Module-level `_FONTS_REGISTERED` / `_FONTS_REGISTERED_DIR` monotonic
    flag. Second `_register_bundled_fonts()` with the same dir is a true
    no-op (no filesystem stat).
  - `render_to_png(...)` accepts the new keyword-only `engine=`
    parameter.
- `pyhwpxlib/mcp_server/server.py`:
  - Tool docstrings compressed for `hwpx_template_save_session`,
    `hwpx_render_png`, `hwpx_template_context`,
    `hwpx_template_workspace_list`, `hwpx_template_log_fill`,
    `hwpx_check_fill`, `hwpx_build`, `hwpx_build_step`,
    `hwpx_build_preset`, `hwpx_fill_form`, `hwpx_analyze_form`,
    `hwpx_guide` — "2-3 sentences + 1 example" pattern.

### Docs

- `pyhwpxlib/llm_guide.GUIDE` v0.17.3 → **v0.18.0**: new §12.1 (engine
  reuse for batch rendering) and §13 (check-fill). Workflow router
  gains "Verify form fill is complete" and "Render N pages efficiently"
  rows. Version-history row updated. CLAUDE.md "Release checklist"
  step 3 fully satisfied (no GUIDE drift this cycle, unlike 0.10.0-0.17.1).
- `skill/SKILL.md` Versions table + Quick Reference (3 new rows for
  check-fill CLI, MCP, and `render_to_png(engine=)` DI).
- `skill/hwpx-form/WORKFLOW.md` Step D rewritten as a gating policy
  with concrete commands, rationale, and an explicit anti-pattern.

### Compatibility

- Existing 0.17.x callers (no `engine=`) see only a perf delta — output
  is byte-identical (sha256 anchor verified by
  `tests/test_render_consistency.py` against
  `Test/output/template_fill_makers.hwpx`,
  `d4501eeed09bc3d4d6c45a887523fdec913f428bdfee18f3e8c2570a793f2c05`).
- New keyword `engine=` is optional and keyword-only; positional call
  sites unaffected.
- Test count: 167 → **189** (+22 new across 3 test files).

---

## 0.17.3 — 2026-05-05

> **PNG export.** New API + CLI + MCP for rendering an HWPX page to PNG.
> Solves the long-standing Korean-tofu (□□□) problem when going through
> `cairosvg`. Triggered by a real user-reported workaround.

### Added

- `pyhwpxlib.api.render_to_png(hwpx_path, output_path=None, *, page=0,
  scale=1.2, font_name="NanumGothic", register_fonts=True)`. Pipeline:
  RhwpEngine SVG → regex-substitute every `font-family` → cairosvg.
  Idempotent fontconfig registration of bundled NanumGothic on first
  call. Returns the output PNG path.
- CLI: `pyhwpxlib png <input> [-o OUT] [--page N] [--scale N]
  [--font NAME] [--no-register-fonts] [--json]`.
- MCP tool: `hwpx_render_png(hwpx_path, output_path, page, scale,
  font_name, register_fonts)` returning `{"ok": true, "output": ...}`
  or `{"ok": false, "error": ...}`.

### Documented (no behavior change)

- `pyhwpxlib.rhwp_bridge._embed_fonts_in_svg` — docstring expanded.
  The function works correctly (subsetted TTFs include the right CJK
  glyphs); the limitation is downstream in cairosvg's `@font-face`
  data-URL handling for CJK. `embed_fonts=True` remains useful for
  browser / HTML embedding; for PNG export, `render_to_png` is the
  correct path.
- `RhwpDocument.render_page_svg` — caveat note added.

### Why this matters

- Form-fill workflow Step A (preview → analyze) and Step D (verify
  after fill) both depend on correct PNG rendering. Without this,
  Korean text rendered as tofu in headless / sandboxed PNG flows even
  though browsers showed it correctly.
- Single-call API removes the per-project workaround burden.

### Tests

- `tests/test_render_png.py` — 8 cases (T-PNG-01..08): API default
  output, default-path resolution, out-of-range page, missing input,
  CLI happy path, CLI error path, MCP happy path, MCP error path.
- All gated on `[preview]` extra + `cairosvg` availability so minimal
  CI envs skip cleanly.
- Total: 159 → **167 PASS**.

### Compatibility

Fully backward compatible. New surface only; no existing API touched.
Requires `[preview]` extra + `cairosvg` for the new path; absence
raises a clear `ImportError` with the exact `pip install` command.

---

## 0.17.2 — 2026-05-04

> **Docs patch.** No code change. Refreshes the built-in LLM
> quick-reference guide (`pyhwpxlib.llm_guide.GUIDE`) which was
> last updated for v0.10.0.

### Changed

- `pyhwpxlib.llm_guide.GUIDE` rewritten end-to-end (232 → 349 lines).
  This string is what the MCP `hwpx_guide()` tool returns, so the
  refresh propagates to every Claude Code / external orchestration
  client that calls it. Coverage now includes:
  - Template workflow (v0.13.3+) — `add` / `fill` / `show` / `list`
  - rhwp alignment (v0.14.0) — silent-fix opt-in, `doctor`,
    `validate --mode strict|compat|both`
  - JSON 19/19 builder coverage (v0.15.0)
  - `page-guard` mandatory gate + `analyze --blueprint` (v0.16.0)
  - Critical Rules #10–#13 (intent rules) elevated to top of guide
  - NanumGothic OFL default fonts (v0.16.1)
  - Workspace persistence Step 0 → Step G (v0.17.0)
  - `font-check --font-map`, ok/alias/fallback/missing taxonomy,
    `hwpx_template_save_session` MCP tool (v0.17.1)
- Added a workflow router table at the top so users with one-line
  intents ("fill this form", "convert .hwp") see the right section
  immediately.
- Added a recent-version-history table at the bottom of the guide.

### Removed

- `skill/chatgpt_hwpx_guide.md` (a ChatGPT-onboarding companion that
  also lived behind `hwpx_guide()`'s file lookup branch). Stale
  since v0.7.5; superseded by the in-process built-in. The MCP tool
  now reads `llm_guide.GUIDE` directly without a filesystem probe.

### Compatibility

Pure docs / built-in resource update. No public API change.

---

## 0.17.1 — 2026-05-04

> **Patch.** Quiet bug fix in the font-resolution path + two additive
> CLI/MCP improvements built on top.

### Fixed

- **`pyhwpxlib.rhwp_bridge` no longer hard-requires `wasmtime`.** The
  module-level `import wasmtime` was raising `ImportError` at import
  time even when callers only needed font resolution (no WASM engine).
  As a result, `pyhwpxlib font-check` returned empty resolutions on
  systems without the `[preview]` extra installed — silently wrong,
  not an error users could see. `wasmtime` is now lazy: it loads when
  `RhwpEngine()` is actually instantiated, with the same install hint
  as before. Fonts are resolved via `_TextMeasurer` regardless.

### Added

- **`pyhwpxlib font-check --font-map <path>`.** A user-supplied JSON
  file `{"font_name": "/path/to/font.ttf", ...}` merges over the
  bundled defaults (case-insensitive keys). Invalid JSON or list-type
  payloads are rejected with exit 1 + a clear message.
- **Refined font-check status taxonomy.** The four states now reflect
  what rhwp would actually pick at render time:

  | Status | Meaning |
  |--------|---------|
  | `ok` | declared font resolves to its own family file |
  | `alias` | declared resolves but to a different family (e.g. 함초롬돋움 → bundled NanumGothic) |
  | `fallback` | no entry in any map; rhwp picks a platform Korean/Latin fallback |
  | `missing` | mapped, but the target file is absent on disk |

  Each result row now also reports `source` ∈ `{map, override, fallback}`
  for traceability.
- **MCP `hwpx_template_save_session(name, data, decision, output_path)`.**
  Closes the diarization loop in one call — combines `log_fill` and
  `annotate(add_decision=...)` so the session-end "save state" step is
  a single round-trip. At least one of `data`/`decision` must be
  non-empty; both empty returns `{"saved": false}`.

### Tests

- 6 new cases for `font-check` (`tests/test_font_check.py`,
  T-FC-01..06): direct hit, alias detection, override promotion,
  missing path, invalid JSON, list-type rejection.
- 5 new cases for `save_session` (`tests/test_workspace_persistence.py`,
  T-MCP-04..08): data-only, decision-only, both, empty no-op,
  invalid-JSON.
- Total: 148 → **159 PASS**.

### Compatibility

- Fully backward compatible. No public API breakage. The lazy
  wasmtime change is invisible to users with `[preview]` already
  installed; users without it now see correct font resolution
  instead of empty rows.

---

## 0.17.0 — 2026-05-01

> **Cross-session memory.** When the chat context resets, pyhwpxlib no
> longer forgets your form. Each registered template now owns a
> workspace folder under `~/.local/share/pyhwpxlib/templates/<name>/`
> that holds the original document, decisions, fill history, and saved
> outputs — all auto-loaded on the next session.

### Added

- **Per-template workspace folders.** `template add <file>` creates
  `~/.local/share/pyhwpxlib/templates/<name>/` containing
  `original.hwpx`, `decisions.md` (free-form notes), `history.json`
  (last fill payloads), and `outputs/` (auto-named results).
- **Auto-named outputs.** `template fill --name <key>` with no
  `--output` writes to `outputs/YYYY-MM-DD_<key>.hwpx` and appends the
  payload to `history.json`. Re-runs preserve the prior file (suffixed
  `_2`, `_3`, …).
- **CLI commands.**
  - `template context <name>` — print decisions, recent fills,
    structural summary
  - `template annotate <name>` — append a note to `decisions.md`
  - `template log-fill <name> --data <json>` — manual history entry
  - `template open <name>` — open the workspace folder in Finder/Explorer
  - `template migrate` — relocate templates from legacy registry to the
    new layout (creates a `tar.gz` backup before moving)
  - `template install-hook` — install a Claude Code SessionStart hook
    that calls `list_templates` + `load_context` automatically
- **MCP tools.** `hwpx_template_context`, `hwpx_template_workspace_list`,
  `hwpx_template_log_fill` exposed via `pyhwpxlib.mcp_server`.
- **New modules.**
  - `pyhwpxlib/templates/workspace.py` — `auto_output_path`,
    `install_session_hook`
  - `pyhwpxlib/templates/context.py` — `TemplateContext`,
    `load_context`, `annotate`, `log_fill`
  - `pyhwpxlib/templates/migration.py` — `plan_migration`,
    `execute_migration` (`tar.gz` backup before mutate)

### Changed

- `pyhwpxlib.templates.fill.fill` accepts `output_path=None` and
  resolves to the workspace `outputs/` folder when the template has
  one. Existing callers that pass an explicit path are unaffected.
- `LICENSE.md` — Rolling Change Date advanced to 2030-05-01.

### Tests

- `tests/test_workspace_persistence.py` — 18 cases (T-WS / T-MIG /
  T-MCP / T-HOOK), incl. cross-session restoration scenario.
- Total regression: 130 → **148 PASS**.

### Compatibility

- Fully backward compatible. Templates registered under the legacy
  registry continue to work; `template migrate` is opt-in.

---

## 0.16.1 — 2026-05-01

> **License safety patch.** Default font metadata switched from
> 함초롬 / 맑은 고딕 (closed redistribution licenses) to 나눔고딕 (SIL
> OFL 1.1). PyPI users no longer inherit redistribution risk from
> Hancom / Microsoft fonts in the default code path.

### Changed

- `pyhwpxlib/themes.py` — `FontSet` six fields all default to
  `'나눔고딕'` (previously `'맑은 고딕'`).
- `pyhwpxlib/tools/blank_file_maker.py::_add_font_pair` — font slots
  0 and 1 unified to `'나눔고딕'`.
- `pyhwpxlib/tools/_reference_header.xml` — 함초롬돋움 / 바탕
  references rewritten to 나눔고딕.
- `README.md` / `README_KO.md` — new **Fonts** section explains the
  license comparison table and how to override.

### Removed

- `pyhwpxlib/font/` — 148 MB of unused font zip bundles (7 archives)
  pruned from the package. Significant PyPI wheel size reduction.

### Preserved

- `vendor/NanumGothic-*.ttf` (4 MB OFL embed) still ships for the
  rhwp fallback path.
- `rhwp_bridge.py` 함초롬 → NanumGothic mapping is unchanged
  (existing HWPX files render unchanged).
- `hwp2hwpx.convert()` preserves original font names for fidelity.
- `FontSet(heading_hangul='맑은 고딕')` override remains supported
  — the user takes on the redistribution responsibility.

### Tests

- `tests/test_font_defaults.py` — 7 new cases (T-FR-01…06 +
  backward-compat bonus).
- Total regression: 123 → **130 PASS**.

---

## 0.16.0 — 2026-05-01

> **Reference-fidelity toolkit.** Closes the
> "validate 통과 ≠ 사용자 의도 일치" gap by introducing a mandatory
> reference/result page-count gate plus four intent rules in the
> rulebook. Inspired by the XML-first `page_guard.py` pattern from a
> partner hwpx skill author and absorbed into our API-first stack.

### Added

- `pyhwpxlib/page_guard.py` — compares reference and result page
  counts via dual paths (rhwp engine + static heuristics) so the gate
  works whether or not rhwp is available.
- `pyhwpxlib/blueprint.py` — `analyze --blueprint` produces a human-
  readable structural blueprint at depth 1 / 2 / 3.
- CLI commands.
  - `pyhwpxlib page-guard <ref> <result>` — strict gate, exit ≠ 0
    on page-count mismatch.
  - `pyhwpxlib analyze --blueprint --depth N` — text blueprint
    output for documents.
- **Critical Rules #10–#13** in `skill/references/HWPX_RULEBOOK.md`
  Section 38:
  - #10 substitution-first edits
  - #11 structural-change restrictions
  - #12 reference / result page-count parity required
  - #13 page-guard pass required before delivery
- `skill/references/rich_document_example.md` — golden Rich-Mode
  sample + checklist.
- `scripts/update_license_date.py` — auto-bump the LICENSE Rolling
  Change Date on each release (release date + 4 years).

### Removed (legacy GUI)

- `template_builder.py`, `form_editor.py` — superseded by the v0.13.3+
  CLI workflow.

### Changed

- `LICENSE.md` / `README*.md` — Rolling Change Date pattern documented.

### Tests

- 16 new cases (`test_page_guard.py` T-PG-01..06, `test_blueprint.py`
  T-BP-01..03, plus regression-strengthening additions).
- Total regression: 107 → **123 PASS**.

---

## 0.15.0 — 2026-04-29

> JSON path now reaches the same expressivity as direct ``HwpxBuilder``
> calls. Solves the "단조" (monotonous) JSON output issue identified by
> the graphify analysis: previously ``decoder.from_json`` only used 3 of
> 19 add_* methods (16%) — it now dispatches all 16 buildable methods.

### Added

- `pyhwpxlib.json_io.schema` — 11 new dataclasses for rich content:
  `Heading`, `Image`, `HeaderFooter`, `PageNumber`, `Footnote`,
  `Equation`, `Highlight`, `BulletList`, `NumberedList`, `NestedListItem`,
  `NestedBulletList`, `NestedNumberedList`, `Shape`.
- `RunContent.type` extended with 11 new values:
  `heading`, `bullet_list`, `numbered_list`, `nested_bullet_list`,
  `nested_numbered_list`, `footnote`, `equation`, `highlight`,
  `shape_rect`, `shape_line`, `shape_draw_line`.
- `HwpxJsonDocument` gains `header`, `footer`, `page_number` (top-level,
  applied last to dodge the Whale SecPr ordering bug — same deferred
  pattern HwpxBuilder uses).
- `pyhwpxlib.json_io.decoder._apply_run` — typed dispatch table mapping
  each JSON `type` to the matching builder method. Unknown types raise
  `ValueError` (rhwp-aligned: no silent skips).

### JSON example (full pipeline available)

```json
{
  "header": {"text": "Acme Corp"},
  "page_number": {"pos": "BOTTOM_CENTER"},
  "sections": [{
    "paragraphs": [
      {"runs": [{"content": {"type": "heading",
                              "heading": {"text": "Report", "level": 1}}}]},
      {"runs": [{"content": {"type": "bullet_list",
                              "bullet_list": {"items": ["A", "B", "C"]}}}]},
      {"runs": [{"content": {"type": "footnote",
                              "footnote": {"text": "see notes"}}}]}
    ],
    "tables": [],
    "page_settings": {}
  }]
}
```

### Tests

- 28 new cases in `tests/test_json_schema_expansion.py` (T-01..T-18 +
  11 parametric "missing nested object → ValueError" guards).
- Total regression: 72 → **100 PASS**, zero break.

### Compatibility

- v0.14.0 JSON (paragraphs/tables only) continues to work unchanged —
  all new fields are additive and optional.
- rhwp-strict-mode default behaviour preserved (no silent fixes).

---

## 0.14.0 — 2026-04-29

> **Breaking change.** pyhwpxlib adopts the rhwp-aligned position on
> non-standard HWPX structures: detect, notify, never silently rewrite.
> See [`reference_hwpx_ecosystem_position.md`](docs/) for the rationale.

### Changed (breaking)

- **`write_zip_archive(strip_linesegs=...)` default flipped from
  `"precise"` → `False`.** Existing callers that depended on the silent
  textpos-overflow fix must opt in:
  ```python
  # before (≤ 0.13.x)
  write_zip_archive(path, archive)                       # silent fix

  # after (0.14.0+)
  write_zip_archive(path, archive, strip_linesegs="precise")  # explicit
  ```
- `write_zip_archive` now **returns `int`** — the count of linesegs
  actually fixed (0 when no fix was attempted). Existing callers that
  ignore the return value continue to work.
- `pyhwpxlib.api.fill_template` and `fill_template_checkbox`:
  added keyword-only `fix_linesegs: bool = False` parameter.
- `pyhwpxlib.json_io.overlay.apply_overlay`: same.
- `pyhwpxlib.templates.add` and `pyhwpxlib.templates.fill_template_file`:
  same.

### Added

- **`pyhwpxlib doctor <file>`** — diagnose non-standard HWPX structures.
  Pass `--fix` to apply the precise textpos-overflow correction (writes
  `<file>.fixed.hwpx` by default; `--inplace` to overwrite, `-o` for an
  explicit output path).
- **`pyhwpxlib validate --mode {strict|compat|both}`** — `compat`
  preserves the historical zip + parse + required-files check; `strict`
  performs OWPML-spec-aligned checks (lineseg textpos consistency,
  namespace declarations, first-paragraph ordering, hp:t form report);
  `both` (default) reports side-by-side. Exit code follows compat;
  strict failures are advisory.
- **`pyhwpxlib template add/fill --fix`** — explicit flag to opt back
  into the precise fix. Without `--fix`, the CLI emits an stderr
  advisory (`[pyhwpxlib] 비표준 lineseg N건 ...`) when the output
  would trigger Hancom's security warning.
- `pyhwpxlib.doctor` Python module exposing `diagnose(path)` and
  `fix(input, output, mode="precise")`.

### Fixed

- `pyhwpxlib template fill` previously claimed to fill empty cells
  (`team_name`, `member_*`, `project_name`) but silently skipped them.
  Root cause: `_replace_first_paragraph_text` regex only matched the
  paired `<hp:t>...</hp:t>` form; pristine empty cells in HWPX use the
  legal self-closing `<hp:t/>` form. The regex now handles both forms,
  and `tests/test_templates.py::test_add_hwp_then_fill_round_trip`
  asserts the values actually land in the section XML.

### Migration notes

If you upgrade from 0.13.x and need the previous silent precise-fix
behaviour:

| Use case | What to add |
|----------|-------------|
| `pyhwpxlib template fill ...` | `--fix` |
| `pyhwpxlib.api.fill_template(...)` | `fix_linesegs=True` |
| `pyhwpxlib.json_io.overlay.apply_overlay(...)` | `fix_linesegs=True` |
| Direct `write_zip_archive(...)` | `strip_linesegs="precise"` |

Or run `pyhwpxlib doctor <file> --fix --inplace` after the fact for any
file that triggers Hancom's security warning.

### Why this change

The HWPX spec defines `<hp:lineseg>` coordinates as accurate, pre-computed
values. Some Hancom versions emit inaccurate values; Hancom's reader
silently reflows on load and hides the discrepancy. External renderers
(rhwp, custom previewers) that respect the spec render the inaccurate
values literally and break.

When pyhwpxlib silently applied the same kind of "fix" on every save it
hid the same technical debt from users. v0.14.0 reverses that: the
default is honest preservation; corrections are explicit; users see what
their files actually contain.

---

## 0.13.4 — 2026-04-29

### Added

- `pyhwpxlib.templates.auto_schema._find_grid_subregion` — detects
  contiguous repeated-grid rows so participant cells are slugged
  `member_1_name`, `member_2_dept`, ... instead of `field_2`/`field_3`.
- `pyhwpxlib.templates.auto_schema._find_row_group_label` — picks up
  rowSpan-based group labels like `참 여 자` (rs=4).
- `pyhwpxlib.templates.auto_schema._find_label_for` is now cellSpan-aware
  (header colSpan covers all columns it spans; row-label rowSpan covers
  all rows).
- `pyhwpxlib.templates.diagnose` (CLI + API) — per-table grid diagnostic
  + optional manual schema overlap precision/recall.
- 15 new tests (9 cellSpan + 6 diagnose).

### Changed

- `skill/templates/makers_project_report.schema.json` — manual schema
  realigned with auto naming: `member_N_id` → `member_N_student_id`,
  `member_N_sign` → `member_N_signature`.

### Metrics

- makers form table[0] auto vs manual schema overlap: 34% → **100%**
  (target was 70%).

---

## 0.13.3 — 2026-04-28

### Added

- `pyhwpxlib.templates` module — register, fill, show, list user-uploaded
  HWP/HWPX forms with auto-generated schemas. XDG-compliant user dir
  + skill bundle dir. CLI `pyhwpxlib template {add,fill,show,list}`.

### Fixed

- `precise` lineseg fix now applied on every `write_zip_archive` save by
  default (Hancom security warning workaround). _(Reverted to opt-in in
  0.14.0; see above.)_
