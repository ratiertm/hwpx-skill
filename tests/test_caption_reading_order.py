# -*- coding: utf-8 -*-
"""떠 있는 개체 읽기 순서 + 캡션 출력 테스트.

0.18.5까지: (1) 문단 중간에 anchor된 떠 있는 그림(treatAsChar="0")이
문단 텍스트보다 먼저 출력되고, (2) <hp:caption> 텍스트는 통째로 누락.
기대 순서(벤치마크 13_floating_caption): 완성된 문장 → 캡션 → 다음 문단.
"""
import zipfile

import pytest

from pyhwpxlib.html_converter import convert_hwpx_to_html

_HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
_HC = "http://www.hancom.co.kr/hwpml/2011/core"

_HEADER = """<?xml version="1.0" encoding="UTF-8"?>
<hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" version="1.4" secCnt="1">
  <hh:refList><hh:styles>
    <hh:style id="0" type="PARA" name="바탕글" engName="Normal" paraPrIDRef="0" charPrIDRef="0"/>
  </hh:styles></hh:refList>
</hh:head>"""


def _pic(treat_as_char: str, caption_side: str = "BOTTOM",
         caption_text: str = "그림 1. 야간 개관 안내") -> str:
    return f"""<hp:pic id="1" zOrder="0" textWrap="SQUARE">
      <hp:pos treatAsChar="{treat_as_char}" vertRelTo="PARA" horzRelTo="PARA"/>
      <hc:img binaryItemIDRef="image1"/>
      <hp:caption side="{caption_side}" fullSz="0" width="8504" gap="850">
        <hp:subList><hp:p id="9" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">
          <hp:t>{caption_text}</hp:t>
        </hp:run></hp:p></hp:subList>
      </hp:caption>
    </hp:pic>"""


def _make(tmp_path, section_body: str) -> str:
    section = f"""<?xml version="1.0" encoding="UTF-8"?>
<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"
        xmlns:hp="{_HP}" xmlns:hc="{_HC}">
{section_body}
</hs:sec>"""
    path = str(tmp_path / "fixture.hwpx")
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Contents/header.xml", _HEADER)
        zf.writestr("Contents/section0.xml", section)
    return path


def test_floating_pic_reads_after_sentence(tmp_path):
    """문장 중간 anchor + 떠 있는 그림: 문장 → 그림 → 캡션 → 다음 문단."""
    path = _make(tmp_path, f"""
  <hp:p id="0" paraPrIDRef="0" styleIDRef="0">
    <hp:run charPrIDRef="0"><hp:t>도서관은 겨울에도 </hp:t></hp:run>
    <hp:run charPrIDRef="0">{_pic("0")}</hp:run>
    <hp:run charPrIDRef="0"><hp:t>저녁까지 문을 연다.</hp:t></hp:run>
  </hp:p>
  <hp:p id="1" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0"><hp:t>안내문은 입구에 있다.</hp:t></hp:run></hp:p>
""")
    html = convert_hwpx_to_html(path)
    assert "<p>도서관은 겨울에도 저녁까지 문을 연다.</p>" in html
    i_sent = html.index("도서관은 겨울에도 저녁까지")
    i_img = html.index("[Image: image1]")
    i_cap = html.index("그림 1. 야간 개관 안내")
    i_next = html.index("안내문은 입구에 있다")
    assert i_sent < i_img < i_cap < i_next


def test_caption_marked_as_caption_paragraph(tmp_path):
    path = _make(tmp_path, f"""
  <hp:p id="0" paraPrIDRef="0" styleIDRef="0">
    <hp:run charPrIDRef="0">{_pic("0")}</hp:run>
  </hp:p>
""")
    html = convert_hwpx_to_html(path)
    assert '<p class="caption">그림 1. 야간 개관 안내</p>' in html


def test_inline_pic_keeps_position_and_caption(tmp_path):
    """treatAsChar=1(글자처럼 취급)은 기존 위치 유지 + 캡션은 바로 뒤."""
    path = _make(tmp_path, f"""
  <hp:p id="0" paraPrIDRef="0" styleIDRef="0">
    <hp:run charPrIDRef="0">{_pic("1")}</hp:run>
    <hp:run charPrIDRef="0"><hp:t>본문 텍스트.</hp:t></hp:run>
  </hp:p>
""")
    html = convert_hwpx_to_html(path)
    i_img = html.index("[Image: image1]")
    i_cap = html.index("그림 1. 야간 개관 안내")
    i_text = html.index("본문 텍스트.")
    assert i_img < i_cap
    assert i_cap < i_text  # 기존 동작: 개체가 텍스트 앞


def test_table_caption_bottom_and_top(tmp_path):
    tbl = """<hp:tbl id="5" rowCnt="1" colCnt="1" cellSpacing="0">
      <hp:caption side="{side}" fullSz="0" width="8504" gap="850">
        <hp:subList><hp:p id="9" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">
          <hp:t>표 1. 분기별 현황</hp:t>
        </hp:run></hp:p></hp:subList>
      </hp:caption>
      <hp:tr><hp:tc borderFillIDRef="1"><hp:cellSpan colSpan="1" rowSpan="1"/>
        <hp:subList><hp:p id="8" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0"><hp:t>셀값</hp:t></hp:run></hp:p></hp:subList>
      </hp:tc></hp:tr>
    </hp:tbl>"""
    for side, expect_before in (("BOTTOM", False), ("TOP", True)):
        body = f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">{tbl.format(side=side)}</hp:run></hp:p>'
        html = convert_hwpx_to_html(_make(tmp_path / side, body)
                                    if (tmp_path / side).mkdir() or True else "")
        i_cap = html.index("표 1. 분기별 현황")
        i_tbl = html.index("<table>")
        assert (i_cap < i_tbl) == expect_before, f"side={side}"
        # 캡션 텍스트가 표 셀로 섞여 들어가면 안 됨
        assert "<td" in html and "셀값" in html


def test_benchmark_floating_caption_case():
    """벤치 synthetic 13번: 문장 → 캡션 → 다음 문단 순서 (HWP_BENCH_CORPUS 필요)."""
    import os
    import pathlib
    corpus = os.environ.get("HWP_BENCH_CORPUS", "")
    if not corpus:
        pytest.skip("HWP_BENCH_CORPUS not set")
    html = convert_hwpx_to_html(
        str(pathlib.Path(corpus) / "13_floating_caption.hwpx")
    )
    i_sent = html.index("도서관은 겨울에도 저녁까지 문을 연다.")
    i_cap = html.index("그림 1. 야간 개관 안내")
    i_next = html.index("안내문은 입구에 있다.")
    assert i_sent < i_cap < i_next
