# -*- coding: utf-8 -*-
"""자간 자동조정 엔진 — 줄 끝 단어 분할을 자간 조정으로 없앤다.

방식 (폭 보존 재분할):

1. 한컴이 저장한 ``<hp:lineseg textpos>`` 에서 단어가 잘린 줄 경계를 찾는다.
2. 그 경계를 단어 경계로 옮긴다 — 잘린 단어의 앞부분이 뒷부분보다 길거나 같으면 뒷부분을
   윗줄로 당기고(자간 −), 아니면 앞부분을 아랫줄로 민다(자간 +). 금칙 문자는 함께 옮긴다.
3. 각 줄의 새 내용 폭이 **그 줄에 원래 들어 있던 내용의 폭**을 넘지 않는 가장 작은 자간을
   고른다(줄 안에서 k% 와 k±1% 를 섞어 맞춘다). 원래 내용이 그 줄에 들어갔으므로 새 내용도
   들어간다. 뒤따르는 줄도 같은 규칙으로 보정해 원래 줄 나눔을 유지한다.
4. 검증은 두 가지다.
   - **모델 검증**: 이식한 한컴 조판 모델(``wrap.simulate_wrap``)이 조정 전 문단의 줄 나눔을
     재현하고, 조정 후 문단도 계획한 줄 경계로 조판된다.
   - **기준선 검증**: 모델이 원본을 재현하지 못하거나(구판 저장본·대체 글꼴) 폭을 모르는
     항목(탭·개체·번호)이 있어도, 한컴이 저장한 줄 자체를 근거로 삼는다 — 새 줄 내용이
     원래 줄 내용보다 넓지 않고(들어간다), 다음에 올 덩어리가 원래 넘쳤던 덩어리보다 좁지
     않으면(더 들어오지 않는다) 줄 나눔이 유지된다. 폭의 상대 비교만 쓴다.
   둘 다 실패하면 "검증 불가"로 분류한다.

자간 한도(기본 15%)를 넘거나 검증에 실패하면 그 문단은 건드리지 않고 보고한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .metrics import CharStyle, glyph_width
from .para import ParaModel
from .styles import Styles
from .wrap import HANCOM_FORBID_END, HANCOM_FORBID_START, simulate_wrap, split_wrap_units

_DEFAULT_CHAR = CharStyle()
#: 마지막 줄처럼 원래 내용 폭을 한도로 쓸 수 없는 줄의 가용폭 안전계수
_LAST_LINE_SAFETY = 0.98
#: 기준선 검증 허용 오차(HWPUNIT) — 자간 1% 한 글자 몫 정도의 맞춤 오차
_ANCHOR_TOL = 16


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
    verified_by: str = ""               # model | anchor | "" (검증 불가)


class _Widths:
    """(항목, 자간 증감) → (폭, 자간 몫) 캐시. 폭을 모르는 항목은 0 으로 둔다."""

    def __init__(self, model: ParaModel, styles: Styles):
        self.model = model
        self.styles = styles
        self.condense = model.geom.condense
        self._cache: Dict[Tuple[str, str, int], Tuple[int, int]] = {}

    def of(self, i: int, delta: int = 0) -> Tuple[int, int]:
        c = self.model.chars[i]
        if c.ch == "\n" or (c.elem is not None and c.elem not in ("nbSpace", "fwSpace")):
            return 0, 0
        key = (c.ch, c.cp_id, delta)
        v = self._cache.get(key)
        if v is None:
            v = self.model.width_of(i, self.styles, delta)
            self._cache[key] = v
        return v

    def content(self, a: int, b: int, deltas: Optional[Sequence[int]] = None) -> float:
        """[a, b) 의 유효 폭 — 한컴 넘침 판정과 같은 양.

        마지막 글자의 자간 몫은 빼고, 공백 최소값(condense)이 있으면 줄 안 공백이 줄어들 수
        있는 만큼(공백 폭 합 × condense%)도 뺀다.
        """
        if b <= a:
            return 0
        total = 0
        last_sp = 0
        space_w = 0
        chars = self.model.chars
        for i in range(a, b):
            w, sp = self.of(i, deltas[i] if deltas else 0)
            total += w
            last_sp = sp
            if self.condense and chars[i].ch == " ":
                space_w += w - sp
        gain = int(space_w * self.condense / 100) if self.condense else 0
        return total - last_sp - gain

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
    """[a, te) 항목들의 자간 증감 — 유효 폭이 budget 을 넘지 않는 가장 넓은 조합.

    좁혀야 하면 가장 작은 t 로 전체 −t 를 준 뒤 뒤쪽부터 −(t−1) 로 풀고,
    widen 이면 넘지 않는 가장 큰 +t 를 준 뒤 앞쪽부터 +(t+1) 로 넓힌다.
    """
    n = te - a
    if n <= 0:
        return []
    buf = [0] * te                      # content() 가 deltas[i] 로 읽는다

    def width(d_head: int, d_tail: int, cut: int) -> float:
        for i in range(a, te):
            buf[i] = d_head if i - a < cut else d_tail
        return wd.content(a, te, buf)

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


def _slot_of(bounds: Sequence[int], i: int) -> int:
    """항목 i 가 속한 줄 번호."""
    lo, hi = 0, len(bounds)
    while lo < hi:
        mid = (lo + hi) // 2
        if bounds[mid] <= i:
            lo = mid + 1
        else:
            hi = mid
    return lo - 1


def _structure_problem(model: ParaModel, starts: Sequence[int], new: Sequence[int]) -> str:
    """폭을 모르는 항목 때문에 이 계획을 쓸 수 없는 이유. 없으면 ""."""
    chars = model.chars
    n = len(chars)
    changed = set()
    for j in range(max(len(starts), len(new))):
        old = (starts[j], starts[j + 1] if j + 1 < len(starts) else n) if j < len(starts) else None
        cur = (new[j], new[j + 1] if j + 1 < len(new) else n) if j < len(new) else None
        if old != cur:
            changed.add(j)
    for i, c in enumerate(chars):
        if c.known:
            continue
        so, sn = _slot_of(starts, i), _slot_of(new, i)
        if so != sn:
            return f"{c.elem} 항목이 줄을 옮기게 됨"
        if c.elem == "tab" and sn in changed:
            return "탭이 있는 줄"
    return ""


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
            avail = line_capacity(model, j) * _LAST_LINE_SAFETY
            budget = max(avail, wd.content(old_a, _trim(text, old_a, old_b)) if j == L - 1 else 0)
            if not model.modelable and j >= L - 1 and a < (old_a if old_a is not None else n):
                # 폭을 모르는 항목이 있는 문단의 마지막 줄이 길어지면 들어가는지 알 수 없다
                if any(not c.known for c in model.chars[a:b]) or model.geom.heading and j == 0:
                    return None
        line = _fit_line(wd, a, te, budget, widen=not is_last, max_pct=max_pct)
        if line is None:
            return None
        deltas[a:te] = line
        for i in range(te, b):                        # 줄 끝 공백은 앞 글자와 같은 자간(run 조각 줄이기)
            deltas[i] = line[-1] if line else 0
    # 글자가 아닌 항목은 자간과 무관 — 앞 글자의 값을 따라가 run 이 쪼개지지 않게 한다
    for i, c in enumerate(model.chars):
        if not c.is_text and c.elem not in ("nbSpace", "fwSpace"):
            deltas[i] = deltas[i - 1] if i > 0 else 0
    # 다시 쓸 수 없는 run 에 자간을 줘야 하면 포기
    if any(d and model.chars[i].run in model.frozen_runs for i, d in enumerate(deltas)):
        return None
    return deltas


def _simulate(model: ParaModel, styles: Styles, wd: _Widths, deltas: Optional[Sequence[int]]) -> List[int]:
    ws, sps = wd.lists(deltas)

    def line_width(i: int) -> float:
        return line_capacity(model, i)

    r = simulate_wrap(
        model.text, line_width(0), line_width(1), model.geom.mode, ws, sps,
        condense=model.geom.condense, before2024=styles.before2024,
        latin_break=model.geom.latin_break,
        line_width=line_width,
    )
    return r.starts


def line_capacity(model: ParaModel, j: int) -> float:
    """줄 j 에 글이 찰 수 있는 폭.

    저장된 줄 폭(lineseg horzsize)은 모든 줄이 같은 값이다 — 첫 줄 들여쓰기도, 둘째 줄부터의
    내어쓰기도 빠져 있지 않다. 조판할 때는 첫 줄에서 들여쓰기(intent > 0)를, 둘째 줄부터는
    내어쓰기(intent < 0)를 뺀다.
    """
    lw = model.line_widths
    w = lw[min(j, len(lw) - 1)]
    intent = model.geom.intent
    if j == 0:
        cut = 0 if intent >= w else max(0, intent)
        return max(500, w - cut)
    return max(500, w + min(0, intent))


def _overflow_group(model: ParaModel, pos: int) -> int:
    """pos 에서 시작해 윗줄로 한꺼번에 올라올 수 있는 가장 작은 덩어리의 끝 위치.

    줄 나눔 단위 하나(글자 단위면 한 글자 또는 영문 연속열, 어절 단위면 어절)에, 뒤따르는
    줄 머리 금칙 문자를 붙인 것 — 금칙 문자만 다음 줄에 남을 수는 없기 때문이다.
    """
    text = model.text
    n = len(text)
    if pos >= n:
        return n
    stop = text.find("\n", pos)
    seg = text[pos: stop if stop >= 0 else n]
    units = split_wrap_units(seg, model.geom.mode, model.geom.latin_break)
    end = pos
    for u in units:
        end += len(u)
        if u.strip(" \u2005"):
            break
    while end < n and text[end] in HANCOM_FORBID_START:
        end += 1
    return max(end, pos + 1)


def _anchor_verified(model: ParaModel, wd: _Widths, starts: Sequence[int], new: Sequence[int],
                     deltas: Sequence[int]) -> bool:
    """기준선 검증 — 한컴이 저장한 줄을 근거로 새 줄 나눔이 유지되는지 본다.

    줄 j 에 대해 (원래 내용 폭 E_old, 원래 넘쳤던 덩어리 폭 G_old) 는 한컴이 보여 준 사실이다:
    그 줄의 용량 C 는  E_old ≤ C < E_old + G_old.  새 내용이 E_new ≤ E_old 이면 들어가고,
    E_new + G_new ≥ E_old + G_old 이면 다음 덩어리는 들어오지 못한다.
    """
    text = model.text
    chars = model.chars
    n = len(text)
    L = len(starts)
    for j, a in enumerate(new):
        b = new[j + 1] if j + 1 < len(new) else n
        is_last = j + 1 >= len(new)
        if j < L and (a, b) == (starts[j], starts[j + 1] if j + 1 < L else n):
            continue
        if is_last:
            if j >= L:
                return False                      # 줄이 늘었다 — 근거가 없다
            if j == L - 1 and a >= starts[j]:
                continue                          # 마지막 줄이 짧아지기만 함
            if j < L - 1:                         # 줄이 줄어 원래 꽉 찼던 자리가 마지막 줄이 됨
                old_a, old_b = starts[j], starts[j + 1]
                if wd.content(a, _trim(text, a, b), deltas) <= wd.content(old_a, _trim(text, old_a, old_b)):
                    continue
            return False                          # 마지막 줄이 길어짐 — 남은 폭을 모른다
        if j >= L - 1:
            return False                          # 원래 마지막 줄이던 자리 — 꽉 찬 줄이 아니었다
        old_a, old_b = starts[j], starts[j + 1]
        if text[old_b - 1] == "\n" or text[b - 1] == "\n":
            return False                          # 강제 줄바꿈으로 끝난 줄은 용량의 근거가 못 된다
        e_old = wd.content(old_a, _trim(text, old_a, old_b))
        e_new = wd.content(a, _trim(text, a, b), deltas)
        if e_new > e_old:
            return False
        g_old_end = _overflow_group(model, old_b)
        g_new_end = _overflow_group(model, b)
        if any(not c.known for c in chars[old_b:g_old_end]) or any(not c.known for c in chars[b:g_new_end]):
            return False
        g_old = sum(wd.of(i)[0] for i in range(old_b, g_old_end))
        g_new = sum(wd.of(i, deltas[i])[0] for i in range(b, g_new_end))
        if e_new + g_new + _ANCHOR_TOL < e_old + g_old:
            return False
    return True


def plan_paragraph(model: ParaModel, styles: Styles, max_percent: int = 15) -> Optional[ParaPlan]:
    """문단 하나의 조정 계획. 단어 분할이 없으면 None."""
    if len(model.line_pos) < 2 or not model.chars:
        return None
    text = model.text
    starts = model.line_starts() if model.supported else None
    if starts is not None and len(starts) < 2:
        return None
    if starts is None:
        if not model.supported:
            return ParaPlan("unsupported", model.reason)
        return ParaPlan("unsupported", "lineseg 위치가 문단 내용과 맞지 않음")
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
    wd = _Widths(model, styles)
    consistent = model.modelable and _simulate(model, styles, wd, None) == list(starts)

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

    rank = {"model": 0, "anchor": 1, "": 2}
    best: Optional[ParaPlan] = None
    reason = "자간 한도 초과"
    seen = set()
    for choice in candidates:
        key = tuple(sorted(choice.items()))
        if key in seen:
            continue
        seen.add(key)
        new = _plan_boundaries(text, starts, choice)
        if new is None or find_splits(text, new):
            continue
        problem = _structure_problem(model, starts, new)
        if problem:
            reason = problem
            continue
        deltas = _assign_deltas(model, wd, starts, new, max_percent)
        if deltas is None:
            continue
        peak = max((abs(d) for d in deltas), default=0)
        by = ""
        if consistent and _simulate(model, styles, wd, deltas) == new:
            by = "model"
        elif _anchor_verified(model, wd, starts, new, deltas):
            by = "anchor"
        why = ""
        if not by:
            why = ("조정 후 조판 검증 불일치" if consistent
                   else "조판 모델이 원본을 재현하지 못하고 기준선 검증도 실패")
        plan = ParaPlan("fixed" if by else "unverified", why, labels, new, deltas, peak, by)
        if best is None or (rank[by], peak) < (rank[best.verified_by], best.max_delta):
            best = plan
    if best is None:
        status = "manual" if reason == "자간 한도 초과" else "unsupported"
        return ParaPlan(status, reason, labels)
    return best


def predict_lines(model: ParaModel, styles: Styles, avail: int) -> bool:
    """줄 정보가 없는 문단의 줄 나눔을 조판 모델로 예측해 model.line_pos / line_widths 를 채운다.

    모든 폭을 아는 문단만(탭·개체·번호 없음) 예측한다. 예측했으면 True.
    """
    if not model.supported or not model.modelable or not model.chars:
        return False
    model.line_widths = [avail]
    n = len(model.chars)
    starts = [i for i in _simulate(model, styles, _Widths(model, styles), None) if i < n]
    model.line_pos = [model.chars[i].u16 for i in starts]
    model.line_widths = [avail] * len(starts)
    return True

