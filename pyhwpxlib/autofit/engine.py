# -*- coding: utf-8 -*-
"""자간 자동조정 엔진 — 줄 끝 단어 분할을 자간 조정으로 없앤다.

방식 (폭 보존 재분할):

1. 한컴이 저장한 ``<hp:lineseg textpos>`` 에서 단어가 잘린 줄 경계를 찾는다.
2. 그 경계를 단어 경계로 옮긴다 — 잘린 단어의 앞부분이 뒷부분보다 길거나 같으면 뒷부분을
   윗줄로 당기고(자간 −), 아니면 앞부분을 아랫줄로 민다(자간 +). 금칙 문자는 함께 옮긴다.
3. 각 줄의 새 내용 폭이 **그 줄에 원래 들어 있던 내용의 폭**을 넘지 않는 가장 작은 자간을
   고른다(줄 안에서 k% 와 k±1% 를 섞어 맞춘다). 원래 내용이 그 줄에 들어갔으므로 새 내용도
   들어간다. 뒤따르는 줄도 같은 규칙으로 보정해 원래 줄 나눔을 유지한다.
4. 이식한 한컴 조판 모델(``wrap.simulate_wrap``)로 문단을 다시 조판해 계획한 줄 경계와
   일치하는지 검증한다. 조정 전 문단을 모델이 재현하지 못하면 "검증 불가"로 분류한다.

자간 한도(기본 15%)를 넘거나 검증에 실패하면 그 문단은 건드리지 않고 보고한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .metrics import CharStyle, glyph_width
from .para import ParaModel
from .styles import Styles
from .wrap import HANCOM_FORBID_END, HANCOM_FORBID_START, simulate_wrap

_DEFAULT_CHAR = CharStyle()
#: 마지막 줄처럼 원래 내용 폭을 한도로 쓸 수 없는 줄의 가용폭 안전계수
_LAST_LINE_SAFETY = 0.98


def _is_word(ch: str) -> bool:
    return ch.isalnum()


def find_splits(text: str, starts: Sequence[int]) -> List[int]:
    """단어가 잘린 줄 경계의 줄 번호 k (starts[k] 가 단어 중간)."""
    out = []
    for k in range(1, len(starts)):
        e = starts[k]
        if 0 < e < len(text) and _is_word(text[e - 1]) and _is_word(text[e]):
            out.append(k)
    return out


@dataclass
class ParaPlan:
    status: str                         # fixed | unverified | manual | unsupported
    reason: str = ""
    splits: List[str] = field(default_factory=list)       # "정산|기"
    new_starts: List[int] = field(default_factory=list)   # chars 인덱스
    deltas: List[int] = field(default_factory=list)       # 글자별 자간 증감(%)
    max_delta: int = 0


class _Widths:
    """(글자, charPr, 자간 증감) → (폭, 자간 몫) 캐시."""

    def __init__(self, model: ParaModel, styles: Styles):
        self.model = model
        self.styles = styles
        self._cache: Dict[Tuple[str, str, int], Tuple[int, int]] = {}

    def of(self, i: int, delta: int = 0) -> Tuple[int, int]:
        c = self.model.chars[i]
        if c.ch == "\n":
            return 0, 0
        key = (c.ch, c.cp_id, delta)
        v = self._cache.get(key)
        if v is None:
            st = self.styles.char.get(c.cp_id, _DEFAULT_CHAR)
            v = glyph_width(" " if c.ch == "\u00a0" else c.ch, st, spacing_delta=delta)
            self._cache[key] = v
        return v

    def content(self, a: int, b: int, deltas: Optional[Sequence[int]] = None) -> float:
        """[a, b) 내용 폭 — 한컴 넘침 판정처럼 마지막 글자의 자간 몫은 뺀다."""
        if b <= a:
            return 0
        total = 0
        last_sp = 0
        for i in range(a, b):
            w, sp = self.of(i, deltas[i] if deltas else 0)
            total += w
            last_sp = sp
        return total - last_sp

    def lists(self, deltas: Optional[Sequence[int]] = None):
        ws, sps = [], []
        for i in range(len(self.model.chars)):
            w, sp = self.of(i, deltas[i] if deltas else 0)
            ws.append(w)
            sps.append(sp)
        return ws, sps


def _trim(text: str, a: int, b: int) -> int:
    """줄 끝 공백·강제 줄바꿈 제외한 끝 위치."""
    while b > a and text[b - 1] in " \u2005\n":
        b -= 1
    return b


def _plan_boundaries(text: str, starts: Sequence[int], choice: Dict[int, str]) -> Optional[List[int]]:
    """새 줄 시작 위치. choice[k] = 'pull' | 'push' (줄 경계 k 의 처리)."""
    n = len(text)
    new = [0]
    for k in range(1, len(starts)):
        e = starts[k]
        prev = new[-1]
        if e <= prev:                 # 앞 줄이 이 경계를 넘어 당겨 갔다 — 이 줄은 사라짐
            continue
        target = e
        if _is_word(text[e - 1]) and _is_word(text[e]):
            i = e
            while i > prev and _is_word(text[i - 1]):
                i -= 1
            j = e
            while j < n and _is_word(text[j]):
                j += 1
            how = choice.get(k, "pull")
            if how == "push":
                while i - 1 > prev and text[i - 1] in HANCOM_FORBID_END:   # 줄 끝 금칙 문자도 함께 내림
                    i -= 1
                if i <= prev:
                    return None       # 단어가 줄 전체 — 밀 수 없다
                target = i
            else:
                while j < n and text[j] in HANCOM_FORBID_START:            # 줄 머리 금칙 문자도 함께 당김
                    j += 1
                while j < n and text[j] in " \u2005":
                    j += 1
                target = j
        if target >= n:
            break
        if target <= prev:
            return None
        new.append(target)
    return new


def _fit_line(wd: _Widths, a: int, te: int, budget: float, widen: bool, max_pct: int) -> Optional[List[int]]:
    """[a, te) 글자들의 자간 증감 — 내용 폭이 budget 을 넘지 않는 가장 넓은 조합.

    좁혀야 하면 가장 작은 t 로 전체 −t 를 준 뒤 뒤쪽부터 −(t−1) 로 풀고,
    widen 이면 넘지 않는 가장 큰 +t 를 준 뒤 앞쪽부터 +(t+1) 로 넓힌다.
    """
    n = te - a
    if n <= 0:
        return []

    def width(d_head: int, d_tail: int, cut: int) -> float:
        total = 0
        last_sp = 0
        for i in range(a, te):
            w, sp = wd.of(i, d_head if i - a < cut else d_tail)
            total += w
            last_sp = sp
        return total - last_sp

    base = width(0, 0, 0)
    if base > budget:
        t = 1
        while t <= max_pct and width(-t, -t, n) > budget:
            t += 1
        if t > max_pct:
            return None
        # 앞 cut 글자는 −t, 나머지는 −(t−1): budget 을 넘지 않는 가장 작은 cut
        lo, hi = 0, n
        while lo < hi:
            mid = (lo + hi) // 2
            if width(-t, -(t - 1), mid) <= budget:
                hi = mid
            else:
                lo = mid + 1
        return [-t] * lo + [-(t - 1)] * (n - lo)
    if not widen:
        return [0] * n
    t = 0
    while t < max_pct and width(t + 1, t + 1, n) <= budget:
        t += 1
    if t >= max_pct:
        return [t] * n
    # 앞 cut 글자는 +(t+1), 나머지는 +t: budget 을 넘지 않는 가장 큰 cut
    lo, hi = 0, n
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if width(t + 1, t, mid) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return [t + 1] * lo + [t] * (n - lo)


def _assign_deltas(model: ParaModel, wd: _Widths, starts: Sequence[int], new: Sequence[int],
                   max_pct: int) -> Optional[List[int]]:
    text = model.text
    n = len(text)
    L = len(starts)
    lw = model.line_widths
    deltas = [0] * n
    for j, a in enumerate(new):
        b = new[j + 1] if j + 1 < len(new) else n
        is_last = j + 1 >= len(new)
        old_a = starts[j] if j < L else None
        old_b = (starts[j + 1] if j + 1 < L else n) if j < L else None
        if (a, b) == (old_a, old_b):
            continue                                  # 이 줄은 내용이 그대로
        te = _trim(text, a, b)
        if j < L - 1:
            budget = wd.content(old_a, _trim(text, old_a, old_b))     # 원래 그 줄에 들어갔던 폭
        else:
            avail = lw[min(j, len(lw) - 1)] * _LAST_LINE_SAFETY
            budget = max(avail, wd.content(old_a, _trim(text, old_a, old_b)) if j == L - 1 else 0)
        line = _fit_line(wd, a, te, budget, widen=not is_last, max_pct=max_pct)
        if line is None:
            return None
        deltas[a:te] = line
        for i in range(te, b):                        # 줄 끝 공백은 앞 글자와 같은 자간(run 조각 줄이기)
            deltas[i] = line[-1] if line else 0
    return deltas


def _simulate(model: ParaModel, styles: Styles, wd: _Widths, deltas: Optional[Sequence[int]]) -> List[int]:
    ws, sps = wd.lists(deltas)
    lw = model.line_widths
    r = simulate_wrap(
        model.text, lw[0], lw[-1], model.geom.mode, ws, sps,
        condense=model.geom.condense, before2024=styles.before2024,
        latin_break=model.geom.latin_break,
        line_width=lambda i: lw[min(i, len(lw) - 1)],
    )
    return r.starts


def plan_paragraph(model: ParaModel, styles: Styles, max_percent: int = 15) -> Optional[ParaPlan]:
    """문단 하나의 조정 계획. 단어 분할이 없으면 None."""
    if len(model.line_pos) < 2 or not model.chars:
        return None
    starts = model.line_starts()
    text = model.text
    if starts is None:
        return None if model.supported else ParaPlan("unsupported", model.reason)
    splits = find_splits(text, starts)
    if not splits:
        return None

    def label(k: int) -> str:
        e = starts[k]
        i, j = e, e
        while i > 0 and _is_word(text[i - 1]):
            i -= 1
        while j < len(text) and _is_word(text[j]):
            j += 1
        return f"{text[i:e]}|{text[e:j]}"

    labels = [label(k) for k in splits]
    if not model.supported:
        return ParaPlan("unsupported", model.reason, labels)

    wd = _Widths(model, styles)
    consistent = _simulate(model, styles, wd, None) == list(starts)

    def heuristic(k: int) -> str:
        e = starts[k]
        i, j = e, e
        while i > starts[k - 1] and _is_word(text[i - 1]):
            i -= 1
        while j < len(text) and _is_word(text[j]):
            j += 1
        return "pull" if e - i >= j - e else "push"

    base = {k: heuristic(k) for k in splits}
    candidates = [base]
    for k in splits:                                   # 한 경계씩 반대로
        alt = dict(base)
        alt[k] = "push" if base[k] == "pull" else "pull"
        candidates.append(alt)
    candidates.append({k: "pull" for k in splits})
    candidates.append({k: "push" for k in splits})

    best: Optional[ParaPlan] = None
    reason = "자간 한도 초과"
    seen = set()
    for choice in candidates:
        key = tuple(sorted(choice.items()))
        if key in seen:
            continue
        seen.add(key)
        new = _plan_boundaries(text, starts, choice)
        if new is None:
            continue
        if find_splits(text, new):
            continue
        deltas = _assign_deltas(model, wd, starts, new, max_percent)
        if deltas is None:
            continue
        peak = max((abs(d) for d in deltas), default=0)
        verified = _simulate(model, styles, wd, deltas) == new
        if verified and consistent:
            plan = ParaPlan("fixed", "", labels, new, deltas, peak)
            if best is None or best.status != "fixed" or peak < best.max_delta:
                best = plan
        elif best is None:
            why = "조정 전 문단을 조판 모델이 재현하지 못함" if not consistent else "조정 후 조판 검증 불일치"
            best = ParaPlan("unverified", why, labels, new, deltas, peak)
    if best is None:
        return ParaPlan("manual", reason, labels)
    return best
