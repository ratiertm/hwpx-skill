# -*- coding: utf-8 -*-
"""hwpx2html 제목 구조(h1~h6)·각주 출력 테스트.

0.18.4까지 제목은 charPr 글자 크기 휴리스틱만 있어 스타일 기반(개요 N /
Outline N, paraPr <hh:heading type="OUTLINE">) 제목이 <p>로 떨어졌고,
각주(<hp:ctrl><hp:footNote>)는 출력에서 통째로 빠졌다.
(벤치마크 synthetic 01_paragraphs headings 0%, 09_footnotes 0%)
"""
import zipfile

import pytest

from pyhwpxlib.html_converter import convert_hwpx_to_html

_HH = "http://www.hancom.co.kr/hwpml/2011/head"
_HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"

_HEADER = f"""<?xml version="1.0" encoding="UTF-8"?>
<hh:head xmlns:hh="{_HH}" version="1.4" secCnt="1">
  <hh:refList>
    <hh:paraProperties>
      <hh:paraPr id="0"><hh:heading type="NONE" idRef="0" level="0"/></hh:paraPr>
      <hh:paraPr id="2"><hh:heading type="OUTLINE" idRef="0" level="0"/></hh:paraPr>
      <hh:paraPr id="3"><hh:heading type="OUTLINE" idRef="0" level="1"/></hh:paraPr>
    </hh:paraProperties>
    <hh:styles>
      <hh:style id="0" type="PARA" name="바탕글" engName="Normal" paraPrIDRef="0" charPrIDRef="0"/>
      <hh:style id="2" type="PARA" name="개요 1" engName="Outline 1" paraPrIDRef="2" charPrIDRef="0"/>
      <hh:style id="3" type="PARA" name="개요 2" engName="Outline 2" paraPrIDRef="3" charPrIDRef="0"/>
    </hh:styles>
  </hh:refList>
</hh:head>"""

_SECTION = f"""<?xml version="1.0" encoding="UTF-8"?>
<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="{_HP}">
  <hp:p id="0" paraPrIDRef="2" styleIDRef="2"><hp:run charPrIDRef="0"><hp:t>추진계획 제목</hp:t></hp:run></hp:p>
  <hp:p id="1" paraPrIDRef="3" styleIDRef="3"><hp:run charPrIDRef="0"><hp:t>세부 과제</hp:t></hp:run></hp:p>
  <hp:p id="2" paraPrIDRef="3" styleIDRef=""><hp:run charPrIDRef="0"><hp:t>스타일 없이 paraPr만 outline</hp:t></hp:run></hp:p>
  <hp:p id="3" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">
    <hp:t>본문 문단이다.</hp:t>
    <hp:ctrl><hp:footNote number="1"><hp:subList><hp:p id="0" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0"><hp:t>첫 번째 각주 내용</hp:t></hp:run></hp:p></hp:subList></hp:footNote></hp:ctrl>
    <hp:t>이어지는 본문.</hp:t>
  </hp:run></hp:p>
  <hp:p id="4" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">
    <hp:t>두 번째 문단</hp:t>
    <hp:ctrl><hp:footNote number="2"><hp:subList><hp:p id="0" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0"><hp:t>두 번째 각주 내용</hp:t></hp:run></hp:p></hp:subList></hp:footNote></hp:ctrl>
  </hp:run></hp:p>
</hs:sec>"""


@pytest.fixture()
def fixture_hwpx(tmp_path):
    path = str(tmp_path / "fixture.hwpx")
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Contents/header.xml", _HEADER)
        zf.writestr("Contents/section0.xml", _SECTION)
    return path


def test_outline_style_becomes_heading(fixture_hwpx):
    html = convert_hwpx_to_html(fixture_hwpx)
    assert "<h1>추진계획 제목</h1>" in html
    assert "<h2>세부 과제</h2>" in html


def test_parapr_outline_without_style(fixture_hwpx):
    """styleIDRef가 비어도 paraPr의 heading type=OUTLINE으로 감지."""
    html = convert_hwpx_to_html(fixture_hwpx)
    assert "<h2>스타일 없이 paraPr만 outline</h2>" in html


def test_body_paragraph_stays_p(fixture_hwpx):
    html = convert_hwpx_to_html(fixture_hwpx)
    assert "<p>본문 문단이다." in html


def test_footnote_text_in_output(fixture_hwpx):
    html = convert_hwpx_to_html(fixture_hwpx)
    assert "첫 번째 각주 내용" in html
    assert "두 번째 각주 내용" in html


def test_footnote_marker_and_section(fixture_hwpx):
    html = convert_hwpx_to_html(fixture_hwpx)
    # 본문 anchor 위치에 마커
    assert '본문 문단이다.<sup class="footnote-ref">1)</sup>이어지는 본문.' in html
    # 문서 끝 각주 섹션, 순서 보존
    assert '<section class="footnotes">' in html
    assert html.index("첫 번째 각주 내용") < html.index("두 번째 각주 내용")
    # 각주 내용이 본문 <p>로 중복 출력되면 안 됨
    assert "<p>첫 번째 각주 내용</p>" not in html


def test_benchmark_synthetic_cases():
    """HWP_BENCH_CORPUS 환경변수가 가리키는 hwp-parser-bench synthetic
    코퍼스로 01(제목)·09(각주) 실제 파일 검증 (미설정 시 skip)."""
    import os
    import pathlib
    corpus = os.environ.get("HWP_BENCH_CORPUS", "")
    if not corpus:
        pytest.skip("HWP_BENCH_CORPUS not set")
    base = pathlib.Path(corpus)
    html = convert_hwpx_to_html(str(base / "01_paragraphs.hwpx"))
    assert "<h1>2026년 디지털 행정 추진계획</h1>" in html
    assert "<h2>1. 세부 과제</h2>" in html
    html = convert_hwpx_to_html(str(base / "09_footnotes.hwpx"))
    assert "2023년 4월 14일 대통령 주재 회의에서 발표" in html
