# -*- coding: utf-8 -*-
"""HWP 5.0 읽기 경로 테스트.

0.18.6까지 extract_text/extract_markdown/extract_html/HwpxDocument.open/
convert_hwpx_to_html은 HWPX(zip)만 받았다. HWP 5.x(OLE2) 파일은
hwp2hwpx.convert로 임시 변환 후 동일 경로로 읽는다 (olefile 필요).
확장자가 아니라 매직 바이트로 판별한다.
"""
import os
import pathlib
import shutil

import pytest

olefile = pytest.importorskip("olefile")

from pyhwpxlib.reader import HwpxDocument, extract_text
from pyhwpxlib.html_converter import convert_hwpx_to_html

_CORPUS = os.environ.get("HWP_BENCH_CORPUS", "")

needs_corpus = pytest.mark.skipif(not _CORPUS, reason="HWP_BENCH_CORPUS not set")


@needs_corpus
def test_open_hwp_directly():
    doc = HwpxDocument.open(str(pathlib.Path(_CORPUS) / "02_simple_table.hwp"))
    assert doc.sections, "no sections parsed"
    assert doc.sections[0].tables, "no table parsed from HWP"


@needs_corpus
def test_extract_text_from_hwp():
    text = extract_text(str(pathlib.Path(_CORPUS) / "01_paragraphs.hwp"))
    assert "2026년 디지털 행정 추진계획" in text


@needs_corpus
def test_hwpx2html_from_hwp():
    html = convert_hwpx_to_html(str(pathlib.Path(_CORPUS) / "02_simple_table.hwp"))
    assert "<table>" in html


@needs_corpus
def test_extension_does_not_matter(tmp_path):
    """확장자가 .hwpx여도 내용이 OLE(HWP)면 변환해서 읽는다."""
    src = pathlib.Path(_CORPUS) / "01_paragraphs.hwp"
    disguised = tmp_path / "disguised.hwpx"
    shutil.copy(src, disguised)
    text = extract_text(str(disguised))
    assert "2026년 디지털 행정 추진계획" in text


def test_unknown_format_raises(tmp_path):
    bad = tmp_path / "not_a_doc.hwpx"
    bad.write_bytes(b"hello world, not a zip nor ole")
    with pytest.raises(Exception):
        HwpxDocument.open(str(bad))


@needs_corpus
def test_hwp_footnote_content_preserved():
    """hwp2hwpx가 각주 '내용'(ctrl 'fn  ')을 <hp:footNote>로 변환한다 (0.19.1)."""
    html = convert_hwpx_to_html(str(pathlib.Path(_CORPUS) / "09_footnotes.hwp"))
    assert "2023년 4월 14일 대통령 주재 회의에서 발표" in html
    assert "행정안전부·과학기술정보통신부 공동 지침" in html
    # 본문도 온전해야 함
    assert "디지털플랫폼정부 실현계획을 발표했다" in html


@needs_corpus
def test_hwp_floating_picture_caption_preserved():
    """hwp2hwpx가 그림(GSO $pic) 캡션을 <hp:caption>으로 변환한다 (0.19.2)."""
    html = convert_hwpx_to_html(str(pathlib.Path(_CORPUS) / "13_floating_caption.hwp"))
    body = html.index("저녁까지 문을 연다")
    cap = html.index("그림 1. 야간 개관 안내")
    nxt = html.index("안내문은 입구에 있다")
    # 캡션은 앵커 문단 뒤, 다음 문단 앞
    assert body < cap < nxt


def test_gso_layout_bits_mapping():
    """GSO CTRL_HEADER 속성 비트 → textWrap/pos/sz 매핑 (0.19.3)."""
    from types import SimpleNamespace
    from pyhwpxlib.hwp2hwpx import _apply_gso_layout

    obj = SimpleNamespace(sz=SimpleNamespace(), pos=SimpleNamespace())
    # 13_floating_caption 그림의 실제 속성값
    _apply_gso_layout(obj, 0x240A2B10)
    assert obj.text_wrap == "SQUARE"
    assert obj.text_flow == "BOTH_SIDES"
    assert obj.numbering_type.value == "PICTURE"
    assert obj.sz.width_rel_to == "ABSOLUTE"
    assert obj.sz.height_rel_to == "ABSOLUTE"
    assert obj.sz.protect is False
    p = obj.pos
    assert (p.treat_as_char, p.affect_line_spacing) == (False, False)
    assert (p.vert_rel_to, p.vert_align) == ("PARA", "TOP")
    assert (p.horz_rel_to, p.horz_align) == ("PARA", "RIGHT")
    assert (p.flow_with_text, p.allow_overlap) == (True, False)

    # 글자처럼 취급 + 줄간격 반영 + 글 앞으로 + 겹침 허용
    _apply_gso_layout(obj, 0x01 | 0x04 | (3 << 21) | (1 << 14))
    assert obj.text_wrap == "IN_FRONT_OF_TEXT"
    assert (obj.pos.treat_as_char, obj.pos.affect_line_spacing) == (True, True)
    assert obj.pos.allow_overlap is True


