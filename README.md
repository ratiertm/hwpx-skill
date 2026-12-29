# hwpx-skill

Tell an AI what you want, get a formatted Hancom Office document. No Hancom Office installation required.

[**한국어 문서**](README_KO.md) · [**설치 및 스킬 사용 가이드 (Korean)**](docs/GETTING_STARTED_KO.md)

## What's new

- **v0.20.2** (2026-12-28) — PNG preview uses the document's own fonts when they are installed, and falls back to bundled NanumGothic only when they are not. `font-check` reports what the preview actually draws with.
- **v0.20.1** (2026-12-24) — letter-spacing autofit: better accuracy and coverage.
- **v0.20.0** (2026-12-24) — letter-spacing autofit (`autofit_spacing()`, CLI `autofit-spacing`, MCP `hwpx_autofit_spacing`): removes words cut at line ends by adjusting letter spacing.
- **v0.19.4** (2026-12-24) — HWP → HWPX conversion reads table placement from the source file.

Full history: [CHANGELOG.md](CHANGELOG.md).

## The main idea

Describe your document in plain language to an AI agent (Claude Code, Claude, Cursor, ...) and it generates a `.hwpx` file with `pyhwpxlib`:

```
You: "3분기 매출 보고서를 만들어줘. 제목, 개요, 월별 매출 표,
      핵심 성과 3개를 글머리표로, 마지막에 요약."

AI → calls pyhwpxlib → report.hwpx (ready to open in Hancom Office)
```

The agent learns how to use the library from the **hwpx skill** in [`skill/`](skill/), which tells it to build the document, validate it, render a preview and check the result. You can also call the same library yourself from Python or the command line.

## Installation

```bash
pip install pyhwpxlib
```

Python 3.10 or later is recommended. The base install has no dependencies and covers creating, converting and editing documents. Optional features are extras:

| Extra | Adds |
|-------|------|
| `preview` | Page rendering to SVG / PNG, `page-guard` page counts |
| `hwp` | Reading and converting legacy `.hwp` files |
| `images` | Image handling |
| `lxml` | Letter-spacing autofit |
| `mcp` | MCP server for Claude Desktop, Cursor, ... (`python -m pyhwpxlib.mcp_server`) |
| `all` | Everything above |

```bash
pip install "pyhwpxlib[preview,hwp,images,lxml]"
```

