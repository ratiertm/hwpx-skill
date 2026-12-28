"""Resolve the font stacks rhwp emits to fonts that are actually installed.

rhwp writes every text run with a CSS-style stack, original font first::

    font-family="함초롬바탕,'Batang','바탕','AppleMyungjo','Noto Serif KR',serif"

Rasterizing that SVG with Cairo needs one family name fontconfig can find.
Up to 0.20.1 the PNG path replaced *every* stack with NanumGothic, so a
document set in 함초롬바탕 was measured and drawn with a gothic face of
different widths — line breaks and page counts drifted from Hancom's.

This module resolves the *document's* font — the first family of the stack,
under any of its names (``함초롬바탕`` / ``HCR Batang``) — when it is installed
and covers the text, and otherwise falls back to the bundled NanumGothic. The
same answer is used for measuring and for drawing, so the two cannot disagree.

The later families of a stack are rhwp's look-alike suggestions and are not
used: rhwp lays known fonts out with its own metric tables, and a look-alike
with different advances collides with its neighbours (AppleMyungjo's
full-width ``·`` lands on the next glyph of a 함초롬바탕 line, whose slot for
it is a third of an em). NanumGothic's advances are close enough not to.

The index comes from ``fc-list``. Where fontconfig is absent (typically
Windows) the index is empty and every stack resolves to the fallback — the
pre-0.20.2 behaviour.
"""
from __future__ import annotations

import dataclasses
import functools
import html
import re
import subprocess
from dataclasses import dataclass
from typing import Dict, Iterable, Optional, Sequence, Tuple

__all__ = [
    "FontEntry",
    "FontResolver",
    "needs_cjk",
    "rewrite_svg_fonts",
    "split_font_stack",
    "system_font_index",
]

# CSS generic families name a class of fonts, not a font. They are skipped
# while walking a stack; the resolver's fallback stands in for them.
_GENERIC_FAMILIES = frozenset({
    "serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui",
})

# fc-list style names, best first, for picking the upright regular face.
_STYLE_RANK = {"regular": 0, "normal": 0, "roman": 0, "일반체": 0,
               "book": 1, "medium": 1, "중간체": 1}

# Style names that mark a face heavy enough to serve font-weight="bold".
_BOLD_TOKENS = ("bold", "heavy", "black", "볼드")

# Stroke width, in em, that thickens a regular face to roughly bold weight.
_FAUX_BOLD_EM = 0.03

_FC_TIMEOUT = 10  # seconds


@dataclass(frozen=True)
class FontEntry:
    """One resolvable font.

    ``family`` is an ASCII name: Cairo's toy font API does not match the
    localized names fontconfig lists (``나눔고딕`` falls through to the
    default font while ``NanumGothic`` resolves).
    """

    family: str
    path: str
    index: int = 0          # face index inside a .ttc collection
    korean: bool = True     # covers Hangul
    source: str = "system"  # "system" (installed match) | "fallback"
    has_bold: bool = True   # the family ships a bold face


def _normalize(name: str) -> str:
    return " ".join(name.strip().strip("\"'").lower().split())


def needs_cjk(text: str) -> bool:
    """True when ``text`` has characters a Latin-only font will not cover.

    Blank text counts as needing coverage: a ``font-family`` on a container
    element may apply to Korean text further down.
    """
    if not text or not text.strip():
        return True
    return any(ord(ch) >= 0x1100 for ch in text)


def split_font_stack(stack: str) -> list[str]:
    """``"함초롬바탕,'Batang',serif"`` → ``["함초롬바탕", "Batang", "serif"]``."""
    return [f.strip().strip("\"'").strip() for f in stack.split(",") if f.strip()]


def _fc_list(pattern: Optional[str], fmt: str) -> str:
    cmd = ["fc-list"] + ([pattern] if pattern else []) + ["--format", fmt]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=_FC_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if res.returncode != 0:
        return ""
    return res.stdout.decode("utf-8", errors="replace")


def _parse_fc_list(listing: str, korean_faces: Iterable[Tuple[str, int]]) -> Dict[str, FontEntry]:
    """Build ``normalized family name → FontEntry`` from ``fc-list`` output.

    ``listing`` lines are ``families|styles|file|index``; a font with several
    names (``NanumGothic,나눔고딕``) is reachable through each of them.
    """
    korean = set(korean_faces)
    best: Dict[str, Tuple[int, FontEntry]] = {}
    bold_families: set[str] = set()
    for line in listing.splitlines():
        parts = line.split("|")
        if len(parts) != 4:
            continue
        families, styles, path, idx_s = parts
        names = [n.strip() for n in families.split(",") if n.strip()]
        # macOS lists hidden UI faces as ".Apple SD Gothic NeoI" etc.
        if not names or any(n.startswith(".") for n in names):
            continue
        ascii_names = [n for n in names if n.isascii()]
        if not ascii_names:
            continue  # Cairo could not select it by name
        try:
            index = int(idx_s)
        except ValueError:
            index = 0
        style_names = [s.strip().lower() for s in styles.split(",")]
        if any(tok in s for s in style_names for tok in _BOLD_TOKENS):
            bold_families.add(ascii_names[0])
        rank = min((_STYLE_RANK.get(s, 2) for s in style_names), default=2)
        entry = FontEntry(family=ascii_names[0], path=path, index=index,
                          korean=(path, index) in korean)
        for name in names:
            key = _normalize(name)
            cur = best.get(key)
            if cur is None or rank < cur[0]:
                best[key] = (rank, entry)
    return {
        k: dataclasses.replace(e, has_bold=e.family in bold_families)
        for k, (_, e) in best.items()
    }


