# -*- coding: utf-8 -*-
"""조정 계획을 HWPX XML에 적용 — run 재구성, charPr 복제, lineseg 갱신."""
from __future__ import annotations

import copy
from typing import Dict, List, Sequence, Tuple

from lxml import etree

from .para import HP, ParaModel

HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
_LANGS = ("hangul", "latin", "hanja", "japanese", "other", "symbol", "user")
_SPACING_MIN, _SPACING_MAX = -50, 50


class CharPrPool:
    """header.xml 의 charPr 를 자간만 바꿔 복제해 준다."""

    def __init__(self, header_root):
        self.root = header_root
        self.by_id = {cp.get("id"): cp for cp in header_root.iter(f"{HH}charPr")}
        self.next_id = max((int(i) for i in self.by_id if i and i.isdigit()), default=-1) + 1
        self.made: Dict[Tuple[str, int], str] = {}

    def with_delta(self, cp_id: str, delta: int) -> str:
        if delta == 0 or cp_id not in self.by_id:
            return cp_id
        key = (cp_id, delta)
        if key in self.made:
            return self.made[key]
        src = self.by_id[cp_id]
        new = copy.deepcopy(src)
        new.tail = src.tail
        new_id = str(self.next_id)
        self.next_id += 1
        new.set("id", new_id)
        sp = new.find(f"{HH}spacing")
        if sp is None:
            sp = etree.SubElement(new, f"{HH}spacing")
        for lang in _LANGS:
            v = int(sp.get(lang, "0")) + delta
            sp.set(lang, str(max(_SPACING_MIN, min(_SPACING_MAX, v))))
        parent = src.getparent()
        parent.append(new)
        if parent.get("itemCnt") is not None:
            parent.set("itemCnt", str(int(parent.get("itemCnt")) + 1))
        self.by_id[new_id] = new
        self.made[key] = new_id
        return new_id

    @property
    def changed(self) -> bool:
        return bool(self.made)


def rewrite_paragraph(p, model: ParaModel, new_starts: Sequence[int], deltas: Sequence[int],
                      pool: CharPrPool) -> None:
    """자간이 바뀌는 run 만 (자간 증감) 단위로 다시 만들고 lineseg textpos 를 갱신한다.

    자간이 그대로인 run 은 요소를 건드리지 않는다. 다시 만드는 run 안의 글자 아닌 요소
    (컨트롤·개체·탭·줄바꿈 등)는 원래 요소를 그대로 옮긴다.
    """
    runs = p.findall(f"{HP}run")
    by_run: Dict[int, List[int]] = {}
    for i, c in enumerate(model.chars):
        by_run.setdefault(c.run, []).append(i)

    for ri, run in enumerate(runs):
        idxs = by_run.get(ri, [])
        if not any(deltas[i] for i in idxs):
            continue
        groups: List[Tuple[int, List[int]]] = []
        for i in idxs:
            if groups and groups[-1][0] == deltas[i]:
                groups[-1][1].append(i)
            else:
                groups.append((deltas[i], [i]))
        cp_id = run.get("charPrIDRef", "0")
        parent = run.getparent()
        at = list(parent).index(run)
        tail = run.tail
        new_runs = []
        for delta, items in groups:
            nr = etree.Element(f"{HP}run")
            nr.set("charPrIDRef", pool.with_delta(cp_id, delta))
            t = None            # 열려 있는 <hp:t>
            last = None         # t 안의 마지막 자식 요소
            for i in items:
                c = model.chars[i]
                if c.level == "run":
                    t = last = None
                    if c.node is not None:
                        c.node.tail = None
                        nr.append(c.node)       # 원래 요소를 옮긴다
                    continue
                if t is None:
                    t = etree.SubElement(nr, f"{HP}t")
                    last = None
                if c.elem is None:
                    if last is None:
                        t.text = (t.text or "") + c.ch
                    else:
                        last.tail = (last.tail or "") + c.ch
                else:
                    c.node.tail = None
                    t.append(c.node)
                    last = c.node
            new_runs.append(nr)
        parent.remove(run)
        for off, nr in enumerate(new_runs):
            parent.insert(at + off, nr)
        new_runs[-1].tail = tail

    lsa = p.find(f"{HP}linesegarray")
    if lsa is None:
        return                                  # 줄 정보가 없던 문단(예측 경로) — 만들지 않는다
    segs = lsa.findall(f"{HP}lineseg")
    u16 = [model.chars[i].u16 for i in new_starts]
    mapped = len(model.line_starts() or [])     # 내용이 있는 줄 수 (빈 꼬리 줄 제외)
    for seg, pos in zip(segs, u16):
        seg.set("textpos", str(pos))
    for seg in segs[len(u16):mapped]:           # 줄 수가 줄었으면 남는 줄만 지운다
        lsa.remove(seg)
