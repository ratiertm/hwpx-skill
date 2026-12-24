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
    """<hp:p> 의 run 들을 (원래 run, 자간 증감) 단위로 다시 만들고 lineseg textpos 를 갱신."""
    runs = p.findall(f"{HP}run")
    if not runs:
        return
    insert_at = list(p).index(runs[0])
    tail = runs[-1].tail
    for r in runs:
        p.remove(r)

    groups: List[Tuple[str, List[int]]] = []       # (charPr id, chars 인덱스들)
    prev_key = None
    for i, c in enumerate(model.chars):
        key = (c.run, deltas[i])
        if key != prev_key:
            groups.append((pool.with_delta(c.cp_id, deltas[i]), []))
            prev_key = key
        groups[-1][1].append(i)

    for off, (cp_id, idxs) in enumerate(groups):
        run = etree.Element(f"{HP}run")
        run.set("charPrIDRef", cp_id)
        t = etree.SubElement(run, f"{HP}t")
        last = None
        buf: List[str] = []

        def flush() -> None:
            nonlocal buf
            if not buf:
                return
            s = "".join(buf)
            if last is None:
                t.text = (t.text or "") + s
            else:
                last.tail = (last.tail or "") + s
            buf = []

        for i in idxs:
            c = model.chars[i]
            if c.elem is None:
                buf.append(c.ch)
            else:
                flush()
                last = etree.SubElement(t, f"{HP}{c.elem}")
        flush()
        p.insert(insert_at + off, run)
    list(p)[insert_at + len(groups) - 1].tail = tail

    lsa = p.find(f"{HP}linesegarray")
    segs = lsa.findall(f"{HP}lineseg")
    u16 = [model.chars[i].u16 for i in new_starts]
    for seg, pos in zip(segs, u16):
        seg.set("textpos", str(pos))
    for seg in segs[len(u16):]:
        lsa.remove(seg)
