# -*- coding: utf-8 -*-
"""한컴 조판 글자 폭 계산.

Ported from kordoc (https://github.com/chrisryugj/kordoc), version 4.25.41:
``src/hwpx/text-metrics.ts``, ``src/hwpx/font-metrics.ts`` and
``glyphWidth``/``hancomLangOf`` in ``src/render/reflow.ts``.

    Copyright 2026 chrisryugj — MIT License (see LICENSE.kordoc in this folder)

폭 표(``kordoc_width_tables.json.gz``)는 kordoc의 font-metrics / face-width-fix /
hft-latin-widths / seoul-font-widths 를 평가해 얻은 최종 표다.

단위: 폭 표는 em×1000, 결과는 HWPUNIT (1pt = 100).
"""
from __future__ import annotations

import gzip
import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, Optional

# ── 함초롬바탕(HCR Batang) 실측 advance (em×1000) ─────────────────────
_ASCII_W = [
    300, 320, 320, 610, 610, 830, 724, 320, 320, 320, 550, 550, 320, 550, 320, 550,
    550, 550, 550, 550, 550, 550, 550, 550, 550, 550, 320, 320, 550, 550, 550, 550,
    830, 706, 605, 685, 719, 627, 617, 683, 734, 305, 315, 660, 605, 839, 734, 732,
    603, 705, 660, 627, 664, 731, 706, 910, 705, 705, 626, 320, 550, 320, 550, 550,
    320, 569, 597, 552, 597, 536, 356, 562, 635, 287, 288, 582, 287, 907, 635, 588,
    597, 579, 478, 496, 356, 635, 563, 720, 542, 543, 486, 320, 320, 320, 550, 0,
]
_SYM_W = {
    0xa0: 300, 0xa3: 568, 0xa5: 707, 0xa7: 498, 0xab: 440, 0xac: 564, 0xb0: 291,
    0xb1: 798, 0xb6: 606, 0xb7: 320, 0xbb: 440, 0xd7: 617, 0xf7: 678,
    0x2013: 625, 0x2014: 875, 0x2015: 875, 0x2018: 320, 0x2019: 320, 0x201c: 480, 0x201d: 480,
    0x2020: 558, 0x2021: 438, 0x2025: 640, 0x2026: 960, 0x2030: 988, 0x2032: 335, 0x2033: 474,
    0x203b: 770, 0x20ac: 656, 0x261c: 1012, 0x261e: 1012,
    0x274d: 970,
    0x2bc: 164, 0x2022: 399, 0x2023: 369, 0x2024: 289, 0x2027: 289,
}


def is_halfwidth_form(cp: int) -> bool:
    return 0xff61 <= cp <= 0xffdc or 0xffe8 <= cp <= 0xffee


def _is_hanja(cp: int) -> bool:
    return 0x4e00 <= cp <= 0x9fff or 0x3400 <= cp <= 0x4dbf or 0xf900 <= cp <= 0xfaff


def char_width_em1000(cp: int) -> float:
    """함초롬 계열 advance(em×1000). 미상 문자는 CJK권 970 / 라틴권 550."""
    if 0x20 <= cp <= 0x7e:
        return _ASCII_W[cp - 0x20]
    sym = _SYM_W.get(cp)
    if sym is not None:
        return sym
    if is_halfwidth_form(cp):
        return 500
    if 0xac00 <= cp <= 0xd7a3 or 0x1100 <= cp <= 0x11ff or 0x3131 <= cp <= 0x318e:
        return 970
    if 0x4e00 <= cp <= 0x9fff or 0xf900 <= cp <= 0xfaff:
        return 1000
    if 0x3008 <= cp <= 0x3011 or 0x3014 <= cp <= 0x301b:
        return 500
    if cp == 0x3000:
        return 970
    if (0x2160 <= cp <= 0x2183 or 0x2190 <= cp <= 0x22ff or 0x2460 <= cp <= 0x24ff
            or 0x25a0 <= cp <= 0x26ff or 0x3200 <= cp <= 0x33ff or 0xff01 <= cp <= 0xff60):
        return 970
    if 0x2300 <= cp <= 0x23ff or 0x2500 <= cp <= 0x259f or 0x2700 <= cp <= 0x27bf:
        return 970
    if cp >= 0xf0000:
        return 485
    return 970 if cp >= 0x2e80 else 550


