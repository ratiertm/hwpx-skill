# -*- coding: utf-8 -*-
"""<hp:p> → 줄 나눔 계산용 문단 모델.

문단을 "항목" 열로 본다 — 글자 하나, 또는 글자가 아닌 요소(컨트롤·개체·탭 등) 하나.
글자가 아닌 항목은 줄 나눔용 자리 문자로 바꿔 두고(폭 0 컨트롤 = U+2060, 개체 = U+FFFC,
필드 끝 = U+FDD0, 탭 = "\\t"), lineseg textpos 계산을 위해 UTF-16 단위 수를 기록한다
(확장 컨트롤·개체·탭 = 8, 그 밖의 글자 = 1).

폭을 모르는 항목(탭, 개체, 각주 번호 등)이 있어도 그 항목이 줄을 옮기지 않으면 자간
조정에는 지장이 없다 — 판단은 engine 이 한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .metrics import CharStyle, glyph_width
from .styles import ParaGeom, Styles

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"

_DEFAULT_CHAR = CharStyle()
_DEFAULT_GEOM = ParaGeom()

ZERO = "\u2060"        # 폭 0 컨트롤
OBJ = "\ufffc"         # 개체·폭을 모르는 컨트롤
FIELD_END = "\ufdd0"

# <hp:t> 안 요소: (자리 문자, UTF-16 단위 수, 폭을 아는가)
_T_INLINE = {
    "lineBreak": ("\n", 1, True),
    "nbSpace": ("\u00a0", 1, True),
    "fwSpace": ("\u2005", 1, True),
    "tab": ("\t", 8, False),
    "markpenBegin": (ZERO, 0, True),
    "markpenEnd": (ZERO, 0, True),
}
# <hp:ctrl> 자식 중 폭이 0인 것 (모두 8단위)
_CTRL_ZERO = {
    "fieldBegin", "bookmark", "indexmark", "hiddenComment", "pageHiding", "colPr",
    "newNum", "header", "footer", "pageNumCtrl",
}
# 폭이 있지만 모르는 것 (번호 글자 등)
_CTRL_UNKNOWN = {"footNote", "endNote", "autoNum", "pageNum"}
# run 직속 개체 (모두 8단위, 폭 미상)
_RUN_OBJECTS = {
    "tbl", "pic", "rect", "line", "ellipse", "arc", "polygon", "curve", "connectLine",
    "container", "ole", "equation", "textart", "compose", "dutmal", "video",
    "btn", "checkBtn", "radioBtn", "comboBox", "edit", "listBox", "scrollBar",
}


@dataclass
class Char:
    """문단 항목 하나 (이름은 하위 호환 — 글자가 아닌 항목도 담는다)."""
    ch: str                      # 줄 나눔용 문자
    cp_id: str                   # 속한 run 의 charPrIDRef
    run: int                     # 원래 run 순번
    u16: int                     # 문단 안 UTF-16 위치 (lineseg textpos 단위)
    elem: Optional[str] = None   # 글자가 아닌 항목의 요소 이름
    units: int = 1               # UTF-16 단위 수
    known: bool = True           # 폭을 아는가 (False 면 줄을 옮길 수 없다)
    level: str = "t"             # 't' = <hp:t> 안, 'run' = run 직속
    node: object = None          # run 직속 요소(lxml) — 다시 쓸 때 그대로 옮긴다

    @property
    def is_text(self) -> bool:
        return self.elem is None


@dataclass
class ParaModel:
    chars: List[Char] = field(default_factory=list)
    supported: bool = True
    reason: str = ""
    geom: ParaGeom = field(default_factory=ParaGeom)
    line_pos: List[int] = field(default_factory=list)      # lineseg textpos (UTF-16)
    line_widths: List[int] = field(default_factory=list)   # lineseg horzsize
    #: 조판 모델로 문단 전체를 다시 조판해 볼 수 있는가 (모든 폭을 알고 머리 번호가 없음)
    modelable: bool = True
    #: 다시 쓸 수 없는 run 순번 (run·t 에 다른 속성이 있음)
    frozen_runs: set = field(default_factory=set)

    @property
    def text(self) -> str:
        return "".join(c.ch for c in self.chars)

    @property
    def u16_len(self) -> int:
        if not self.chars:
            return 0
        last = self.chars[-1]
        return last.u16 + last.units

    def index_of_u16(self, pos: int) -> Optional[int]:
        """UTF-16 위치 → 항목 인덱스 (항목 경계가 아니면 None)."""
        lo, hi = 0, len(self.chars)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.chars[mid].u16 < pos:
                lo = mid + 1
            else:
                hi = mid
        # 단위 0 항목(형광펜 표시)이 같은 위치에 겹치면 그 뒤 실제 항목을 가리킨다
        while lo < len(self.chars) and self.chars[lo].u16 == pos and self.chars[lo].units == 0 \
                and lo + 1 < len(self.chars) and self.chars[lo + 1].u16 == pos:
            lo += 1
        if lo < len(self.chars) and self.chars[lo].u16 == pos:
            return lo
        if lo == len(self.chars) and pos == self.u16_len:
            return lo
        return None

    def line_starts(self) -> Optional[List[int]]:
        """저장된 줄 시작 위치를 항목 인덱스로. 어긋나면 None."""
        out = []
        end = self.u16_len
        for p in self.line_pos:
            if out and p >= end:
                break                 # 문단 끝(또는 그 뒤)을 가리키는 빈 꼬리 줄 — 내용이 없다
            i = self.index_of_u16(p)
            if i is None or (out and i <= out[-1]):
                return None
            out.append(i)
        return out

    def width_of(self, i: int, styles: Styles, delta: int = 0):
        """항목 i 의 (폭, 자간 몫). 폭을 모르는 항목은 (0, 0)."""
        c = self.chars[i]
        if c.elem is not None and c.elem not in ("nbSpace", "fwSpace"):
            return 0, 0
        st = styles.char.get(c.cp_id, _DEFAULT_CHAR)
        return glyph_width(" " if c.ch == "\u00a0" else c.ch, st, spacing_delta=delta)

    def widths(self, styles: Styles, deltas: Optional[List[int]] = None):
        """항목별 (폭, 자간 몫) 목록. deltas[i]: i번째 항목 자간에 더할 %."""
        ws, sps = [], []
        for i in range(len(self.chars)):
            w, sp = self.width_of(i, styles, deltas[i] if deltas else 0)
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

    def add(ch, cp_id, ri, elem=None, units=1, known=True, level="t", node=None):
        nonlocal pos
        m.chars.append(Char(ch, cp_id, ri, pos, elem, units, known, level, node))
        pos += units
        if not known:
            m.modelable = False

    for ri, run in enumerate(p.findall(f"{HP}run")):
        cp_id = run.get("charPrIDRef", "0")
        if set(run.attrib) - {"charPrIDRef"}:
            m.frozen_runs.add(ri)
        for child in run:
            if not isinstance(child.tag, str):
                m.frozen_runs.add(ri)
                continue
            name = child.tag.split("}")[-1]
            if name == "t":
                if child.attrib:
                    m.frozen_runs.add(ri)
                for ch in child.text or "":
                    add(ch, cp_id, ri, units=2 if ord(ch) > 0xFFFF else 1)
                for sub in child:
                    sname = sub.tag.split("}")[-1] if isinstance(sub.tag, str) else ""
                    spec = _T_INLINE.get(sname)
                    if spec is None:
                        return unsupported(sname or "comment")
                    add(spec[0], cp_id, ri, elem=sname, units=spec[1], known=spec[2], node=sub)
                    for ch in sub.tail or "":
                        add(ch, cp_id, ri, units=2 if ord(ch) > 0xFFFF else 1)
            elif name == "ctrl":
                kids = [k for k in child if isinstance(k.tag, str)]
                if not kids:
                    return unsupported("빈 ctrl")
                for n, kid in enumerate(kids):
                    kname = kid.tag.split("}")[-1]
                    if kname == "fieldEnd":
                        ch, known = FIELD_END, True
                    elif kname in _CTRL_ZERO:
                        ch, known = ZERO, True
                    elif kname in _CTRL_UNKNOWN:
                        ch, known = OBJ, False
                    else:
                        return unsupported(kname)
                    add(ch, cp_id, ri, elem=kname, units=8, known=known, level="run",
                        node=child if n == 0 else None)
            elif name == "secPr":
                add(ZERO, cp_id, ri, elem=name, units=8, level="run", node=child)
            elif name in _RUN_OBJECTS:
                add(OBJ, cp_id, ri, elem=name, units=8, known=False, level="run", node=child)
            else:
                return unsupported(name)

    lsa = p.find(f"{HP}linesegarray")
    if lsa is not None:
        for seg in lsa.findall(f"{HP}lineseg"):
            try:
                m.line_pos.append(int(seg.get("textpos", "0")))
                m.line_widths.append(int(seg.get("horzsize", "0")))
            except ValueError:
                return unsupported("lineseg")
    if m.geom.heading or m.geom.squeeze:
        m.modelable = False          # 머리 번호 폭·한 줄 입력은 조판 모델 범위 밖
    if m.geom.squeeze:
        return unsupported("한 줄로 입력")
    return m
