# -*- coding: utf-8 -*-
"""병합 셀(colspan/rowspan) 읽기 경로 테스트.

HWPX에서 병합 정보는 <hp:tc>의 속성이 아니라 자식 요소 <hp:cellSpan>에 있다.
writer(blueprint/encoder)는 올바르게 쓰지만, html_converter와 reader가
tc 속성에서 읽어 항상 1이 되는 버그가 있었다 (0.18.3까지).

벤치마크: ai-dev.selfdeveloper01.com/posts/hwp-parser-benchmark/ (표 셀 위치 82.5%)
"""
import zipfile

import pytest

from pyhwpxlib import HwpxBuilder
from pyhwpxlib.reader import HwpxDocument
from pyhwpxlib.html_converter import convert_hwpx_to_html


@pytest.fixture()
def merged_hwpx(tmp_path):
    """2단 머리글 표: 구분 | 2025년(2칸 병합) | 2026년(2칸 병합)."""
    path = str(tmp_path / "merged.hwpx")
    doc = HwpxBuilder()
    doc.add_table(
        [["구분", "2025년", "", "2026년", ""],
         ["", "상반기", "하반기", "상반기", "하반기"],
         ["서울", "80", "92", "52", "12"]],
        merge_info=[(0, 1, 0, 2), (0, 3, 0, 4)],
    )
    doc.save(path)
    return path


def test_writer_emits_cellspan_child(merged_hwpx):
    """전제 확인: writer는 <hp:cellSpan colSpan="2"/> 자식 요소로 쓴다."""
    with zipfile.ZipFile(merged_hwpx) as zf:
        xml = zf.read("Contents/section0.xml").decode("utf-8")
    assert 'colSpan="2"' in xml


def test_reader_parses_colspan(merged_hwpx):
    doc = HwpxDocument.open(merged_hwpx)
    table = doc.sections[0].tables[0]
    row0 = [c for c in table.cells if c.row == 0]
    spans = sorted(c.col_span for c in row0)
    assert spans == [1, 2, 2], f"row0 col_spans = {spans}"
    # col_idx 누적 검증: 병합 반영 시 2026년 셀은 col=3
    cell_2026 = next(c for c in row0 if c.text == "2026년")
    assert cell_2026.col == 3, f"2026년 cell col = {cell_2026.col}"


def test_html_has_colspan(merged_hwpx):
    html = convert_hwpx_to_html(merged_hwpx)
    assert 'colspan="2"' in html


def test_reader_parses_rowspan(tmp_path):
    path = str(tmp_path / "rowspan.hwpx")
    doc = HwpxBuilder()
    # 세로 병합: "서울"이 2행 병합
    doc.add_table(
        [["지역", "분기", "값"],
         ["서울", "1분기", "10"],
         ["", "2분기", "20"]],
        merge_info=[(1, 0, 2, 0)],
    )
    doc.save(path)

    parsed = HwpxDocument.open(path)
    table = parsed.sections[0].tables[0]
    seoul = next(c for c in table.cells if c.text == "서울")
    assert seoul.row_span == 2, f"서울 row_span = {seoul.row_span}"

    html = convert_hwpx_to_html(path)
    assert 'rowspan="2"' in html