def _is_zero_width(cp: int) -> bool:
    return 0x200b <= cp <= 0x200d or cp == 0x2060 or cp == 0xfeff or 0x300 <= cp <= 0x36f


# ── 글꼴별 실측 폭 표 ──────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _tables() -> dict:
    path = Path(__file__).with_name("kordoc_width_tables.json.gz")
    with gzip.open(path, "rt", encoding="utf-8") as f:
        raw = json.load(f)
    fonts = {}
    for face, m in raw["fonts"].items():
        fonts[face] = {
            "cjk": m["cjk"], "han": m.get("han"), "ascii": m["ascii"],
            "ex": {int(k): v for k, v in m["ex"].items()},
        }
    return {
        "fonts": fonts,
        "fallback": {int(k): v for k, v in raw["fallback"].items()},
        "space": raw["space"],
        "before2024": {f: {int(k): v for k, v in t.items()} for f, t in raw["before2024"].items()},
    }


def has_font_metrics(face: Optional[str]) -> bool:
    return bool(face) and face.strip() in _tables()["fonts"]


def font_has_glyph(face: str, cp: int) -> bool:
    if not has_font_metrics(face):
        return False
    return 0x20 <= cp <= 0x7e or cp in _tables()["fonts"][face.strip()]["ex"]


def font_space_em(face: Optional[str]) -> Optional[float]:
    return _tables()["space"].get(face.strip()) if face else None


def _font_width_fn(face: str, fallback: bool = True) -> Optional[Callable[[int], float]]:
    if not has_font_metrics(face):
        return None
    m = _tables()["fonts"][face.strip()]
    fb = _tables()["fallback"]
    ascii_w, ex, han, cjk = m["ascii"], m["ex"], m["han"], m["cjk"]

    def fn(cp: int) -> float:
        if 0x20 <= cp <= 0x7e:
            return ascii_w[cp - 0x20]
        if fallback:
            v = ex.get(cp)
            if v is None:
                v = fb.get(cp)
            if v is not None:
                return v
        if is_halfwidth_form(cp):
            return 500
        if han is not None and _is_hanja(cp):
            return han
        return cjk
    return fn


# ── 폭 클래스 ─────────────────────────────────────────────────────────
_FIXED_PITCH = re.compile(r"^(굴림체|돋움체|바탕체|궁서체|명조|고딕)$")
_REFLOW_ALIAS = {
    "Haansoft Batang": "한컴바탕", "Haansoft Dotum": "한컴돋움",
    "HCR Batang": "함초롬바탕", "HCR Dotum": "함초롬돋움",
}


def face_class_of(face: Optional[str]) -> str:
    if face and has_font_metrics(face):
        return "font:" + face.strip()
    return "fixedPitch" if face and _FIXED_PITCH.match(face.strip()) else "hcr"


def face_class_for_reflow(face: Optional[str]) -> str:
    """조판 재현용 폭 클래스 — 실측 표·고정폭은 그대로, 표 없는 한글 글꼴은 'cjk'(한글 1em)."""
    if face:
        face = _REFLOW_ALIAS.get(face.strip(), face)
    c = face_class_of(face)
    if c != "hcr" or not face or face.strip().startswith("함초롬"):
        return c
    return "cjk"


def synthetic_bold_em(face: Optional[str], hft: bool = False) -> int:
    """굵은 글꼴이 따로 없는 옛 HFT 글꼴의 진하게 폭 더하기(em×1000)."""
    if not face:
        return 0
    f = face.strip()
    if re.match(r"^(명조|고딕|필기)$", f):
        return 50
    if hft and (re.match(r"^(한양|휴먼)", f) or re.match(r"^(#세나루|강낭콩|HCI Tulip|신명 태고딕)$", f)):
        return 50
    return 0


def _gothic_w(cp: int) -> float:
    if cp >= 0x80:
        return 1000
    if 0x41 <= cp <= 0x5a:
        return 720
    if 0x61 <= cp <= 0x7a:
        return 560
    if 0x30 <= cp <= 0x39:
        return 580
    if cp in (0x28, 0x29, 0x5b, 0x5d):
        return 350
    if cp in (0x2e, 0x2c, 0x3a, 0x3b, 0x27):
        return 280
    return 500


