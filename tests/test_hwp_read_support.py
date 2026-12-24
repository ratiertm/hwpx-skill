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
