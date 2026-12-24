# -*- coding: utf-8 -*-
"""문단의 줄 가용 폭 계산 — 줄 정보(lineseg)가 없는 문서용.

한컴은 영역 폭(본문·표 칸 안쪽)을 4 HWPUNIT 단위로 내린 뒤 문단 여백을 빼고, 1440 보다
좁히지 않는다 (규칙 출처: kordoc ``src/render/reflow.ts``, MIT).

지원 범위: 한 단 본문의 문단, 표 칸 안의 문단. 다단·글상자·머리말/꼬리말·각주 안은 None.
"""
from __future__ import annotations

from typing import Optional

from .para import HP
from .styles import ParaGeom

HS = "{http://www.hancom.co.kr/hwpml/2011/section}"


def _int(el, attr: str, default: int = 0) -> int:
    if el is None:
        return default
    try:
        return int(float(el.get(attr, default)))
    except (TypeError, ValueError):
        return default


class SectionGeometry:
    """구역 하나의 본문 폭. 구역 정의(secPr)를 찾지 못하면 body_width 는 None."""

    def __init__(self, root):
        self.body_width: Optional[int] = None
        self.columns = 1
        sec = next(root.iter(f"{HP}secPr"), None)
        if sec is None:
            return
        page = sec.find(f"{HP}pagePr")
        margin = page.find(f"{HP}margin") if page is not None else None
        if page is None or margin is None:
            return
        w, h = _int(page, "width"), _int(page, "height")
        # landscape="NARROWLY" 가 가로 방향(용지를 돌려 씀) — 저장된 width/height 는 세로 기준
        if page.get("landscape") == "NARROWLY":
            w, h = h, w
        self.body_width = w - _int(margin, "left") - _int(margin, "right") - _int(margin, "gutter")
        col = next(root.iter(f"{HP}colPr"), None)
        if col is not None:
            self.columns = max(1, _int(col, "colCount", 1))


def area_width(p, sec: SectionGeometry) -> Optional[int]:
    """문단이 놓인 영역의 안쪽 폭(HWPUNIT). 지원하지 않는 위치면 None."""
    parent = p.getparent()
    if parent is None:
        return None
    if parent.tag == f"{HS}sec":
        if sec.body_width is None or sec.columns != 1:
            return None
        return sec.body_width
    if parent.tag == f"{HP}subList":
        tc = parent.getparent()
        if tc is None or tc.tag != f"{HP}tc":
            return None                       # 글상자·캡션·머리말·각주 등
        if parent.get("lineWrap") == "SQUEEZE":
            return None
        size = tc.find(f"{HP}cellSz")
        if size is None:
            return None
        margin = None
        if tc.get("hasMargin") == "1":
            margin = tc.find(f"{HP}cellMargin")
        if margin is None:
            tbl = tc.getparent().getparent() if tc.getparent() is not None else None
            margin = tbl.find(f"{HP}inMargin") if tbl is not None else None
        return _int(size, "width") - _int(margin, "left") - _int(margin, "right")
    return None


def line_avail(area: int, geom: ParaGeom) -> int:
    """영역 폭에서 문단 여백을 뺀 줄 폭 (한컴이 lineseg horzsize 에 적는 값, 첫 줄 기준)."""
    return max(1440, (area // 4) * 4 - geom.margin_left - geom.margin_right)
