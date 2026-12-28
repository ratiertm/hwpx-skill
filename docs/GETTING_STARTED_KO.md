# pyhwpxlib 설치 및 스킬 사용 가이드

pyhwpxlib은 한컴오피스 없이 한글 문서(.hwpx)를 만들고 고치는 파이썬 라이브러리입니다. 여기에 hwpx 스킬을 더하면 Claude에게 말로 부탁해서 문서를 만들 수 있습니다. 이 가이드는 0.20.2 버전 기준입니다.

## 시작하기 전에

라이브러리는 문서를 실제로 만드는 엔진이고, 스킬은 Claude에게 그 엔진의 사용법을 알려 주는 설명서입니다. 쓰는 방식에 따라 필요한 것이 다릅니다.

| 쓰는 방식 | 라이브러리 설치 | 스킬 설치 |
| --- | --- | --- |
| Claude Code에서 말로 요청 | 내 컴퓨터에 설치 | `~/.claude/skills/hwpx`에 복사 |
| Claude 앱(claude.ai)에서 말로 요청 | Claude가 대화 안에서 설치 | ZIP 업로드 |
| 파이썬 코드나 명령줄로 직접 사용 | 내 컴퓨터에 설치 | 필요 없음 |

- **파이썬:** 3.10 이상을 권장합니다.
- **라이선스:** 개인, 교육, 비영리 용도와 도입 검토는 무료입니다. 회사 업무 자동화나 고객 작업물 같은 영리 활동에는 인원수와 관계없이 상업 라이선스가 필요합니다. 자세한 조건은 [라이선스 문서](../LICENSE.md)에 있습니다.

## 라이브러리 설치

Claude 앱에서만 쓸 계획이라면 이 단계를 건너뛰고 스킬 설치로 가면 됩니다.

1. 가상환경을 만들고 켭니다. 다른 파이썬 프로젝트와 섞이지 않게 하는 단계입니다.

   macOS, Linux:

   ```bash
   python3 -m venv hwpx-env
   source hwpx-env/bin/activate
   ```

   Windows PowerShell:

   ```powershell
   py -m venv hwpx-env
   hwpx-env\Scripts\Activate.ps1
   ```
2. 라이브러리를 설치합니다. `cairosvg`는 PNG 미리보기에 필요하며, 따로 적어야 설치됩니다.

   ```bash
   pip install "pyhwpxlib[preview,hwp,images,lxml]" cairosvg
   ```
3. 설치를 확인합니다. 버전 번호와 테마 10종이 나오면 성공입니다.

   ```bash
   pip show pyhwpxlib
   pyhwpxlib themes list
   ```

