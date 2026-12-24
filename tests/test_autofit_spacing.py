# -*- coding: utf-8 -*-
"""자간 자동조정(autofit) 테스트 — 0.20.0.

외부 문서 없이 돌도록, HwpxBuilder 문서에 조판 모델과 일치하는 lineseg 를 주입해
"한컴이 단어 중간에서 줄을 나눈 문단"을 만든다.
"""
import re
import zipfile

import pytest

pytest.importorskip("lxml")

from lxml import etree

from pyhwpxlib.autofit import autofit_spacing, detect_word_splits
from pyhwpxlib.autofit.engine import find_splits
from pyhwpxlib.autofit.metrics import (
    CharStyle, face_class_for_reflow, glyph_width, hancom_char_width,
    hancom_em_width, has_font_metrics, mul_div, synthetic_bold_em,
)
from pyhwpxlib.autofit.para import HP, build_para_model
from pyhwpxlib.autofit.styles import app_version, load_styles
from pyhwpxlib.autofit.wrap import simulate_wrap, split_wrap_units
from pyhwpxlib.builder import HwpxBuilder
from pyhwpxlib.reader import extract_text

TEXT = "도서관은 겨울에도 저녁까지 문을 열고 주말에는 안내 데스크를 운영하며 열람실 좌석을 예약제로 바꾼다"


# ── 글자 폭 산식 ────────────────────────────────────────────────────
def test_mul_div_rounds_half_away_from_zero():
    assert mul_div(5, 1, 2) == 3
    assert mul_div(-5, 1, 2) == -3
    assert mul_div(970, 250, 1000) == 243      # 242.5 → 243


def test_hancom_width_quantized_and_spacing_is_percent_of_width():
    # 함초롬 한글 0.97em, 10pt: 4·MulDiv(970, 250, 1000) = 972
    assert hancom_em_width(970, 1000, 100, 0) == 972
    # 자간 −10% 는 글자 "폭"의 10%: 972 + 4·MulDiv(243, −10, 100) = 972 − 96
    assert hancom_em_width(970, 1000, 100, -10) == 876
    # 공백은 반각 고정: 4·⌊1000/8⌋ = 500, 자간도 받는다
    assert hancom_char_width(" ", 1000, 100, 0) == 500
    assert hancom_char_width(" ", 1000, 100, -10) == 448     # 500 + 4·MulDiv(125, −10, 100)
    # 숫자 0.55em: 4·MulDiv(550, 250, 1000) = 552 — 자간 몫도 한글보다 작다
    assert hancom_char_width("1", 1000, 100, 0, "hcr") == 552
    assert hancom_char_width("1", 1000, 100, -10, "hcr") == 552 - 56


def test_font_tables_and_face_classes():
    assert has_font_metrics("맑은 고딕") and has_font_metrics("바탕")
    assert face_class_for_reflow("맑은 고딕") == "font:맑은 고딕"
    assert face_class_for_reflow("함초롬바탕").endswith("함초롬바탕") or face_class_for_reflow("함초롬바탕") == "hcr"
    assert face_class_for_reflow("없는글꼴") == "cjk"          # 폭표 없는 한글 글꼴 = 한글 1em
    assert face_class_for_reflow("굴림체").startswith("font:") or face_class_for_reflow("굴림체") == "fixedPitch"
    assert synthetic_bold_em("명조") == 50 and synthetic_bold_em("바탕") == 0


def test_glyph_width_spacing_delta_and_lang_slot():
    st = CharStyle(height=1000, face="없는글꼴")
    w0, sp0 = glyph_width("가", st)
    w1, sp1 = glyph_width("가", st, spacing_delta=-5)
    assert (w0, sp0) == (1000, 0)
    assert (w1, sp1) == (948, -52)                # 4·MulDiv(250, −5, 100) = 4·(−13)


def test_app_version_parsing():
    xml = '<hv:HCFVersion appVersion="13, 0, 0, 3901 WIN32LEWindows_10"/>'
    assert app_version(xml) == (13, 3901)
    assert app_version(None) == (None, None)