def _cjk_w(cp: int) -> float:
    return 500 if is_halfwidth_form(cp) else 1000 if cp >= 0x1100 else char_width_em1000(cp)


def _fixed_pitch_w(cp: int) -> float:
    return 500 if cp < 0x80 or is_halfwidth_form(cp) else 1000


def _is_pua_full(cp: int) -> bool:
    return cp <= 0xf02fb or 0xf035f <= cp <= 0xf03f4


def _base_width_fn(face_class: Optional[str], fallback: bool) -> Callable[[int], float]:
    if face_class == "fixedPitch":
        return _fixed_pitch_w
    if face_class == "gothic":
        return lambda cp: 500 if is_halfwidth_form(cp) else _gothic_w(cp)
    if face_class == "cjk":
        return _cjk_w
    if face_class and face_class.startswith("font:"):
        return _font_width_fn(face_class[5:], fallback) or _gothic_w
    return char_width_em1000


@lru_cache(maxsize=512)
def width_fn_of(face_class: Optional[str], fallback: bool = True) -> Callable[[int], float]:
    """폭 클래스 → advance(em×1000) 함수."""
    base = _base_width_fn(face_class, fallback)
    hcr = face_class in ("hcr", "font:함초롬돋움", "font:함초롬바탕")
    fb = _tables()["fallback"]

    def f(cp: int) -> float:
        if cp >= 0xf0000:
            return 1000 if _is_pua_full(cp) else 500
        if cp == 0xf0a0:
            return base(0x20)
        if not hcr and 0x2776 <= cp <= 0x2793:
            return 1000
        return base(cp)

    if fallback and face_class in ("fixedPitch", "cjk"):
        def g(cp: int) -> float:
            if _is_zero_width(cp):
                return 0
            v = fb.get(cp)
            return v if v is not None else f(cp)
        return g
    return lambda cp: 0 if _is_zero_width(cp) else f(cp)


# ── 한컴 정수 산식 ────────────────────────────────────────────────────
def mul_div(a: float, b: float, c: float) -> int:
    """MulDiv — 반올림(0에서 멀어지는 쪽)."""
    e = a * b
    return math.trunc((e - c / 2) / c if e < 0 else (e + c / 2) / c)