@functools.lru_cache(maxsize=1)
def system_font_index() -> Dict[str, FontEntry]:
    """Installed fonts by normalized family name (cached per process).

    Empty when ``fc-list`` is unavailable. Call
    ``system_font_index.cache_clear()`` after installing fonts mid-process.
    """
    listing = _fc_list(None, "%{family}|%{style}|%{file}|%{index}\n")
    if not listing:
        return {}
    korean: set[Tuple[str, int]] = set()
    for line in _fc_list(":lang=ko", "%{file}|%{index}\n").splitlines():
        path, _, idx_s = line.rpartition("|")
        try:
            korean.add((path, int(idx_s)))
        except ValueError:
            continue
    return _parse_fc_list(listing, korean)


class FontResolver:
    """Pick the font to measure and draw a font stack with.

    Args:
        fallback_family: family used when the stack's font is not installed.
            Default ``"NanumGothic"`` — bundled with pyhwpxlib and registered
            with fontconfig by ``render_to_png(register_fonts=True)``.
        index: ``normalized name → FontEntry`` map. Default: the fonts
            fontconfig reports. Pass a dict to pin the result in tests.
    """

    def __init__(self, fallback_family: str = "NanumGothic",
                 index: Optional[Dict[str, FontEntry]] = None):
        self._index = system_font_index() if index is None else index
        self.fallback = self._make_fallback(fallback_family)
        self._cache: Dict[Tuple[str, bool], FontEntry] = {}
        # normalized first family of each stack seen → family chosen for it
        self.used: Dict[str, str] = {}

    def _make_fallback(self, family: str) -> FontEntry:
        hit = self._index.get(_normalize(family))
        if hit is not None:
            return dataclasses.replace(hit, source="fallback")
        from pyhwpxlib.vendor import NANUM_GOTHIC_REGULAR
        return FontEntry(family, str(NANUM_GOTHIC_REGULAR), 0, True, "fallback")

    def resolve(self, families: Sequence[str], need_korean: bool = True) -> FontEntry:
        """The stack's own font (``families[0]``) if installed, else the fallback.

        With ``need_korean`` a font without Hangul is passed over, so Korean
        text never lands on a Latin-only face (Cairo does no glyph fallback
        and would draw nothing).
        """
        first = _normalize(families[0]) if families else ""
        key = (first, need_korean)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        chosen = self.fallback
        if first and first not in _GENERIC_FAMILIES:
            entry = self._index.get(first)
            if entry is not None and (entry.korean or not need_korean):
                chosen = entry
        self._cache[key] = chosen
        if first:
            self.used.setdefault(first, chosen.family)
        return chosen


_FONT_TAG_RE = re.compile(r'<([A-Za-z][\w:-]*)([^<>]*?)\sfont-family="([^"]*)"([^<>]*)>([^<]*)')
_BOLD_ATTR_RE = re.compile(r'\sfont-weight="(?:bold|bolder|[6-9]00)"')
_SIZE_ATTR_RE = re.compile(r'\sfont-size="([\d.]+)')
_FILL_ATTR_RE = re.compile(r'\sfill="([^"]*)"')


def _faux_bold_attrs(attrs: str) -> str:
    """Stroke attributes that thicken a text element whose font has no bold face.

    Cairo does not synthesize bold, so without this a bold heading in a
    regular-only family (휴먼명조, AppleMyungjo) would be drawn light.
    """
    if not _BOLD_ATTR_RE.search(attrs) or " stroke=" in attrs:
        return ""
    size = _SIZE_ATTR_RE.search(attrs)
    if size is None:
        return ""
    fill = _FILL_ATTR_RE.search(attrs)
    color = fill.group(1) if fill else "#000000"
    width = float(size.group(1)) * _FAUX_BOLD_EM
    return f' stroke="{color}" stroke-width="{width:.3f}" stroke-linejoin="round"'


def rewrite_svg_fonts(svg: str, resolver: FontResolver) -> str:
    """Replace each ``font-family`` stack in ``svg`` with its resolved family.

    The text that directly follows the tag decides whether Korean coverage is
    required, so a Latin run keeps its Latin font. Bold text in a family
    without a bold face gets a thin stroke instead.
    """
    def _sub(m: "re.Match[str]") -> str:
        tag, before, stack, after, text = m.groups()
        entry = resolver.resolve(split_font_stack(html.unescape(stack)),
                                 needs_cjk(html.unescape(text)))
        family = html.escape(entry.family, quote=True)
        extra = "" if entry.has_bold else _faux_bold_attrs(before + after)
        return f'<{tag}{before} font-family="{family}"{after}{extra}>{text}'

    return _FONT_TAG_RE.sub(_sub, svg)