# ── 줄 나눔 ─────────────────────────────────────────────────────────
def test_split_units_char_mode_keeps_latin_runs():
    assert split_wrap_units("가나 abc다", "charAll") == ["가", "나", " ", "abc", "다"]
    assert split_wrap_units("가나 abc다", "keep") == ["가나", " ", "abc다"]


def test_wrap_char_mode_and_word_mode():
    text = "가나다라 마바사아"
    widths = [100] * len(text)
    # 글자 단위: 폭 650 → 6글자(가나다라+공백+마) 뒤에서 끊긴다
    assert simulate_wrap(text, 650, 650, "charAll", widths).starts == [0, 6]
    # 어절 단위: "마바사아" 가 통째로 다음 줄
    assert simulate_wrap(text, 650, 650, "keep", widths).starts == [0, 5]


def test_wrap_kinsoku():
    # 닫는 괄호는 줄 머리에 못 온다 → 직전 글자를 함께 내린다
    text = "가나다라)마"
    assert simulate_wrap(text, 400, 400, "charAll", [100] * len(text)).starts == [0, 3]
    # 여는 괄호는 줄 끝에 못 온다 → 괄호도 함께 내린다
    text = "가나다(라마"
    assert simulate_wrap(text, 400, 400, "charAll", [100] * len(text)).starts == [0, 3]


def test_wrap_ignores_last_char_spacing_for_overflow():
    text = "가나다라"
    widths = [110] * 4          # 자간 10 포함
    spacings = [10] * 4
    # 4글자 = 440 이지만 마지막 글자 자간 10 은 넘침 판정에서 빠진다 → 430 에 들어간다
    assert simulate_wrap(text, 430, 430, "charAll", widths, spacings).starts == [0]
    assert simulate_wrap(text, 430, 430, "charAll", widths).starts == [0, 3]


def test_plan_boundaries_pull_and_push_with_kinsoku():
    from pyhwpxlib.autofit.engine import _plan_boundaries
    text = "가나다 라마(바사)아 자차"
    e = text.index("사")                          # "(바|사)" 에서 잘림
    # 당김: 단어 꼬리 + 줄 머리 금칙 ")" 까지 윗줄로
    assert _plan_boundaries(text, [0, e], {1: "pull"}) == [0, text.index("아")]
    # 밀기: 단어 머리 + 줄 끝 금칙 "(" 까지 아랫줄로
    assert _plan_boundaries(text, [0, e], {1: "push"}) == [0, text.index("(")]
    # 단어가 줄 전체면 밀 수 없다
    assert _plan_boundaries("가나다라마", [0, 3], {1: "push"}) is None


def test_find_splits():
    text = "가나다 라마바"
    assert find_splits(text, [0, 2]) == [1]       # "가나|다"
    assert find_splits(text, [0, 4]) == []        # 공백 뒤


