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