def hancom_em_width(em: float, height: int, ratio: int, spacing: int) -> int:
    """폭(em×1000)이 정해진 글자의 한컴 조판 폭 — 글자마다 4 단위로 양자화."""
    q = height // 4
    w = 4 * mul_div(em, q, 1000) if ratio == 100 else 4 * math.trunc(em * q * ratio / 100000)
    if spacing:
        w += 4 * mul_div(w // 4, spacing, 100)
    return w


def _is_space_cp(cp: int) -> bool:
    return cp in (0x20, 0xa0)


def hancom_char_width(ch: str, height: int, ratio: int, spacing: int,
                      face_class: Optional[str] = None, em_add: float = 0,
                      fallback: bool = True) -> int:
    """한컴 조판의 글자 폭(HWPUNIT). 자간은 글자 폭의 %로 더해진다."""
    cp = ord(ch)
    if cp == 0x2005:                      # 고정폭 빈칸 1/4em
        s = height // 16
        w = 4 * (s if ratio == 100 else mul_div(s, ratio, 100))
    elif _is_space_cp(cp):                # 공백: 반각 고정(useFontSpace=0)
        s = height // 8
        w = 4 * (s if ratio == 100 else mul_div(s, ratio, 100))
    else:
        return hancom_em_width(width_fn_of(face_class, fallback)(cp) + em_add, height, ratio, spacing)
    if spacing:
        w += 4 * mul_div(w // 4, spacing, 100)
    return w


# ── 글자 모양과 언어 분류 ─────────────────────────────────────────────
@dataclass
class LangStyle:
    face: Optional[str] = None
    ratio: int = 100
    spacing: int = 0
    rel: int = 100
    hft: bool = False


@dataclass
class CharStyle:
    """charPr 하나의 폭 관련 속성. 한글 칸이 기본, 다른 언어 칸은 ``langs``."""
    height: int = 1000
    bold: bool = False
    face: Optional[str] = None
    ratio: int = 100
    spacing: int = 0
    rel: int = 100
    hft: bool = False
    font_space: bool = False
    script: bool = False
    before2024: bool = False
    half_quote: bool = False
    langs: Dict[str, LangStyle] = field(default_factory=dict)   # latin/hanja/japanese/symbol


def _is_latin_cp(cp: int) -> bool:
    return cp < 0x250 or 0x1e00 <= cp < 0x2000 or 0x2018 <= cp < 0x2020


def hancom_lang_of(cp: int) -> str:
    """한컴 언어 분류 — 글자는 제 언어 칸의 글꼴·장평·자간·상대크기로 잰다."""
    if _is_latin_cp(cp):
        return "latin"
    if 0x1100 <= cp < 0x1200 or 0x3130 <= cp < 0x3190 or 0xa960 <= cp < 0xa980 or 0xac00 <= cp < 0xd800:
        return "hangul"
    if 0x3400 <= cp < 0x4dc0 or 0x4e00 <= cp < 0xa000 or 0xf900 <= cp < 0xfb00 or 0x20000 <= cp < 0x30000:
        return "hanja"
    if 0x3040 <= cp < 0x3100 or 0x31f0 <= cp < 0x3200 or cp == 0x3012:
        return "japanese"
    if 0xe000 <= cp < 0xf900 or cp >= 0xf0000:
        return "hangul"
    return "symbol"


def glyph_width(ch: str, st: CharStyle, fallback: bool = True, spacing_delta: int = 0):
    """한컴 조판의 글자 폭과 그 중 자간 몫 (w, sp) — HWPUNIT.

    ``spacing_delta``: 저장된 자간에 더할 값(%) — 자간 자동조정용 (kordoc에 없는 인자).
    """
    cp = ord(ch)
    space = cp in (0x20, 0xa0)
    lang = "hangul" if space else hancom_lang_of(cp)
    L = None if space or lang == "hangul" else st.langs.get(lang)
    rel = st.rel if space or L is None else L.rel
    h = mul_div(st.height, rel, 100) if rel != 100 else st.height
    if not space and st.script:
        h = mul_div(h, 16, 25)
    ratio = L.ratio if L else st.ratio
    if space:
        lat = st.langs.get("latin")
        spacing = lat.spacing if lat else st.spacing
    else:
        spacing = L.spacing if L else st.spacing
    spacing += spacing_delta
    face1 = (L.face if L and L.face else st.face)
    face0 = ("바탕" if st.before2024 else "한컴바탕") if face1 == "Batang" else face1
    hft = L.hft if L else st.hft
    bold_face = None
    if not space and st.bold and hft and face0 and font_has_glyph(face0 + " Bold", cp):
        bold_face = face0 + " Bold"
    b24 = _tables()["before2024"]
    old_em = None
    if st.half_quote and face0 == "휴먼명조" and cp in (0x201c, 0x201d):
        old_em = 500
    elif st.half_quote and not st.before2024 and face0 == "휴먼명조" and cp in (0x2018, 0x2019):
        old_em = 312
    elif st.before2024 and face0 and not (face0 == "신명조" and (st.half_quote or hft)):
        old_em = b24.get(face0, {}).get(cp)
    elif not st.half_quote and face0 == "휴먼명조" and cp == 0x2027:
        old_em = b24.get(face0, {}).get(cp)
    fc = face_class_for_reflow(bold_face or face0)
    if space and st.font_space:
        fs_em = font_space_em(st.face)
        if fs_em is not None:
            q = h // 4
            b = 4 * mul_div(fs_em, q, 1000) if ratio == 100 else 4 * math.trunc(fs_em * q * ratio / 100000)
            s = 4 * mul_div(b // 4, spacing, 100) if spacing else 0
            return b + s, s
    b_add = 0
    if not space and st.bold and not bold_face:
        b_add = synthetic_bold_em(L.face if L and L.face else st.face, hft)
    if old_em is not None:
        b0 = hancom_em_width(old_em + b_add, h, ratio, 0)
        w0 = hancom_em_width(old_em + b_add, h, ratio, spacing) if spacing else b0
        return w0, w0 - b0
    base = hancom_char_width(ch, h, ratio, 0, fc, b_add, fallback)
    w = hancom_char_width(ch, h, ratio, spacing, fc, b_add, fallback) if spacing else base
    return w, w - base