# ── 문서 단위 ───────────────────────────────────────────────────────
def _make_doc(tmp_path, split_word="저녁까지", cut=2, slack=200, lines_width=None,
              store_scale=1.0, linesegs=True, mutate=None, text=None):
    """TEXT 한 문단 문서. split_word 의 cut 글자 뒤에서 줄이 나뉘도록 lineseg 를 주입한다.

    가용 폭 = 첫 줄 내용 폭 + slack — 조판 모델이 같은 줄 나눔을 내도록 맞춘 값.
    """
    TEXT = text or globals()["TEXT"]
    path = tmp_path / "src.hwpx"
    b = HwpxBuilder()
    b.add_paragraph(TEXT)
    b.save(str(path))

    with zipfile.ZipFile(path) as z:
        files = {i.filename: z.read(i.filename) for i in z.infolist()}
        infos = z.infolist()
    # 글자 단위 줄 나눔 문단으로 (저장 속성 이름은 반대: KEEP_WORD = 글자 단위)
    files["Contents/header.xml"] = files["Contents/header.xml"].replace(
        b'breakNonLatinWord="BREAK_WORD"', b'breakNonLatinWord="KEEP_WORD"')
    styles = load_styles(files["Contents/header.xml"], files["version.xml"].decode())
    root = etree.fromstring(files["Contents/section0.xml"])
    p = next(p for p in root.iter(f"{HP}p") if TEXT in "".join(p.itertext()))
    model = build_para_model(p, styles)
    assert model.geom.mode == "charAll"
    ws, _ = model.widths(styles)
    pos = TEXT.index(split_word) + cut
    width = lines_width or int(sum(ws[:pos])) + slack
    # 둘째 줄부터는 모델로 이어서 나눈다 (모델과 일치하는 저장본)
    starts = [0, pos]
    rest = simulate_wrap(TEXT[pos:], width, width, "charAll", ws[pos:]).starts
    starts += [pos + s for s in rest[1:]]
    if linesegs:
        lsa = etree.SubElement(p, f"{HP}linesegarray")
        for i, s in enumerate(starts):
            # store_scale: 저장된 줄 폭이 조판 모델과 어긋난 문서(구판 저장본·대체 글꼴) 흉내
            etree.SubElement(lsa, f"{HP}lineseg", textpos=str(s), vertpos=str(i * 1600), vertsize="1000",
                             textheight="1000", baseline="850", spacing="600", horzpos="0",
                             horzsize=str(int(width * store_scale)), flags="393216")
    if mutate:
        mutate(p)
    raw = files["Contents/section0.xml"]
    files["Contents/section0.xml"] = raw[: raw.index(b"?>") + 2] + etree.tostring(root, encoding="unicode").encode()
    with zipfile.ZipFile(path, "w") as z:
        for info in infos:
            z.writestr(info, files[info.filename])
    return str(path), starts


def _line_starts(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("Contents/section0.xml").decode()
    para = next(m.group(0) for m in re.finditer(r"<hp:p[ >].*?</hp:p>", xml, re.S) if "도서관은" in m.group(0))
    return [int(v) for v in re.findall(r'<hp:lineseg textpos="(\d+)"', para)], para


def test_detect_reports_split_without_writing(tmp_path):
    src, starts = _make_doc(tmp_path)
    rep = detect_word_splits(src)
    assert rep.splits_found >= 1 and rep.splits_fixed == 0
    assert rep.paragraphs[0].splits[0] == "저녁|까지"
    assert rep.output is None


def test_autofit_pulls_tail_and_verifies(tmp_path):
    src, starts = _make_doc(tmp_path)             # "저녁|까지": 앞 2 ≥ 뒤 2 → 당김
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out)
    assert [p.status for p in rep.paragraphs] == ["fixed"]
    assert rep.splits_fixed == rep.splits_found >= 1
    assert extract_text(src) == extract_text(out)             # 글자는 그대로
    new_starts, para = _line_starts(out)
    assert not find_splits(TEXT, new_starts)                  # 단어 분할 없음
    # 첫 경계는 단어 경계로: 당기면 "문을" 앞, 밀면 "저녁까지" 앞 (자간이 작은 쪽을 고른다)
    assert new_starts[1] in (TEXT.index("문을"), TEXT.index("저녁까지"))
    # 자간이 다른 charPr 로 run 이 나뉘고 header 에 charPr 가 늘었다
    assert len(re.findall(r"<hp:run ", para)) >= 2
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        n0 = len(re.findall(rb"<hh:charPr ", a.read("Contents/header.xml")))
        hdr = b.read("Contents/header.xml")
        assert len(re.findall(rb"<hh:charPr ", hdr)) > n0
        assert int(re.search(rb'<hh:charProperties itemCnt="(\d+)"', hdr).group(1)) == len(re.findall(rb"<hh:charPr ", hdr))
        assert a.namelist() == b.namelist()
        untouched = [n for n in a.namelist() if n not in ("Contents/header.xml", "Contents/section0.xml")]
        assert all(a.read(n) == b.read(n) for n in untouched)
    assert detect_word_splits(out).splits_found == 0          # 다시 돌려도 남은 분할 없음
    assert 0 < rep.paragraphs[0].max_delta <= 15


def test_autofit_pushes_head_when_tail_is_longer(tmp_path):
    src, starts = _make_doc(tmp_path, split_word="데스크를", cut=1)     # "데|스크를": 앞 1 < 뒤 3 → 밀기
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out)
    assert rep.paragraphs[0].status == "fixed"
    new_starts, _ = _line_starts(out)
    assert TEXT.index("데스크를") in new_starts
    assert not find_splits(TEXT, new_starts)