@needs_corpus
def test_hwp_floating_picture_layout_preserved(tmp_path):
    """hwp2hwpx 그림 배치가 원본 HWPX와 같다 (0.19.3)."""
    import re
    import zipfile
    from pyhwpxlib.hwp2hwpx import convert

    out = tmp_path / "out.hwpx"
    convert(str(pathlib.Path(_CORPUS) / "13_floating_caption.hwp"), str(out))
    xml = zipfile.ZipFile(out).read("Contents/section0.xml").decode()
    pic = re.search(r"<hp:pic [^>]*>", xml).group(0)
    pos = re.search(r"<hp:pos [^>]*>", xml).group(0)
    assert 'textWrap="SQUARE"' in pic and 'numberingType="PICTURE"' in pic
    for attr in ('affectLSpacing="0"', 'flowWithText="1"', 'allowOverlap="0"',
                 'horzRelTo="PARA"', 'horzAlign="RIGHT"'):
        assert attr in pos


@needs_corpus
def test_extract_markdown_headings_footnotes_captions():
    """reader 경로 extract_markdown: 개요 제목·각주·캡션 (0.19.3)."""
    from pyhwpxlib.reader import extract_markdown

    md = extract_markdown(str(pathlib.Path(_CORPUS) / "01_paragraphs.hwp"))
    assert any(line.startswith("# ") for line in md.splitlines())

    md = extract_markdown(str(pathlib.Path(_CORPUS) / "09_footnotes.hwpx"))
    assert "디지털플랫폼정부 실현계획을 발표했다.[^1]" in md
    assert "[^1]: 2023년 4월 14일 대통령 주재 회의에서 발표" in md
    assert "[^2]: 행정안전부·과학기술정보통신부 공동 지침" in md

    md = extract_markdown(str(pathlib.Path(_CORPUS) / "13_floating_caption.hwp"))
    assert md.index("저녁까지 문을 연다") < md.index("그림 1. 야간 개관 안내") \
        < md.index("안내문은 입구에 있다")


def test_extract_markdown_table_in_reading_order(tmp_path):
    """표는 섹션 끝이 아니라 앵커 문단 위치에 출력된다 (0.19.3)."""
    from pyhwpxlib.builder import HwpxBuilder
    from pyhwpxlib.reader import extract_markdown, extract_text

    b = HwpxBuilder()
    b.add_paragraph("표 앞 문단")
    b.add_table([["항목", "값"], ["A", "1"]])
    b.add_paragraph("표 뒤 문단")
    b.add_footnote("각주 내용")
    path = tmp_path / "order.hwpx"
    b.save(str(path))

    md = extract_markdown(str(path))
    assert md.index("표 앞 문단") < md.index("| 항목 | 값 |") < md.index("표 뒤 문단")
    assert "[^1]: 각주 내용" in md
    # extract_text 동작은 그대로 (각주 내용·마커 없음)
    assert "각주 내용" not in extract_text(str(path))


@needs_corpus
@pytest.mark.parametrize("name", ["02_simple_table", "07_nested_table", "10_reading_order"])
def test_hwp_table_layout_matches_original(tmp_path, name):
    """hwp2hwpx 표 배치 속성이 원본 HWPX와 같다 (표도 GSO 공통 속성 비트 사용)."""
    import re
    import zipfile
    from pyhwpxlib.hwp2hwpx import convert

    def table_layouts(path):
        xml = zipfile.ZipFile(path).read("Contents/section0.xml").decode()
        keys = ("numberingType", "textWrap", "textFlow", "widthRelTo", "heightRelTo",
                "treatAsChar", "affectLSpacing", "flowWithText", "allowOverlap",
                "vertRelTo", "horzRelTo", "vertAlign", "horzAlign")
        out = []
        for m in re.finditer(r"<hp:tbl ([^>]*)>.*?(<hp:sz [^>]*>).*?(<hp:pos [^>]*>)", xml, re.S):
            attrs = dict(re.findall(r'(\w+)="([^"]*)"', " ".join(m.groups())))
            out.append({k: attrs.get(k) for k in keys})
        return out

    out = tmp_path / "out.hwpx"
    convert(str(pathlib.Path(_CORPUS) / f"{name}.hwp"), str(out))
    expected = table_layouts(str(pathlib.Path(_CORPUS) / f"{name}.hwpx"))
    assert expected and table_layouts(str(out)) == expected
