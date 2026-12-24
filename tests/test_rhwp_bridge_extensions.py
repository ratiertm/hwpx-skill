"""Smoke tests for rhwp_bridge HTML / render tree / canvas-count extensions."""
from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.smoke

wasmtime = pytest.importorskip("wasmtime")
from pyhwpxlib.rhwp_bridge import RhwpDocument, RhwpEngine  # noqa: E402

@pytest.fixture(scope="module")
def doc(tmp_path_factory) -> RhwpDocument:
    """한 쪽짜리 문서를 직접 만들어 쓴다 — 저장소 밖 샘플에 기대지 않아 CI에서도 돈다."""
    from pyhwpxlib.builder import HwpxBuilder

    path: Path = tmp_path_factory.mktemp("rhwp") / "smoke.hwpx"
    b = HwpxBuilder()
    b.add_heading("내부결재 시험 문서", level=1)
    b.add_paragraph("신규 계약 체결과 관련하여 아래와 같이 보고합니다.")
    b.add_table([["항목", "내용"], ["계약명", "시험 계약"], ["계약 금액", "1,000,000원"]])
    b.add_paragraph("끝.")
    b.save(str(path))
    engine = RhwpEngine()
    return engine.load(str(path))


def test_render_page_html_returns_string(doc: RhwpDocument) -> None:
    html = doc.render_page_html(0)
    assert isinstance(html, str)
    assert len(html) > 100
    assert "<" in html and ">" in html


def test_get_page_render_tree_has_bbox(doc: RhwpDocument) -> None:
    tree = doc.get_page_render_tree(0)
    assert isinstance(tree, dict)
    assert "bbox" in tree and "children" in tree
    bbox = tree["bbox"]
    assert bbox["w"] > 0 and bbox["h"] > 0


def test_render_page_canvas_count_positive(doc: RhwpDocument) -> None:
    count = doc.render_page_canvas_count(0)
    assert isinstance(count, int)
    assert count > 0


def test_render_tree_detects_one_page_fit(doc: RhwpDocument) -> None:
    """Task #12 precursor: verify all content fits within page bbox."""
    tree = doc.get_page_render_tree(0)
    page_h = tree["bbox"]["h"]

    def max_y_extent(node: dict) -> float:
        b = node.get("bbox", {})
        y, h = b.get("y", 0), b.get("h", 0)
        return max([y + h] + [max_y_extent(c) for c in node.get("children", [])])

    content_end = max_y_extent(tree)
    assert content_end <= page_h + 1.0, f"content overflow: {content_end} > {page_h}"