def test_unverified_paragraph_untouched_by_default(tmp_path):
    # 가용 폭을 모델 계산보다 훨씬 넓게 적은 저장본 — 모델이 원본 줄 나눔을 재현하지 못한다
    src, starts = _make_doc(tmp_path, slack=6000)
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out)
    assert rep.paragraphs[0].status == "unverified" and not rep.paragraphs[0].applied
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        assert a.read("Contents/section0.xml") == b.read("Contents/section0.xml")
        assert a.read("Contents/header.xml") == b.read("Contents/header.xml")
    out2 = str(tmp_path / "out2.hwpx")
    rep2 = autofit_spacing(src, out2, allow_unverified=True)
    assert rep2.paragraphs[0].applied
    assert not find_splits(TEXT, _line_starts(out2)[0])
    assert extract_text(src) == extract_text(out2)


def test_limit_exceeded_is_reported_not_applied(tmp_path):
    src, _ = _make_doc(tmp_path)
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out, max_percent=1)
    assert rep.paragraphs[0].status == "manual" and rep.splits_fixed == 0
    assert len(rep.manual_fix_needed) == 1
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        assert a.read("Contents/section0.xml") == b.read("Contents/section0.xml")


def test_document_without_splits_is_byte_identical(tmp_path):
    src = str(tmp_path / "plain.hwpx")
    b = HwpxBuilder()
    b.add_paragraph("짧은 문단")
    b.save(src)
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out)
    assert rep.splits_found == 0
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as z:
        assert all(a.read(n) == z.read(n) for n in a.namelist())


def test_cli_exit_codes(tmp_path):
    from pyhwpxlib.cli import main
    src, _ = _make_doc(tmp_path)
    out = str(tmp_path / "cli.hwpx")
    with pytest.raises(SystemExit) as e:
        main(["autofit-spacing", src, "-o", out])
    assert e.value.code == 0
    with pytest.raises(SystemExit) as e:
        main(["autofit-spacing", src, "--dry-run", "--max-percent", "1"])
    assert e.value.code == 1


# ── 기준선 검증 · 글자 아닌 항목 · 줄 예측 (0.20.1) ─────────────────
def test_anchor_verification_when_model_cannot_reproduce(tmp_path):
    """저장된 줄 폭이 모델과 12% 어긋난 문서 — 모델은 원본을 재현 못 하지만 저장된 줄을
    근거로(기준선 검증) 조정한다."""
    # 줄이 충분히 길어야 한도(15%) 안에서 조정된다 — 38번째 글자("운영|하며")에서 잘린 두 줄 문단
    src, starts = _make_doc(tmp_path, split_word="운영하며", cut=2, store_scale=0.88)
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out)
    pr = rep.paragraphs[0]
    assert pr.status == "fixed" and pr.verified_by == "anchor" and pr.applied
    assert not find_splits(TEXT, _line_starts(out)[0])
    assert extract_text(src) == extract_text(out)


def test_anchor_check_rejects_narrower_next_unit():
    """다음에 올 덩어리가 원래 넘쳤던 덩어리보다 좁으면 줄 나눔 유지를 보장할 수 없다."""
    from pyhwpxlib.autofit.engine import _Widths, _anchor_verified
    from pyhwpxlib.autofit.para import Char, ParaModel
    from pyhwpxlib.autofit.styles import ParaGeom, Styles

    text = "가나다라마바 1사"
    styles = Styles(char={"0": CharStyle(height=1000, face="없는글꼴")})
    m = ParaModel(chars=[Char(c, "0", 0, i) for i, c in enumerate(text)], geom=ParaGeom(),
                  line_pos=[0, 5], line_widths=[5200, 5200])
    wd = _Widths(m, styles)
    # 원래: "가나다라마" / "바 1사" — 넘친 덩어리 "바"(1em). 경계를 7("1" 앞)로 당기면
    # 다음 덩어리는 "1"(0.55em)이라 더 좁다 → 보장 못 함
    deltas = [0] * len(text)
    assert not _anchor_verified(m, wd, [0, 5], [0, 7], deltas)
    # 줄 내용이 그대로면 통과
    assert _anchor_verified(m, wd, [0, 5], [0, 5], deltas)


