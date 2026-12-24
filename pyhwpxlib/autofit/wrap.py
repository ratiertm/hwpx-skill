# -*- coding: utf-8 -*-
"""한컴 조판 줄 나눔 시뮬레이션.

Ported from kordoc (https://github.com/chrisryugj/kordoc) 4.25.41,
``simulateWrap`` / ``splitWrapUnits`` in ``src/hwpx/text-metrics.ts``.

    Copyright 2026 chrisryugj — MIT License (see LICENSE.kordoc in this folder)

kordoc와 다른 점: 위치는 UTF-16 단위가 아니라 **코드 포인트 인덱스**이고, 글자별
실폭(``widths``)을 항상 받는다 (kordoc의 height·장평 단일 글꼴 경로는 옮기지 않았다).
오른쪽 탭·어울림 영역(lineWidth 함수)은 ``line_width`` 로만 지원한다.

문단 속성 이름 주의: 저장 속성 ``breakNonLatinWord="KEEP_WORD"`` 가 글자 단위
(mode ``"charAll"``), ``"BREAK_WORD"`` 가 어절 단위(mode ``"keep"``)다 — 이름과 반대.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence

# 한컴 기본 금칙 집합
HANCOM_FORBID_START = frozenset(
    "!%),.:;>?]^`}~°·〉》」』】〕〗〙〛・！％），．：；＞？］＾｀｝～･ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ"
    "、。〃々ー゛゜ゝゞヽヾ’”․‥…‰‱′″‴‵‶‷℃℉"
)
HANCOM_FORBID_END = frozenset(
    "(<[\\{§‘“〈《「『【〔〖〘〚＄（＜［＼｛￠￡￥￦$¢£¤¥৲৳฿" + "".join(chr(0x20a0 + i) for i in range(13))
)

_LATIN = r"\x21-\x7e\u00a1-\u024f\u2018-\u201f"
_RE_KEEP = re.compile(r"[ \u2005]+|\ufdd0+(?=[^ \u2005\ufdd0])|[^ \u2005]+")
_RE_CHAR = re.compile(
    rf"[ \u2005]+|\u2060*(?:[{_LATIN}]+|[^ \u2005])(?:\u00a0(?:[{_LATIN}]+|[^ \u2005\u00a0])?)*"
)
_RE_KEEP_LB = re.compile(r"[ \u2005]+|[\x21-\x7e]|[^ \u2005\x21-\x7e]+")
_RE_CHAR_LB = re.compile(r"[ \u2005]+|[^ \u2005](?:\u00a0[^ \u2005\u00a0]?)*")
_RE_LATIN_WORD = re.compile(rf"^\u2060*[{_LATIN}]{{2,}}")


def split_wrap_units(text: str, mode: str, latin_break: bool = False) -> List[str]:
    """줄 나눔 단위로 자른다. mode 'keep' = 어절, 'charAll' = 글자(영문 연속열은 한 단어)."""
    if latin_break:
        rx = _RE_KEEP_LB if mode == "keep" else _RE_CHAR_LB
    else:
        rx = _RE_KEEP if mode == "keep" else _RE_CHAR
    return rx.findall(text)


def _is_wrap_space(ch: Optional[str]) -> bool:
    return ch == " " or ch == "\u2005"


@dataclass
class WrapResult:
    starts: List[int]          # 각 줄의 시작 위치(코드 포인트 인덱스)
    last_line_width: float

    @property
    def lines(self) -> int:
        return len(self.starts)


def simulate_wrap(
    text: str,
    first_width: float,
    cont_width: float,
    mode: str,
    widths: Sequence[float],
    spacings: Optional[Sequence[float]] = None,
    *,
    condense: int = 0,
    before2024: bool = False,
    latin_break: bool = False,
    line_width: Optional[Callable[[int], float]] = None,
) -> WrapResult:
    """문단 줄 나눔 시뮬레이션 (한컴 조판 모드).

    widths[i]: text[i] 의 실폭(HWPUNIT, 자간 포함). spacings[i]: 그 중 자간 몫 —
    한컴은 넘침 판정에 줄 마지막 글자의 자간을 넣지 않는다.
    """
    if "\n" in text:
        starts: List[int] = []
        off = 0
        last = 0.0
        while True:
            end = text.find("\n", off)
            stop = len(text) if end < 0 else end
            li = len(starts)
            lw = line_width
            sub = simulate_wrap(
                text[off:stop], first_width if li == 0 else cont_width, cont_width, mode,
                widths[off:stop], spacings[off:stop] if spacings is not None else None,
                condense=condense, before2024=before2024, latin_break=latin_break,
                line_width=(lambda i, _li=li, _lw=lw: _lw(_li + i)) if lw else None,
            )
            starts.extend(off + s for s in sub.starts)
            last = sub.last_line_width
            if end < 0:
                break
            off = end + 1
        return WrapResult(starts, last)

    EPS = 0.5
    n = len(text)
    sp_at = spacings

    def range_w(a: int, b: int) -> float:
        return sum(widths[a:b])

    units = split_wrap_units(text, mode, latin_break)
    starts = [0]
    line_w = 0.0
    avail = line_width(0) if line_width else first_width
    pos = 0
    space_w = 0.0
    real_seen = False
    line_ended = False
    placed = 0

    def line_start() -> int:
        return starts[-1]

    def empty() -> bool:
        return line_w == 0 and placed == 0

    def cap() -> float:
        return avail + (math.trunc(space_w * condense / 100) if condense > 0 else 0) + EPS

    def last_sp(a: int, b: int) -> float:
        if sp_at is None or b <= a:
            return 0
        return sp_at[b - 1] or 0

    def next_avail() -> float:
        return line_width(len(starts)) if line_width else cont_width

    def break_before(unit_pos: int, w: float, split: bool = False) -> None:
        nonlocal avail, space_w, real_seen, line_ended, placed, line_w
        bp = unit_pos
        u = text[unit_pos] if unit_pos < n else None
        split_in = split and u is not None and not _is_wrap_space(u) and not _is_wrap_space(text[bp - 1] if bp > 0 else None)
        in_word = before2024 and split_in
        # 시작금칙: 줄머리 금지 문자면 직전 글자 1개를 함께 내린다
        if (not split_in and u is not None and u in HANCOM_FORBID_START
                and bp - 1 > line_start() and not _is_wrap_space(text[bp - 1])):
            bp -= 1
            if (before2024 and text[bp] in HANCOM_FORBID_START
                    and bp - 1 > line_start() and not _is_wrap_space(text[bp - 1])):
                bp -= 1
        # 끝금칙: 남는 줄 끝이 여는 괄호류면 그 글자(들)도 함께 내린다
        while not in_word and bp - 1 >= line_start() and text[bp - 1] in HANCOM_FORBID_END:
            bp -= 1
        if bp <= line_start():
            bp = unit_pos
        starts.append(bp)
        avail = line_width(len(starts) - 1) if line_width else cont_width
        space_w = 0.0
        real_seen = w > 0
        line_ended = False
        placed = 1 if unit_pos > bp else 0
        for i in range(bp, unit_pos):
            if not _is_wrap_space(text[i]):
                real_seen = True
            elif text[i] == " " and condense > 0 and real_seen:
                space_w += widths[i] - (sp_at[i] if sp_at is not None else 0)
        line_w = range_w(bp, unit_pos) + w

    def break_at(at: int, lead_w: float) -> None:
        nonlocal avail, space_w, real_seen, line_ended, placed, line_w
        starts.append(at)
        avail = line_width(len(starts) - 1) if line_width else cont_width
        space_w = 0.0
        real_seen = False
        line_ended = False
        placed = 0
        line_w = lead_w

    for u in units:
        ul = len(u)
        if _is_wrap_space(u[0]):
            # 공백마다 x 가 이미 줄 폭에 닿았으면 이 줄은 끝난다. 그 공백 덩어리는 앞 두 칸까지만
            # 이 줄에 남고 셋째 칸부터 다음 줄로 간다. 닿지 않은 공백은 줄 끝에 걸린다(hang)
            k = 0
            while k < ul:
                if not line_ended and line_w >= avail:
                    line_ended = True
                if line_ended and (k >= 2 or u[k] == "\u2005") and pos + k > line_start():
                    break
                if not line_ended:
                    sw = widths[pos + k]
                    line_w += sw
                    if real_seen and u[k] == " ":
                        space_w += sw - (sp_at[pos + k] if sp_at is not None else 0)
                k += 1
            if k < ul:
                break_at(pos + k, range_w(pos + k, pos + ul))
            pos += ul
            continue
        if u == "\ufdd0":
            placed += 1
            pos += ul
            continue
        if u == "\u3000" and not empty() and line_w + widths[pos] - last_sp(pos, pos + 1) > cap():
            line_w += widths[pos]
            placed += 1
            pos += ul
            continue
        if line_ended:
            break_at(pos, 0)
        w = range_w(pos, pos + ul)
        if line_w + w - last_sp(pos, pos + ul) <= cap():
            line_w += w
            real_seen = True
            placed += 1
            pos += ul
            continue
        if empty() or w > next_avail() + EPS:
            # 빈 줄이거나 다음 줄에도 안 들어가는 초장 단위 — 글자 단위 강제 분해.
            # 어절 단위·영문 단어는 먼저 다음 줄로 넘긴 뒤 쪼갠다
            if (mode == "keep" or _RE_LATIN_WORD.match(u)) and not empty():
                break_before(pos, 0)
            for sub, ch in enumerate(u):
                c = widths[pos + sub]
                if (line_w + c - last_sp(pos + sub, pos + sub + 1) > cap() and not empty()
                        and ch != "\u3000" and ch != "\ufdd0"):
                    break_before(pos + sub, 0, True)
                line_w += c
                real_seen = True
                placed += 1
            pos += ul
            continue
        break_before(pos, w)
        placed += 1
        pos += ul
    return WrapResult(starts, line_w)