PNG 미리보기에는 Cairo라는 시스템 프로그램도 필요합니다. macOS에서는 `brew install cairo libffi`로 설치하고, Windows에서는 GTK 등을 통해 설치합니다([CairoSVG 안내](https://cairosvg.org/documentation/)). Cairo가 없어도 문서 생성과 변환은 됩니다.

대괄호 안의 이름은 선택 기능입니다. 문서 생성만 필요하면 `pip install pyhwpxlib`로 충분합니다.

| 이름 | 추가되는 기능 |
| --- | --- |
| `preview` | 문서를 화면 그림으로 렌더링 |
| `hwp` | 구형 .hwp 파일 읽기와 변환 |
| `images` | 이미지 처리 |
| `lxml` | 줄 끝에서 잘린 단어의 자간 자동 조정 |
| `mcp` | Claude Desktop, Cursor 등에 연결하는 MCP 서버 |

## 스킬 설치

스킬 파일은 [hwpx-skill-0.20.2.zip](https://raw.githubusercontent.com/ratiertm/hwpx-skill/main/skill/hwpx-skill-0.20.2.zip) 하나입니다. 새 버전은 [저장소의 skill 폴더](../skill)에 올라옵니다.

### Claude Code

1. 스킬을 개인 스킬 폴더에 풉니다. 이 위치에 두면 내 컴퓨터의 모든 프로젝트에서 쓸 수 있습니다.

   macOS, Linux:

   ```bash
   curl -fsSL -o hwpx-skill.zip https://raw.githubusercontent.com/ratiertm/hwpx-skill/main/skill/hwpx-skill-0.20.2.zip
   mkdir -p ~/.claude/skills/hwpx
   unzip -oq hwpx-skill.zip -d ~/.claude/skills/hwpx
   ```

   Windows PowerShell:

   ```powershell
   Invoke-WebRequest https://raw.githubusercontent.com/ratiertm/hwpx-skill/main/skill/hwpx-skill-0.20.2.zip -OutFile hwpx-skill.zip
   Expand-Archive hwpx-skill.zip -DestinationPath "$HOME\.claude\skills\hwpx" -Force
   ```
2. `~/.claude/skills/hwpx/SKILL.md` 파일이 있는지 확인합니다. `hwpx/hwpx/SKILL.md`처럼 폴더가 겹치면 인식되지 않습니다.
3. 라이브러리를 설치한 가상환경을 켠 터미널에서 `claude`를 실행합니다.
4. `/hwpx`를 입력해 스킬이 목록에 나오는지 봅니다. 보이지 않으면 `/reload-skills`를 실행합니다.

한 프로젝트에서 팀원과 함께 쓰려면 같은 내용을 프로젝트의 `.claude/skills/hwpx`에 두고 커밋합니다.

### Claude 앱(claude.ai)

1. 설정의 Capabilities에서 코드 실행과 파일 생성 기능을 켭니다. 스킬은 이 기능이 있어야 동작합니다.
2. 위의 ZIP 파일을 내려받습니다.
3. 사이드바에서 Plugins를 열고 Add, Upload plugin을 차례로 눌러 ZIP을 올립니다. 사이드바에 Customize가 보이는 화면이라면 Customize > Skills > + > Create skill > Upload a skill 순서입니다.
4. 목록에서 hwpx 스킬이 켜져 있는지 확인합니다.

업로드가 거부되면 압축을 `hwpx`라는 폴더에 푼 뒤, 그 폴더째 다시 압축해서 올립니다. 화면 이름이 다르면 [Claude 도움말](https://support.claude.com/en/articles/12512180-use-skills-in-claude)의 최신 순서를 따릅니다.

## 스킬 사용법

원하는 문서를 평소 말투로 설명하면 됩니다. 요청에 "한글 파일"이나 "hwpx"를 넣으면 Claude가 스킬을 알아서 불러오고, Claude Code에서는 `/hwpx`로 직접 부를 수도 있습니다.

### 첫 요청

아래 문장을 그대로 붙여 넣어 보세요.

```text
3분기 매출 보고서를 한글 파일(hwpx)로 만들어줘.
- 매출: 7월 120, 8월 135, 9월 150 (단위: 백만 원)
- 핵심 성과: 신규 고객 증가, 재구매율 상승
- 초록색 계열, A4 1쪽
완성되면 미리보기로 확인하고 파일을 줘.
```

스킬은 Claude에게 문서를 만든 뒤 구조를 검사하고, 미리보기 그림을 직접 보고, 어긋난 곳을 고치도록 지시합니다. 결과를 받으면 한컴오피스나 웨일에서 한 번 열어 확인하세요.

### 작업별 요청 예시

| 하고 싶은 일 | 이렇게 말하기 |
| --- | --- |
| 새 문서 | "신입사원 교육 계획서를 hwpx로 만들어줘. 일정표를 넣고 표지는 빼줘." |
| 공문 | "워크숍 개최 내부결재 공문을 만들어줘. 일시는 2027. 1. 15., 장소는 본사 대회의실이야." |
| 기존 문서 수정 | "이 hwpx에서 '2025년'을 '2026년'으로 바꿔줘. 서식은 그대로 둬." |
| 양식 채우기 | "이 신청서 양식에 성명 홍길동, 소속 기획팀을 채워줘. 쪽수는 원본과 같아야 해." |
| 변환 | "이 md 파일을 hwpx로 바꿔줘." 또는 "이 hwp를 hwpx로 바꿔줘." |
| 내용 분석 | "이 hwpx의 표만 뽑아서 정리해줘." |

### 결과가 좋아지는 요청

- **내용을 직접 줍니다.** 숫자, 날짜, 이름을 주지 않으면 Claude가 임의로 채울 수 있습니다.
- **분량을 정합니다.** "A4 1쪽", "원본과 같은 쪽수"처럼 말합니다.
- **바꾸지 말 것을 말합니다.** 서명란, 기관명, 기존 서식이 대표적입니다.
- **고칠 곳은 짚어서 말합니다.** "표 머리글 색만 회색으로"가 "더 예쁘게"보다 정확합니다.

### 자주 쓰는 양식 등록

같은 양식을 반복해서 쓴다면 한 번 등록해 두세요. 다음 대화에서 양식 이름만 말해도 필드 구성, 정해 둔 규칙, 최근 입력값을 불러옵니다.

```text
이 파일을 '출장신청서' 양식으로 등록해줘. 날짜는 항상 2026. 12. 28. 형식으로 써.
```

등록한 내용은 내 컴퓨터의 `~/.local/share/pyhwpxlib/templates/`에 저장되므로 Claude Code에서 유지됩니다. Claude 앱의 작업 공간은 내 컴퓨터와 분리되어 있어, 새 대화에서는 양식 파일을 다시 올려야 할 수 있습니다.

## 파이썬과 명령줄로 직접 쓰기

Claude 없이도 같은 기능을 코드와 명령으로 쓸 수 있습니다.

### 파이썬으로 첫 문서 만들기

아래 내용을 `first.py`로 저장하고 `python first.py`를 실행하면 `report.hwpx`가 생깁니다.

```python
from pyhwpxlib import HwpxBuilder

doc = HwpxBuilder(theme="forest")
doc.add_heading("3분기 매출 보고서", level=1)
doc.add_paragraph("")
doc.add_paragraph("3분기 매출은 전 분기보다 12% 늘었습니다.")
doc.add_paragraph("")
doc.add_table([
    ["월", "매출(백만 원)"],
    ["7월", "120"],
    ["8월", "135"],
    ["9월", "150"],
])
doc.add_paragraph("")
doc.add_bullet_list(["신규 고객 증가", "재구매율 상승"])
doc.save("report.hwpx")
```

빈 문단 `add_paragraph("")`은 제목, 표, 본문 사이의 간격입니다. 빼면 요소가 서로 붙어 보입니다.

### 자주 쓰는 명령

| 할 일 | 명령 |
| --- | --- |
| 마크다운을 hwpx로 변환 | `pyhwpxlib md2hwpx notes.md -o notes.hwpx` |
| hwpx를 HTML로 변환 | `pyhwpxlib hwpx2html report.hwpx -o report.html` |
| 텍스트 추출 | `pyhwpxlib text report.hwpx` |
| 파일 구조 검사 | `pyhwpxlib validate report.hwpx` |
| 표시 문제 점검 | `pyhwpxlib lint report.hwpx` |
| 첫 쪽을 PNG로 미리보기 | `pyhwpxlib png report.hwpx -o report.png` |
| 원본과 쪽수 비교 | `pyhwpxlib page-guard --reference form.hwpx --output filled.hwpx` |

.hwp 파일은 파이썬에서 변환합니다.

```python
from pyhwpxlib.hwp2hwpx import convert

convert("old.hwp", "new.hwpx")
```

### 명령줄로 양식 채우기

1. 양식을 등록하고 필드 이름을 확인합니다. `--name`에는 영문 이름을 씁니다.

   ```bash
   pyhwpxlib template add form.hwpx --name myform
   pyhwpxlib template show myform
   ```
2. 확인한 필드 이름으로 `data.json`을 만듭니다. 아래 이름은 예시이며 양식마다 다릅니다.

   ```json
   {"team_name": "한글팀", "member_1_name": "홍길동"}
   ```
3. 양식을 채웁니다. 결과는 등록 폴더의 `outputs`에 날짜가 붙은 이름으로 저장됩니다.

   ```bash
   pyhwpxlib template fill myform -d data.json
   ```

## 문제 해결

| 증상 | 해결 |
| --- | --- |
| `requires cairosvg` 오류 | `pip install cairosvg`를 실행합니다. |
| `cairosvg`를 설치했는데 cairo 라이브러리를 찾지 못한다는 오류 | 라이브러리 설치 항목의 Cairo 안내를 따릅니다. |
| `pyhwpxlib` 명령을 찾을 수 없음 | 가상환경을 켰는지 확인합니다. |
| Claude Code가 `No module named pyhwpxlib`라고 함 | 가상환경을 켠 터미널에서 `claude`를 다시 실행합니다. |
| Claude가 스킬을 쓰지 않음 | 요청에 "hwpx 스킬로"를 넣거나 `/hwpx`로 부릅니다. |
| Claude 앱에서 `pip install`이 실패함 | 설정에서 코드 실행의 네트워크 접근을 확인합니다. 조직 계정은 관리자가 막아 두었을 수 있습니다. |
| 한컴오피스가 문서 보안 경고를 띄움 | `pyhwpxlib doctor 파일.hwpx`로 진단하고, `--fix`를 붙여 고친 사본을 만듭니다. |
| 미리보기와 한컴오피스의 모양이 조금 다름 | 미리보기는 참고용입니다. 제출 전에는 한컴오피스 화면을 기준으로 확인합니다. |

### 업데이트

라이브러리와 스킬은 따로 업데이트되므로 함께 올립니다. 스킬 명령은 기존 파일을 백업하고 바뀔 내용을 보여 준 뒤 진행합니다.

```bash
pip install -U pyhwpxlib
python ~/.claude/skills/hwpx/scripts/update_skill.py upgrade
```

Claude 앱에서는 새 ZIP을 내려받아 다시 올립니다.

### 도움받기

오류나 질문은 [GitHub 이슈](https://github.com/ratiertm/hwpx-skill/issues)에 남깁니다. 버전 번호, 실행한 명령, 오류 메시지를 함께 적으면 원인을 찾기 쉽습니다. 버전별 변경 내용은 [변경 기록](../CHANGELOG.md)에 있습니다.