PNG preview draws with [CairoSVG](https://cairosvg.org/documentation/), which needs the Cairo system library (macOS: `brew install cairo libffi`). In releases up to 0.20.2 the `preview` extra does not pull in `cairosvg`; with those, also run `pip install cairosvg`.

### Install the skill

For Claude Code, unpack the skill into your personal skills folder:

```bash
curl -fsSL -o hwpx-skill.zip https://raw.githubusercontent.com/ratiertm/hwpx-skill/main/skill/hwpx-skill-0.20.2.zip
mkdir -p ~/.claude/skills/hwpx
unzip -oq hwpx-skill.zip -d ~/.claude/skills/hwpx
```

Then start `claude` in a shell where `pyhwpxlib` is installed and ask for a document, or type `/hwpx`. For the Claude app, upload the same ZIP as a skill. A step-by-step guide in Korean, with example requests and troubleshooting, is in [docs/GETTING_STARTED_KO.md](docs/GETTING_STARTED_KO.md).

## Quick start

**Python:**

```python
from pyhwpxlib import HwpxBuilder

doc = HwpxBuilder(theme="forest")
doc.add_heading("Project Report", level=1)
doc.add_paragraph("")
doc.add_paragraph("Revenue grew 12% over the previous quarter.")
doc.add_paragraph("")
doc.add_table([
    ["Month", "Revenue"],
    ["July", "120"],
    ["August", "135"],
])
doc.add_paragraph("")
doc.add_bullet_list(["New customers", "Higher repeat rate"])
doc.save("report.hwpx")
```

**Command line:**

| Task | Command |
|------|---------|
| Markdown → HWPX | `pyhwpxlib md2hwpx report.md -o report.hwpx` |
| HWPX → HTML | `pyhwpxlib hwpx2html report.hwpx -o report.html` |
| Extract text | `pyhwpxlib text report.hwpx` |
| Validate the file | `pyhwpxlib validate report.hwpx` |
| Check for display problems | `pyhwpxlib lint report.hwpx` |
| Render page 1 to PNG | `pyhwpxlib png report.hwpx -o report.png` |
| Register a form | `pyhwpxlib template add form.hwpx --name myform` |
| Fill a registered form | `pyhwpxlib template fill myform -d data.json` |
| Compare page counts | `pyhwpxlib page-guard --reference form.hwpx --output filled.hwpx` |

Run `pyhwpxlib --help` for the full list.

**HWP → HWPX:**

```python
from pyhwpxlib.hwp2hwpx import convert

convert("old.hwp", "new.hwpx")
```

## Legacy CLI harness (cli-anything-hwpx)

> The sections below describe an earlier, separate tool kept in [`hwpx-harness/agent-harness/`](hwpx-harness/agent-harness/). It is not part of the `pyhwpxlib` package on PyPI. It is built on a fork of `python-hwpx` ([ratiertm/python-hwpx](https://github.com/ratiertm/python-hwpx)), which `pip install -e .` fetches from GitHub; the `python-hwpx` on PyPI does not work with it. `table set-gradient` is not available with that fork. Use `pyhwpxlib` above for new work.

```bash
git clone https://github.com/ratiertm/hwpx-skill.git
cd hwpx-skill/hwpx-harness/agent-harness
pip install -e .
```

### Other ways to create documents

**Convert from Markdown** -- one command, automatic formatting:

```bash
cli-anything-hwpx convert report.md -o report.hwpx
```

The converter understands headings, bold/italic, bullet lists, numbered lists, code blocks, tables, hyperlinks, and horizontal rules.

**Build step by step** from the CLI:

```bash
# Create a blank document
cli-anything-hwpx document new -o report.hwpx

# Add styled text
cli-anything-hwpx --file report.hwpx style add "Project Report" --bold --font-size 16

# Add a table with data
cli-anything-hwpx --file report.hwpx table add -r 3 -c 2 \
  -h "Name,Role" -d "Alice,Engineer" -d "Bob,Designer"

# Add a code block
cli-anything-hwpx --file report.hwpx structure code-block \
  "def hello():\n    print('hello')" --lang python

# Set 2-column layout
cli-anything-hwpx --file report.hwpx structure set-columns -n 2

# Extract text back out
cli-anything-hwpx --file report.hwpx text extract
```

### All commands

#### Document

| Command | Example | What it does |
|---------|---------|-------------|
| `document new` | `document new -o my.hwpx` | Create a blank document |
| `document open` | `document open my.hwpx` | Open an existing file |
| `document save` | `document save output.hwpx` | Save to a path |
| `document info` | `document info` | Show sections, paragraphs, images count |

#### Text

| Command | Example | What it does |
|---------|---------|-------------|
| `text add` | `text add "Hello"` | Add a paragraph |
| `text extract` | `text extract` | Print all text |
| `text find` | `text find "keyword"` | Search for text |
| `text replace` | `text replace --old "draft" --new "final"` | Find and replace |

#### Styling

| Command | Example | What it does |
|---------|---------|-------------|
| `style add` | `style add "Title" -b -s 16 -c "#0000FF"` | Bold, 16pt, blue text |

#### Tables

| Command | Example | What it does |
|---------|---------|-------------|
| `table add` | `table add -r 3 -c 2 -h "A,B" -d "1,2"` | Create table with data |
| `table list` | `table list` | List all tables |
| `table set-bgcolor` | `table set-bgcolor -r 0 -c 0 --color "#FFD700"` | Cell background color |
| `table set-gradient` | `table set-gradient -r 0 -c 0 --start "#FF0000" --end "#0000FF"` | Gradient fill |

#### Structure

| Command | Example | What it does |
|---------|---------|-------------|
| `structure set-header` | `structure set-header "Company Name"` | Page header |
| `structure set-footer` | `structure set-footer "Page Footer"` | Page footer |
| `structure page-number` | `structure page-number` | Add page numbers |
| `structure bookmark` | `structure bookmark "ch1"` | Insert bookmark |
| `structure hyperlink` | `structure hyperlink "https://..." -t "Link"` | Insert hyperlink |
| `structure code-block` | `structure code-block "print(1)" --lang python` | Code with monospace font + background |
| `structure set-columns` | `structure set-columns -n 2 --separator SOLID` | Multi-column layout |
| `structure bullet-list` | `structure bullet-list "A,B,C"` | Bullet list |
| `structure numbered-list` | `structure numbered-list "First,Second"` | Numbered list |
| `structure nested-bullet-list` | `structure nested-bullet-list "0:A,1:Sub"` | Nested bullets |
| `structure footnote` | `structure footnote "See note"` | Footnote |
| `structure rectangle` | `structure rectangle -w 14400 -h 7200` | Rectangle shape |
| `structure ellipse` | `structure ellipse` | Ellipse shape |
| `structure line` | `structure line` | Horizontal line |
| `structure equation` | `structure equation "E=mc^2"` | Math equation |

#### Convert

| Command | Example | What it does |
|---------|---------|-------------|
| `convert` | `convert report.md -o report.hwpx` | MD/HTML/TXT to HWPX |

Markdown conversion handles: `# heading`, `**bold**`, `*italic*`, `` `code` ``, `[link](url)`, `- bullets`, `1. numbers`, ` ``` code blocks ``` `, `| tables |`, `> blockquote`, `---` rules.

#### Export

| Command | Example | What it does |
|---------|---------|-------------|
| `export text` | `export text -o out.txt` | Export as plain text |
| `export markdown` | `export markdown -o out.md` | Export as Markdown |
| `export html` | `export html -o out.html` | Export as HTML |

#### Other

| Command | What it does |
|---------|-------------|
| `undo` / `redo` | Undo/redo up to 50 levels |
| `validate schema` | Validate XML against OWPML schema |
| `validate package` | Validate ZIP/OPC structure |
| `repl` | Enter interactive editing mode |

### Web UI

A browser interface with three modes:

```bash
cd hwpx-harness/agent-harness
pip install fastapi uvicorn python-multipart
python -m uvicorn web.server:app --port 8080
```

- **Direct Input** -- type text, pick font size, download `.hwpx`
- **LLM Instruction** -- describe what you want in natural language, Claude generates a formatted document
- **File Upload** -- drag in MD/HTML/TXT, get `.hwpx` back

Requires [Claude Code](https://claude.ai/claude-code) installed and authenticated (`claude auth login`).

### CSS-Driven Document Styling

HWPX documents are styled using standard CSS files. The converter reads CSS properties and maps them to HWPX XML attributes -- so you control the output by editing CSS.

#### Built-in presets

4 CSS files in `hwpx-harness/agent-harness/web/styles/`:

| File | Style | Source |
|------|-------|--------|
| `github.css` | GitHub Flavored Markdown | [github-markdown-css](https://github.com/sindresorhus/github-markdown-css) |
| `vscode.css` | VS Code Markdown Preview | VS Code built-in |
| `minimal.css` | Clean, no decorations | Custom |
| `academic.css` | Formal/academic documents | Custom |

#### How it works

CSS properties are parsed and mapped to HWPX values automatically:

```css
/* Edit github.css to change the output */
h1  { font-size: 2em; border-bottom: 1px solid #d1d9e0; }  /* → charPr height=2000, bold */
h2  { font-size: 1.5em; }                                   /* → charPr height=1500 */
pre { background: #f6f8fa; font-size: 85%; }                /* → code block bg + font size */
a   { color: #0969da; }                                      /* → hyperlink color */
blockquote { color: #59636e; }                               /* → quote text color */
table th { background: #f0f0f0; padding: 6px 13px; }        /* → header bg + cell padding */
hr  { border-bottom: 1px solid #d1d9e0; }                   /* → horizontal rule */
```

#### CSS → HWPX mapping

| CSS Property | HWPX Equivalent | Example |
|-------------|----------------|---------|
| `body font-size` | charPr height | `16px` → 1000 hwpunit (10pt) |
| `body color` | charPr textColor | `#1f2328` |
| `body line-height` | paraPr lineSpacing | `1.5` → 150% |
| `h1-h6 font-size` | heading charPr height | `2em` → 2000 |
| `h1 border-bottom` | line after heading | `1px solid #d1d9e0` |
| `code font-family` | code block fontRef | `monospace` → D2Coding |
| `code font-size` | code charPr height | `85%` → 850 |
| `pre background` | code block borderFill | `#f6f8fa` |
| `a color` | hyperlink textColor | `#0969da` |
| `blockquote color` | quote textColor | `#59636e` |
| `table th background` | header cell borderFill | `#f0f0f0` |
| `table td padding` | cell margin (hasMargin=1) | `6px 13px` |
| `hr` | line shape | color + width |

#### Custom CSS

Add your own `.css` file to `web/styles/` or upload via the Web UI. Changes apply immediately -- no server restart needed.

```css
/* my-company.css */
body { font-size: 11pt; color: #000; }
h1   { font-size: 18pt; border-bottom: 2px solid #003366; }
h2   { font-size: 14pt; }
a    { color: #003366; }
pre  { background: #f0f4f8; }
table th { background: #003366; padding: 8px 16px; }
```

## Korean Official Documents (공문/기안문) — v0.10.0+

Auto-generate Korean government/corporate 공문 compliant with
the **2025 행정업무운영 편람** (Administrative Business Handbook) from
the Ministry of the Interior and Safety.

```python
from pyhwpxlib.gongmun import Gongmun, GongmunBuilder, signer, validate_file

doc = Gongmun(
    기관명="OO 주식회사",
    수신="내부결재",                       # or "OOO장관"
    제목="용역 계약 체결(안)",
    본문=[
        "계약을 아래와 같이 체결하고자 ...",
        ("계약 개요", [                     # auto level-2: 가./나./다./라.
            "계약명: ...",
            "계약 금액: ...",
            "계약 기간: 2025. 5. 1. ~ 2026. 4. 30.",
        ]),
    ],
    붙임=["계약서(안) 1부."],               # auto "끝." marker
    기안자=signer("팀장", "김OO"),
    결재권자=signer("본부장", "박OO"),
    시행_처리과명="OO본부", 시행_일련번호="2026-001",
    시행일="2026. 4. 21.", 공개구분="비공개",
)
GongmunBuilder(doc).save("output.hwpx")

# Compliance check (10 rules)
print(validate_file("output.hwpx"))
```

**Automated standards** (편람 준수):
- Date `2025. 9. 20.`, Money `금113,560원(금일십일만삼천오백육십원)`
- 8-level item markers `1.→가.→1)→가)→(1)→(가)→①→㉮` + 2-tab indent
- "끝." marker (2 spaces + 끝.)
- Sender name auto-omitted for internal decisions (영 §13③)
- Standard margins: top 30 / bottom 15 / L·R 20 / header·footer 10 mm

**Automated checks** (10 rules):
- ERROR: DATE_FORMAT, DISCRIMINATORY_TERM, DUEUM_ERROR
- WARNING: AUTHORITATIVE_TONE ("할 것", "~바람"), AUTHORITATIVE_TERM, LOANWORD_ERROR, END_MARKER_MISSING
- INFO: HANGUL_COMPAT_CHAR (㉮, ㎕), ENGLISH_ABBREV

Four document types supported: **일반기안문** (external) / **간이기안문** (internal) / **일괄기안** / **공동기안**.

See [`pyhwpxlib/gongmun/rules.yaml`](pyhwpxlib/gongmun/rules.yaml) for the full machine-readable rule set.

## What is HWPX?

HWPX is the modern document format for Hancom Office, the standard office suite in South Korea. It is a ZIP archive containing XML files following the OWPML specification -- similar in concept to `.docx` for Microsoft Word.

This project lets you create and edit HWPX files with pure Python, no Hancom Office installation needed.

## Credits

This project is built upon the following open-source projects:

| Project | Author | License | Usage |
|---------|--------|---------|-------|
| [hwp2hwpx](https://github.com/neolord0/hwp2hwpx) | neolord0 | Apache 2.0 | HWP→HWPX conversion logic (ported to Python) |
| [hwplib](https://github.com/neolord0/hwplib) | neolord0 | Apache 2.0 | HWP binary parser (ported to Python) |
| [python-hwpx](https://github.com/airmang/python-hwpx) | Kyuhyun Ko | MIT | HWPX dataclass model |
| [kordoc](https://github.com/chrisryugj/kordoc) | chrisryugj | MIT | Hancom text-width model, line-wrap simulation, font width tables (ported to Python, `pyhwpxlib/autofit/`) |

## Known Limitations

- Complex cell-merge layouts may require manual review
- The built-in preview is an approximation; check the final file in Hancom Office or Whale
- CSS→HWPX mapping covers 46 major properties only
- Image OCR for form text requires a separate API key

## License

This project uses a **dual license** structure. See [LICENSE.md](LICENSE.md) for full details.

| Files | License |
|-------|---------|
| `hwp2hwpx.py`, `hwp_reader.py`, `value_convertor.py` | Apache 2.0 (derivative works) |
| **All other files** | **PolyForm Noncommercial 1.0.0** |

**PolyForm Noncommercial summary:**
- Personal / educational / non-profit / non-commercial open-source: **Free**
- Any commercial use (regardless of team size): **Commercial license required**
- Source is publicly available — view, study, and modify under the noncommercial terms
- Commercial inquiries: ratiertm@gmail.com

## Fonts

pyhwpxlib uses **NanumGothic** (Naver, SIL OFL 1.1) as default font metadata
in generated documents and bundles it (`vendor/`) for rhwp rendering fallback.

### Why not 함초롬돋움/바탕 or 맑은 고딕?

| Font | License | Issue |
|------|---------|-------|
| 함초롬돋움/바탕 (HCR-) | Hancom Office license | Bundled with Hancom Office only |
| 맑은 고딕 (Malgun Gothic) | Microsoft license | Bundled with Windows/Office only |
| **나눔고딕/명조** | **SIL OFL 1.1** | **Free redistribution + embed** |

Both Hancom and Microsoft fonts have redistribution restrictions, so
v0.16.1+ defaults to NanumGothic to avoid license concerns for users.

### Override default

```python
from pyhwpxlib import HwpxBuilder
from pyhwpxlib.themes import FontSet

# Use 맑은 고딕 explicitly (you are responsible for the license)
fonts = FontSet(heading_hangul='맑은 고딕', body_hangul='맑은 고딕',
                caption_hangul='맑은 고딕')
b = HwpxBuilder(theme='default')  # FontSet override 는 사용자 정의 theme 통합 시
```

### HWP→HWPX conversion

`hwp2hwpx.convert()` **preserves original font names** from `.hwp` files.
Converted HWPX retains whatever fonts the source document used —
license compliance for converted files is the user's responsibility.

## Form Templates with Cross-Session Memory (v0.17.0+)

Forms are no longer flat files — each registered form lives in its own
**workspace folder** under `~/.local/share/pyhwpxlib/templates/<name>/`:

```
attendance/
├── source.hwpx        # original template
├── schema.json        # field map + _meta {description, page_standard, ...}
├── decisions.md       # accumulated user decisions (newest first)
├── history.json       # last 10 fill records (FIFO)
└── outputs/           # auto-saved filled documents
```

This solves "the chatbot forgot everything when I opened a new chat" —
context (rules you agreed on, recent fill data, structure type) survives
across sessions.

```bash
# Register a form (creates workspace folder)
pyhwpxlib template add my_form.hwp --name attendance

# Annotate decisions you want to remember
pyhwpxlib template annotate attendance \
    --description "외부 전문가 참여 확인용" \
    --page-standard 1page --structure A \
    --decision "field_2 는 항상 한글 성명"

# Fill — output auto-saved to <workspace>/outputs/, history logged
pyhwpxlib template fill attendance -d 'field_2=홍길동'
# → outputs/2026-05-01_홍길동.hwpx

# In a new chat: load full context (decisions + recent_data) for the LLM
pyhwpxlib template context attendance

# Open workspace in Finder/Explorer
pyhwpxlib template open attendance
```

### Optional: Claude Code SessionStart hook

```bash
pyhwpxlib install-hook
# → installs ~/.claude/hooks/pyhwpxlib_session_start.py
# Add the printed snippet to ~/.claude/settings.json
```

After this, every new Claude Code chat sees the list of registered forms in
its session context — mention the form name, and the LLM uses
`hwpx_template_context` MCP tool to load the full decisions/history.

### Migration from v0.13.3 flat templates

```bash
# Preview migration plan
pyhwpxlib template migrate --dry-run

# Execute (auto tar.gz backup of legacy flat dir before conversion)
pyhwpxlib template migrate
```

Backup is written to `templates_backup_v0.16.x_YYYYMMDD_HHMMSS.tar.gz`
in the parent directory before any change. Use `--no-backup` to skip
(not recommended).