def test_non_text_items_are_preserved(tmp_path):
    """책갈피(8단위 컨트롤)·강제 줄바꿈이 있는 문단도 조정하고, 요소는 그대로 남긴다."""
    def mutate(p):
        run = p.find(f"{HP}run")
        t = run.find(f"{HP}t")
        ctrl = etree.Element(f"{HP}ctrl")
        etree.SubElement(ctrl, f"{HP}bookmark", name="bm")
        run.insert(0, ctrl)
        for seg in p.find(f"{HP}linesegarray")[1:]:       # 컨트롤 8단위만큼 뒤로
            seg.set("textpos", str(int(seg.get("textpos")) + 8))

    src, starts = _make_doc(tmp_path, mutate=mutate)
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out)
    assert rep.paragraphs[0].status == "fixed" and rep.paragraphs[0].applied
    new_starts, para = _line_starts(out)
    assert para.count("<hp:bookmark") == 1 and para.count("<hp:ctrl>") == 1
    assert all(s == 0 or s >= 8 for s in new_starts)
    assert not find_splits(TEXT, [0] + [s - 8 for s in new_starts[1:]])
    assert extract_text(src) == extract_text(out)


def test_tab_in_changed_line_is_not_touched(tmp_path):
    """탭이 있는 줄은 폭을 알 수 없다 — 그 줄 내용이 바뀌는 조정은 하지 않는다."""
    def mutate(p):
        t = p.find(f"{HP}run").find(f"{HP}t")
        t.text = TEXT[:4]
        tab = etree.SubElement(t, f"{HP}tab", width="4000", leader="0", type="1")
        tab.tail = TEXT[4:]
        for seg in p.find(f"{HP}linesegarray")[1:]:
            seg.set("textpos", str(int(seg.get("textpos")) + 8))

    src, _ = _make_doc(tmp_path, mutate=mutate)
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out)
    pr = rep.paragraphs[0]
    assert not pr.applied or "<hp:tab" in _line_starts(out)[1]
    with zipfile.ZipFile(out) as z:
        assert z.read("Contents/section0.xml").count(b"<hp:tab") == 1


def test_predicts_lines_when_document_has_no_linesegs(tmp_path):
    """줄 정보가 없는 문서(HwpxBuilder 출력)는 가용 폭을 계산해 조판 모델로 줄을 예측한다."""
    long_text = " ".join([TEXT] * 3)
    src, _ = _make_doc(tmp_path, linesegs=False, text=long_text)
    rep = detect_word_splits(src)
    assert rep.splits_found > 0 and rep.no_lineseg_paragraphs == 0
    out = str(tmp_path / "out.hwpx")
    rep = autofit_spacing(src, out)
    assert rep.paragraphs and all(p.verified_by in ("predicted", "") for p in rep.paragraphs)
    if rep.splits_fixed:
        assert detect_word_splits(out).splits_found < rep.splits_found
    assert "linesegarray" not in _line_starts(out)[1]         # 그 문단에 줄 정보를 지어내지 않는다
    assert extract_text(src) == extract_text(out)
    # 예측을 끄면 판단하지 못한 문단으로만 센다
    off = autofit_spacing(src, None, predict_lines=False)
    assert off.splits_found == 0 and off.no_lineseg_paragraphs >= 1


def test_line_capacity_indent_and_hanging():
    from pyhwpxlib.autofit.engine import line_capacity
    from pyhwpxlib.autofit.para import ParaModel
    from pyhwpxlib.autofit.styles import ParaGeom
    m = ParaModel(geom=ParaGeom(intent=1000), line_widths=[10000, 10000])
    assert (line_capacity(m, 0), line_capacity(m, 1)) == (9000, 10000)     # 들여쓰기: 첫 줄만 좁다
    m = ParaModel(geom=ParaGeom(intent=-1000), line_widths=[10000, 10000])
    assert (line_capacity(m, 0), line_capacity(m, 1)) == (10000, 9000)     # 내어쓰기: 둘째 줄부터 좁다
