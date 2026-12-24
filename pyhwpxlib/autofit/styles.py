# -*- coding: utf-8 -*-
"""header.xml → 줄 나눔 계산용 글자 모양·문단 속성.

글꼴 칸 해석(언어별 글꼴·HFT 여부·한양 TTF 대체 글꼴)과 저장 판 판별 규칙은 kordoc
(https://github.com/chrisryugj/kordoc, MIT) ``src/render/head-styles.ts`` 를 따랐다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Optional

from lxml import etree

from .metrics import CharStyle, LangStyle

HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
_NS_FIX = [
    (b"http://www.hancom.co.kr/hwpml/2016/", b"http://www.hancom.co.kr/hwpml/2011/"),
    (b"http://www.hancom.co.kr/hwpml/2024/", b"http://www.hancom.co.kr/hwpml/2011/"),
]
_LANG_KEYS = ("latin", "hanja", "japanese", "symbol")


@dataclass
class ParaGeom:
    mode: str = "charAll"        # 'charAll' = 글자 단위(KEEP_WORD), 'keep' = 어절 단위(BREAK_WORD)
    latin_break: bool = False
    condense: int = 0
    heading: bool = False        # 번호·글머리표 문단 (머리 폭이 첫 줄을 차지)
    squeeze: bool = False
    margin_left: int = 0         # HWPUNIT
    margin_right: int = 0
    intent: int = 0              # 첫 줄 들여쓰기(+) / 내어쓰기(−)


@dataclass
class Styles:
    char: Dict[str, CharStyle] = field(default_factory=dict)
    para: Dict[str, ParaGeom] = field(default_factory=dict)
    before2024: bool = False
    early2024: bool = False


def _local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def _int(el, attr: str, default: int) -> int:
    if el is None:
        return default
    v = el.get(attr)
    if v is None or v == "":
        return default
    try:
        return int(float(v))
    except ValueError:
        return default


def app_version(version_xml: Optional[str]):
    """version.xml → (major, build). 12 = 한글 2022, 13 = 2024. 모르면 (None, None)."""
    if not version_xml:
        return None, None
    m = re.search(r'appVersion="\s*(\d+)(?:\s*,\s*\d+\s*,\s*\d+\s*,\s*(\d+))?', version_xml)
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(2)) if m.group(2) else None


def _collect_fonts(root, lang: str):
    """fontfaces 의 lang 그룹: id → 글꼴명, HFT id 집합."""
    fonts: Dict[str, str] = {}
    hft = set()
    faces = next((e for e in root.iter() if _local(e) == "fontfaces"), None)
    if faces is None:
        return fonts, hft
    groups = [e for e in faces if _local(e) == "fontface"]
    group = next((g for g in groups if (g.get("lang") or "").upper() == lang), groups[0] if groups else None)
    if group is None:
        return fonts, hft
    for e in group:
        if _local(e) != "font":
            continue
        fid, face, typ = e.get("id"), e.get("face"), e.get("type")
        # 한양 글꼴은 HFT 로만 있다 — TTF 항목이면 한컴은 대체 글꼴(substFont)로 조판한다
        if face and typ == "TTF" and face.startswith("한양"):
            sub = next((c for c in e if _local(c) == "substFont"), None)
            if sub is not None and sub.get("face"):
                face, typ = sub.get("face"), sub.get("type")
        if fid is not None and face:
            fonts[fid] = face
        if fid is not None and typ == "HFT":
            hft.add(fid)
    return fonts, hft


def load_styles(header_xml: bytes, version_xml: Optional[str] = None) -> Styles:
    for old, new in _NS_FIX:
        if old in header_xml:
            header_xml = header_xml.replace(old, new)
    root = etree.fromstring(header_xml)
    major, build = app_version(version_xml)
    major = major or 0
    build = build or 0
    before2024 = 0 < major < 13
    half_quote = (major == 12 and build >= 4605) or (major == 13 and build >= 3901) or major > 13
    early2024 = major == 13 and 0 < build < 3622
    styles = Styles(before2024=before2024, early2024=early2024)

    hangul_fonts, hangul_hft = _collect_fonts(root, "HANGUL")
    lang_fonts = {
        "latin": _collect_fonts(root, "LATIN"),
        "hanja": _collect_fonts(root, "HANJA"),
        "japanese": _collect_fonts(root, "JAPANESE"),
        "symbol": _collect_fonts(root, "SYMBOL"),
    }

    for el in root.iter(f"{HH}charPr"):
        cid = el.get("id")
        if cid is None:
            continue
        child = {(_local(c)): c for c in el}
        font_ref, ratio_el, sp_el, rel_el = (child.get(k) for k in ("fontRef", "ratio", "spacing", "relSz"))
        fref = (lambda k: font_ref.get(k) if font_ref is not None else None)
        hangul_id = fref("hangul") if fref("hangul") is not None else fref("latin")
        face = hangul_fonts.get(hangul_id) if hangul_id is not None else None
        hft = (fref("hangul") or "") in hangul_hft
        st = CharStyle(
            height=_int(el, "height", 1000) or 1000,
            bold="bold" in child,
            face=face,
            ratio=_int(ratio_el, "hangul", 100) or 100,
            spacing=_int(sp_el, "hangul", 0),
            rel=_int(rel_el, "hangul", 100),
            hft=hft,
            font_space=el.get("useFontSpace") == "1",
            script="supscript" in child or "subscript" in child,
            before2024=before2024,
            half_quote=half_quote,
        )
        for lang in _LANG_KEYS:
            fonts, hfts = lang_fonts[lang]
            ref = fref(lang) or ""
            if lang == "latin":
                lhft = ref in hfts
            else:
                lhft = (ref in hfts) if ref in fonts else hft
            ls = LangStyle(
                face=fonts.get(ref) or face,
                ratio=_int(ratio_el, lang, 100),
                spacing=_int(sp_el, lang, 0),
                rel=_int(rel_el, lang, 100),
                hft=lhft,
            )
            # kordoc: 영문 칸이 한글 칸과 글꼴·장평·자간·상대크기가 같으면 한글 칸(HFT 여부 포함)으로 잰다
            if lang == "latin" and (ls.face, ls.ratio, ls.spacing, ls.rel) == (face, st.ratio, st.spacing, st.rel):
                ls.hft = hft
            st.langs[lang] = ls
        styles.char[cid] = st

    for el in root.iter(f"{HH}paraPr"):
        pid = el.get("id")
        if pid is None:
            continue
        g = ParaGeom(condense=_int(el, "condense", 0))
        heading = next((c for c in el.iter() if _local(c) == "heading"), None)
        if heading is not None and (heading.get("type") or "NONE") != "NONE":
            g.heading = True
        bs = next((c for c in el.iter() if _local(c) == "breakSetting"), None)
        if bs is not None:
            # 이름과 반대: BREAK_WORD = 어절, KEEP_WORD = 글자
            g.latin_break = bs.get("breakLatinWord") == "BREAK_WORD"
            g.squeeze = bs.get("lineWrap") == "SQUEEZE"
            if bs.get("breakNonLatinWord") == "BREAK_WORD":
                g.mode = "keep"
        margin = next((c for c in el.iter() if _local(c) == "margin"), None)
        if margin is not None:
            # hp:switch 없이 paraPr 바로 아래에 있는 margin 은 값이 두 배 단위다 (kordoc 실측 규칙)
            plain = _local(margin.getparent()) == "paraPr"

            def mv(name: str) -> int:
                c = next((x for x in margin.iter() if _local(x) == name), None)
                if c is None:
                    return 0
                try:
                    x = int(float(c.get("value") or 0))
                except ValueError:
                    return 0
                if c.get("unit") == "CHAR":
                    x *= 5
                return int(x / 2) if plain else x

            g.margin_left, g.margin_right, g.intent = mv("left"), mv("right"), mv("intent")
        if g.heading and not before2024 and not early2024:
            g.condense = 0          # 2024: 번호·글머리표 문단은 공백 압축 없이 채운다
        styles.para[pid] = g
    return styles
