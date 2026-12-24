# -*- coding: utf-8 -*-
"""<hp:p> → 줄 나눔 계산용 문단 모델.

1차 범위: 글자만 있는 문단(<hp:t> 안의 강제 줄바꿈·묶음 빈칸·고정폭 빈칸 포함).
탭·개체·필드·각주 등이 섞인 문단은 ``supported=False`` 로 표시하고 건드리지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .metrics import CharStyle, glyph_width
from .styles import ParaGeom, Styles

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"

_DEFAULT_CHAR = CharStyle()
_DEFAULT_GEOM = ParaGeom()
# <hp:t> 안에서 글자 하나로 취급하는 요소 → 줄 나눔용 문자
_INLINE_CHARS = {"lineBreak": "\n", "nbSpace": "\u00a0", "fwSpace": "\u2005"}


@dataclass
class Char:
    ch: str            # 줄 나눔용 문자 (묶음 빈칸 = U+00A0, 강제 줄바꿈 = "\n")
    cp_id: str         # charPrIDRef
    run: int           # 원래 run 순번
    u16: int           # 문단 안 UTF-16 위치 (lineseg textpos 단위)
    elem: Optional[str] = None   # <hp:t> 안 요소 이름(lineBreak 등), 일반 글자는 None


@dataclass
class ParaModel:
    chars: List[Char] = field(default_factory=list)
    supported: bool = True
    reason: str = ""
    geom: ParaGeom = field(default_factory=ParaGeom)
    line_pos: List[int] = field(default_factory=list)      # lineseg textpos (UTF-16)
    line_widths: List[int] = field(default_factory=list)   # lineseg horzsize

    @property
    def text(self) -> str:
        return "".join(c.ch for c in self.chars)

    @property
    def u16_len(self) -> int:
        if not self.chars:
            return 0
        last = self.chars[-1]
        return last.u16 + (2 if ord(last.ch) > 0xFFFF else 1)

    def index_of_u16(self, pos: int) -> Optional[int]:
        """UTF-16 위치 → chars 인덱스 (글자 경계가 아니면 None)."""
        lo, hi = 0, len(self.chars)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.chars[mid].u16 < pos:
                lo = mid + 1
            else:
                hi = mid
        if lo < len(self.chars) and self.chars[lo].u16 == pos:
            return lo
        if lo == len(self.chars) and pos == self.u16_len:
            return lo
        return None

    def line_starts(self) -> Optional[List[int]]:
        """저장된 줄 시작 위치를 chars 인덱스로. 어긋나면 None."""
        out = []
        for p in self.line_pos:
            i = self.index_of_u16(p)
            if i is None:
                return None
            out.append(i)
        return out

    def widths(self, styles: Styles, deltas: Optional[List[int]] = None):
        """글자별 (폭, 자간 몫) 목록. deltas[i]: i번째 글자 자간에 더할 %."""
        ws, sps = [], []
        for i, c in enumerate(self.chars):
            if c.ch == "\n":
                ws.append(0)
                sps.append(0)
                continue
            st = styles.char.get(c.cp_id, _DEFAULT_CHAR)
            ch = " " if c.ch == "\u00a0" else c.ch
            w, sp = glyph_width(ch, st, spacing_delta=deltas[i] if deltas else 0)
            ws.append(w)
            sps.append(sp)
        return ws, sps


def build_para_model(p, styles: Styles) -> ParaModel:
    """lxml <hp:p> 요소 → ParaModel."""
    m = ParaModel(geom=styles.para.get(p.get("paraPrIDRef", "0"), _DEFAULT_GEOM))
    pos = 0

    def unsupported(reason: str) -> ParaModel:
        m.supported = False
        m.reason = reason
        return m

    for ri, run in enumerate(p.findall(f"{HP}run")):
        cp_id = run.get("charPrIDRef", "0")
        if set(run.attrib) - {"charPrIDRef"}:
            return unsupported("run 속성")
        for child in run:
            if not isinstance(child.tag, str):
                continue
            if child.tag != f"{HP}t":
                return unsupported(child.tag.split("}")[-1])
            if child.attrib:
                return unsupported("t 속성")

            def put(s: Optional[str]) -> None:
                nonlocal pos
                for ch in s or "":
                    m.chars.append(Char(ch, cp_id, ri, pos))
                    pos += 2 if ord(ch) > 0xFFFF else 1

            put(child.text)
            for sub in child:
                name = sub.tag.split("}")[-1] if isinstance(sub.tag, str) else ""
                ch = _INLINE_CHARS.get(name)
                if ch is None:
                    return unsupported(name or "comment")
                m.chars.append(Char(ch, cp_id, ri, pos, elem=name))
                pos += 1
                put(sub.tail)

    lsa = p.find(f"{HP}linesegarray")
    if lsa is not None:
        for seg in lsa.findall(f"{HP}lineseg"):
            try:
                m.line_pos.append(int(seg.get("textpos", "0")))
                m.line_widths.append(int(seg.get("horzsize", "0")))
            except ValueError:
                return unsupported("lineseg")
    if m.geom.heading:
        return unsupported("번호·글머리표 문단")
    if m.geom.squeeze:
        return unsupported("한 줄로 입력")
    return m
