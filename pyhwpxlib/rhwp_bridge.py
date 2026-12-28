"""HWP/HWPX → SVG renderer via rhwp WASM.

Loads the rhwp WebAssembly binary (built from the `rhwp` Rust project by
Edward Kim, MIT licensed) and exposes a minimal Python API for rendering
HWP/HWPX documents to SVG strings.

This module is intended for **preview** use cases — e.g., letting an LLM
inspect a generated HWPX without having to ship a full native renderer.

The renderer keeps one WASM instance per engine; the instance is not
thread-safe and should be used from a single thread.

Dependencies
------------
- wasmtime: required (``pip install wasmtime``)
- Pillow:    optional. Enables accurate text advance-width measurement.
             Without Pillow a simple em-based heuristic is used.

WASM binary resolution order
----------------------------
1. ``RHWP_WASM_PATH`` environment variable (explicit override).
2. Bundled package resource (``pyhwpxlib/vendor/rhwp_bg.wasm``).
3. Installed VS Code extension ``edwardkim.rhwp-vscode-*`` (development fallback).
4. Raises ``RhwpWasmNotFoundError`` with an install hint.
"""
from __future__ import annotations

import ctypes
import functools
import os
import re
import sys
import threading
from pathlib import Path
from typing import Optional

try:
    import wasmtime
    _HAS_WASMTIME = True
except ImportError:
    wasmtime = None  # type: ignore[assignment]
    _HAS_WASMTIME = False

_WASMTIME_INSTALL_HINT = (
    "pyhwpxlib.rhwp_bridge.RhwpEngine requires `wasmtime`. "
    "Install with `pip install pyhwpxlib[preview]`."
)

# importlib.resources.files() is standard on 3.9+; on 3.8 use the backport if present.
if sys.version_info >= (3, 9):
    from importlib.resources import files as _resource_files, as_file as _resource_as_file
else:  # pragma: no cover
    try:
        from importlib_resources import files as _resource_files, as_file as _resource_as_file  # type: ignore
    except ImportError:
        _resource_files = None  # type: ignore
        _resource_as_file = None  # type: ignore

try:
    from PIL import ImageFont
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False

try:
    from fontTools.ttLib import TTFont
    from fontTools.subset import Subsetter, Options as SubsetOptions
    _HAS_FONTTOOLS = True
except ImportError:
    _HAS_FONTTOOLS = False


class RhwpWasmNotFoundError(RuntimeError):
    """Raised when the rhwp WASM binary cannot be located."""


class RhwpError(RuntimeError):
    """Generic rhwp WASM error (load, render, etc.)."""


# ---------------------------------------------------------------------------
# WASM binary resolution
# ---------------------------------------------------------------------------

def _find_wasm() -> Path:
    """Resolve the rhwp WASM binary path.

    Resolution order:
    1. ``RHWP_WASM_PATH`` environment variable (explicit override).
    2. Bundled package resource (``pyhwpxlib/vendor/rhwp_bg.wasm``).
    3. VS Code extension installation (development fallback).
    4. Raise :class:`RhwpWasmNotFoundError` with an install hint.
    """
    # Step 1: explicit env var
    env = os.environ.get("RHWP_WASM_PATH")
    if env:
        p = Path(env).expanduser()
        if p.is_file():
            return p
        raise RhwpWasmNotFoundError(
            f"RHWP_WASM_PATH is set but not a file: {p}"
        )

    # Step 2: bundled package resource (normal case for PyPI installs)
    if _resource_files is not None and _resource_as_file is not None:
        try:
            resource = _resource_files("pyhwpxlib.vendor") / "rhwp_bg.wasm"
            with _resource_as_file(resource) as real_path:
                if Path(real_path).is_file():
                    return Path(real_path)
        except (ModuleNotFoundError, FileNotFoundError):
            pass

    # Step 3: VS Code extension fallback (development)
    ext_root = Path.home() / ".vscode/extensions"
    if ext_root.is_dir():
        candidates = sorted(
            ext_root.glob("edwardkim.rhwp-vscode-*/dist/media/rhwp_bg.wasm")
        )
        if candidates:
            return candidates[-1]  # latest version by sort

    raise RhwpWasmNotFoundError(
        "rhwp WASM binary not found. "
        "Install with: pip install pyhwpxlib[preview]\n"
        "Or set RHWP_WASM_PATH to a valid rhwp_bg.wasm file."
    )


# ---------------------------------------------------------------------------
# Text measurement
# ---------------------------------------------------------------------------

# Bundled font paths (shipped with pyhwpxlib)
from pyhwpxlib.vendor import NANUM_GOTHIC_REGULAR, NANUM_GOTHIC_BOLD

_BUNDLED_REGULAR = str(NANUM_GOTHIC_REGULAR)
_BUNDLED_BOLD = str(NANUM_GOTHIC_BOLD)

# System font map — resolved per-platform at import time.
# Bundled fonts use package-relative paths (cross-platform).
# System fonts are checked for existence before registration.

def _build_font_map() -> dict[str, str]:
    """Build font map with bundled fonts + platform-specific system fonts."""
    fmap: dict[str, str] = {
        # Bundled NanumGothic (always available, cross-platform)
        "나눔고딕": _BUNDLED_REGULAR,
        "nanumgothic": _BUNDLED_REGULAR,
        "nanum gothic": _BUNDLED_REGULAR,
        # Legacy Hancom fonts → fallback to bundled NanumGothic
        "함초롬돋움": _BUNDLED_REGULAR,
        "함초롬바탕": _BUNDLED_REGULAR,
    }

    # Platform-specific system font candidates: (name, [paths])
    _SYSTEM_FONTS = [
        # Korean
        ("apple sd gothic neo", ["/System/Library/Fonts/AppleSDGothicNeo.ttc"]),
        ("malgun gothic", ["C:/Windows/Fonts/malgun.ttf"]),
        ("맑은 고딕", ["C:/Windows/Fonts/malgun.ttf"]),
        ("nanummyeongjo", [
            "/usr/share/fonts/truetype/nanum/NanumMyeongjo.ttf",
            "C:/Windows/Fonts/NanumMyeongjo.ttf",
        ]),
        ("나눔명조", [
            "/usr/share/fonts/truetype/nanum/NanumMyeongjo.ttf",
            "C:/Windows/Fonts/NanumMyeongjo.ttf",
        ]),
        ("noto sans cjk kr", [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]),
        # Latin
        ("helvetica", ["/System/Library/Fonts/Helvetica.ttc"]),
        ("arial", [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf",
        ]),
        ("times new roman", [
            "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
            "C:/Windows/Fonts/times.ttf",
        ]),
        ("courier new", [
            "/System/Library/Fonts/Supplemental/Courier New.ttf",
            "C:/Windows/Fonts/cour.ttf",
        ]),
    ]

    for name, paths in _SYSTEM_FONTS:
        for p in paths:
            if os.path.exists(p):
                fmap[name] = p
                break

    # Generic aliases — resolved dynamically below
    fmap["sans-serif"] = ""
    fmap["serif"] = ""
    return fmap


_DEFAULT_FONT_MAP = _build_font_map()


def _find_korean_font() -> str:
    """Find a Korean-capable font on the current system.

    Priority: bundled NanumGothic → system fonts (macOS/Windows/Linux).
    """
    # Bundled font always exists
    if NANUM_GOTHIC_REGULAR.exists():
        return _BUNDLED_REGULAR
    candidates = [
        # macOS
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        # Windows
        "C:/Windows/Fonts/malgun.ttf",
        "C:/Windows/Fonts/NanumGothic.ttf",
        # Linux
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    import glob
    for pattern in ["/usr/share/fonts/**/Nanum*.ttf", "/usr/share/fonts/**/NotoSans*CJK*.ttc"]:
        found = glob.glob(pattern, recursive=True)
        if found:
            return found[0]
    return _BUNDLED_REGULAR  # final resort: bundled font path


_KOREAN_FALLBACK = _find_korean_font()
_LATIN_FALLBACK = (
    "/System/Library/Fonts/Helvetica.ttc"
    if os.path.exists("/System/Library/Fonts/Helvetica.ttc")
    else _KOREAN_FALLBACK
)

# Fill generic aliases
_DEFAULT_FONT_MAP["sans-serif"] = _KOREAN_FALLBACK
_DEFAULT_FONT_MAP["serif"] = _KOREAN_FALLBACK


# Design Ref: §3.1 — Module-level cache state for Plan SC FR-01 (Engine cache)
# wasmtime.Engine compilation is the dominant cost (~851ms cold). Cache by
# wasm_path + PID guard so fork() in the parent process re-creates the engine
# in the child rather than sharing a JIT region across address spaces.
_ENGINE_CACHE: dict[str, tuple[object, object]] = {}  # wasm_path -> (Engine, Module)
_ENGINE_CACHE_PID: int = -1
_ENGINE_CACHE_LOCK = threading.Lock()


def _get_engine_and_module(wasm_path: str) -> tuple[object, object]:
    """Return cached (Engine, Module) for the given wasm_path.

    Lazy-initializes on first call per process. Re-creates if the PID has
    changed (fork-safety). Pure: same wasm_path → same Engine/Module pair
    within a process; different wasm_path → distinct entry.
    """
    global _ENGINE_CACHE_PID
    if not _HAS_WASMTIME:
        raise ImportError(_WASMTIME_INSTALL_HINT)
    pid = os.getpid()
    with _ENGINE_CACHE_LOCK:
        if _ENGINE_CACHE_PID != pid:
            _ENGINE_CACHE.clear()
            _ENGINE_CACHE_PID = pid
        cached = _ENGINE_CACHE.get(wasm_path)
        if cached is None:
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, wasm_path)
            _ENGINE_CACHE[wasm_path] = (engine, module)
            cached = (engine, module)
        return cached


# Design Ref: §3.1 — Module-level LRU for Plan SC FR-02 (text measure cache)
# Pure function: (font_path, size_int, text, is_bold) → width. Same inputs →
# same output. functools.lru_cache is thread-safe.
@functools.lru_cache(maxsize=4096)
def _measure_text_cached(
    font_path: str, size_int: int, text: str, is_bold: bool, index: int = 0
) -> float:
    if not _HAS_PIL:
        # Heuristic kept identical to legacy path (preserves accuracy when
        # Pillow is missing). is_bold is part of the cache key for forward
        # compat but doesn't affect the heuristic.
        w = 0.0
        for ch in text:
            cp = ord(ch)
            if cp > 0x2E80 or cp == 0x3000:
                w += size_int
            else:
                w += size_int * 0.5
        return w
    try:
        ft = ImageFont.truetype(font_path, size_int, index=index)
    except Exception:
        ft = ImageFont.truetype(_KOREAN_FALLBACK, size_int)
    try:
        w = ft.getlength(text)  # type: ignore[attr-defined]
    except AttributeError:  # very old Pillow
        bbox = ft.getbbox(text)  # type: ignore[attr-defined]
        w = bbox[2] - bbox[0]
    return float(w)


class _TextMeasurer:
    """Measures text width given a CSS-style font string like
    ``bold 1000px "HY견고딕", 'Malgun Gothic', sans-serif``.
    Uses Pillow if available, otherwise returns a char-count heuristic.

    With ``resolver`` (a :class:`pyhwpxlib.font_resolver.FontResolver`) the
    font is whichever installed family the resolver picks for the stack —
    the same choice :func:`~pyhwpxlib.font_resolver.rewrite_svg_fonts` makes
    when the SVG is drawn — and ``font_map`` is not consulted for measuring.
    """

    def __init__(self, font_map: Optional[dict[str, str]] = None,
                 resolver=None):
        self._map = dict(_DEFAULT_FONT_MAP)
        if font_map:
            self._map.update({k.lower(): v for k, v in font_map.items()})
        self._resolver = resolver
        self._cache: dict[tuple[str, int], object] = {}  # (path, size_int) -> ImageFont
        self._css_cache: dict[str, tuple[list[str], float, bool]] = {}  # css_str -> parsed

    @staticmethod
    def _parse_css_font(css: str) -> tuple[list[str], float, bool]:
        s = css.strip()
        is_bold = bool(re.search(r"\bbold\b", s, re.IGNORECASE))
        s2 = re.sub(r"\b(bold|italic|oblique|normal)\b", "", s, flags=re.IGNORECASE).strip()
        m = re.search(r"([\d.]+)\s*px", s2)
        size = float(m.group(1)) if m else 16.0
        if m:
            s2 = s2[m.end():].lstrip(" ,")
        fams = [f.strip().strip("\"'").lower() for f in s2.split(",") if f.strip()]
        return fams, size, is_bold

    def _resolve_path(self, families: list[str]) -> str:
        for fam in families:
            path = self._map.get(fam)
            if path and os.path.exists(path):
                return path
        # Korean fallback if any Korean keyword in family list
        for fam in families:
            if any(k in fam for k in ("gothic", "myung", "batang", "nanum",
                                       "noto", "pretendard", "hy", "한", "맑",
                                       "굴", "바탕", "함초")):
                if os.path.exists(_KOREAN_FALLBACK):
                    return _KOREAN_FALLBACK
        if os.path.exists(_LATIN_FALLBACK):
            return _LATIN_FALLBACK
        return _KOREAN_FALLBACK  # final resort

    def measure(self, css_font: str, text: str) -> float:
        # Plan SC FR-02: delegate to module-level LRU cache for repeated
        # (font_path, size, text) combinations. Per-instance _css_cache stays
        # for CSS-string→parsed parsing reuse.
        if not text:
            return 0.0
        cached = self._css_cache.get(css_font)
        if cached is not None:
            fams, size, is_bold = cached
        else:
            fams, size, is_bold = self._parse_css_font(css_font)
            self._css_cache[css_font] = (fams, size, is_bold)

        isize = max(1, int(round(size)))
        if self._resolver is not None:
            from pyhwpxlib.font_resolver import needs_cjk
            entry = self._resolver.resolve(fams, needs_cjk(text))
            w = _measure_text_cached(entry.path, isize, text, is_bold, entry.index)
        else:
            w = _measure_text_cached(self._resolve_path(fams), isize, text, is_bold)
        if _HAS_PIL and isize and isize != size:
            w *= size / isize
        return w


# ---------------------------------------------------------------------------
# Font embedding
# ---------------------------------------------------------------------------

# Module-level font subset cache: (font_path, frozenset(codepoints)) → base64 string
_SUBSET_CACHE: dict[tuple[str, frozenset[int]], str] = {}


def _embed_fonts_in_svg(svg: str, font_map: dict[str, str]) -> str:
    """Parse SVG for font usage, subset TTFs, and inject @font-face CSS.

    Scans ``<text font-family="...">`` elements, finds matching TTF files,
    subsets them to only the characters actually used, base64-encodes the
    subsets, and inserts ``@font-face`` rules into the SVG ``<defs>``.

    Uses a module-level cache: identical (font_path, codepoints) combinations
    skip subsetting entirely. This significantly speeds up multi-page rendering.

    Requires ``fonttools``.  Returns the SVG unchanged if fonttools is missing.

    .. note::
       **Embedded @font-face vs cairosvg PNG conversion (v0.17.3 audit):**
       The subsetted TTFs produced here include the correct CJK glyphs
       (verified: 85 Korean codepoints subsetted into the NanumGothic
       data URL for a typical form). Browsers and most HTML/SVG viewers
       honor these @font-face data URLs and render Korean correctly.

       However, ``cairosvg`` (Cairo + pycairo path) does not reliably
       resolve ``@font-face`` data URLs for CJK text — the glyphs render
       as tofu (□□□) even when the embedded subset is valid. This is a
       cairosvg/Cairo limitation, not a fontTools subset bug.

       For PNG export use :func:`pyhwpxlib.api.render_to_png` which
       performs a regex substitution of every ``font-family`` attribute
       to a fontconfig-installed name (bundled NanumGothic) before
       calling cairosvg. That bypasses the @font-face path entirely.
    """
    if not _HAS_FONTTOOLS:
        return svg

    import base64
    import io

    # 1. Collect (font-family, characters) from SVG
    font_chars: dict[str, set[str]] = {}
    for m in re.finditer(
        r'font-family="([^"]+)"[^>]*>([^<]*)<', svg
    ):
        families_raw, text = m.group(1), m.group(2)
        if not text.strip():
            continue
        first_family = families_raw.split(",")[0].strip().strip("'\"")
        key = first_family.lower()
        if key not in font_chars:
            font_chars[key] = set()
        font_chars[key].update(text)

    if not font_chars:
        return svg

    # 2. Resolve font paths and generate @font-face
    resolver = _TextMeasurer(font_map=font_map)
    face_rules: list[str] = []

    for family_lower, chars in font_chars.items():
        path = resolver._resolve_path([family_lower])
        # If text contains Korean characters but resolved font is non-Korean,
        # force Korean fallback
        has_korean = any(0xAC00 <= ord(c) <= 0xD7A3 or 0x3131 <= ord(c) <= 0x318E for c in chars)
        if has_korean and not os.path.exists(path):
            path = _KOREAN_FALLBACK
        if not os.path.exists(path):
            continue
        codepoints = frozenset(ord(c) for c in chars if ord(c) > 32)
        if not codepoints:
            continue
        try:
            cache_key = (path, codepoints)
            b64 = _SUBSET_CACHE.get(cache_key)
            if b64 is None:
                font = TTFont(path, fontNumber=0)
                opts = SubsetOptions()
                opts.flavor = None  # keep as raw TTF (broadest SVG viewer support)
                opts.desubroutinize = True
                subsetter = Subsetter(options=opts)
                subsetter.populate(unicodes=set(codepoints))
                subsetter.subset(font)
                buf = io.BytesIO()
                font.save(buf)
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                font.close()
                _SUBSET_CACHE[cache_key] = b64
            # Use the original family name (preserving case) for CSS
            original_family = family_lower
            for m2 in re.finditer(r'font-family="([^"]*)"', svg):
                first = m2.group(1).split(",")[0].strip().strip("'\"")
                if first.lower() == family_lower:
                    original_family = first
                    break
            face_rules.append(
                f'@font-face {{ font-family: "{original_family}"; '
                f'src: url("data:font/ttf;base64,{b64}") format("truetype"); }}'
            )
        except Exception:
            continue

    if not face_rules:
        return svg

    # 3. Inject <style> after opening <svg ...> tag
    style_block = "\n<defs><style>\n" + "\n".join(face_rules) + "\n</style></defs>\n"
    insert_pos = svg.find(">")
    if insert_pos == -1:
        return svg
    return svg[: insert_pos + 1] + style_block + svg[insert_pos + 1 :]


# ---------------------------------------------------------------------------
# Public engine
# ---------------------------------------------------------------------------

class RhwpEngine:
    """Single-threaded HWP/HWPX renderer backed by rhwp WASM.

    Example
    -------
    >>> engine = RhwpEngine()
    >>> doc = engine.load("sample.hwpx")
    >>> doc.page_count
    3
    >>> svg = doc.render_page_svg(0)
    """

    def __init__(self, wasm_path: Optional[str | Path] = None,
                 font_map: Optional[dict[str, str]] = None,
                 font_resolver=None):
        if not _HAS_WASMTIME:
            raise ImportError(_WASMTIME_INSTALL_HINT)
        self._wasm_path = Path(wasm_path) if wasm_path else _find_wasm()
        # Plan SC FR-01: module-level Engine/Module cache amortizes the
        # ~851ms WASM compilation cost across instances.
        self._engine, self._module = _get_engine_and_module(str(self._wasm_path))
        self._store = wasmtime.Store(self._engine)
        # When set, text is measured with the installed font the resolver
        # picks for each stack (see pyhwpxlib.font_resolver).
        self.font_resolver = font_resolver
        self._measurer = _TextMeasurer(font_map=font_map, resolver=font_resolver)
        self._linker = self._build_linker()
        self._instance = self._linker.instantiate(self._store, self._module)
        self._exports = {
            e.name: self._instance.exports(self._store)[e.name]
            for e in self._module.exports
        }
        start = self._exports.get("__wbindgen_start")
        if start is not None:
            try:
                start(self._store)
            except Exception:
                pass
        self._memory = self._exports["memory"]

    # -- internal helpers -------------------------------------------------

    def _build_linker(self) -> "wasmtime.Linker":
        linker = wasmtime.Linker(self._engine)
        measurer = self._measurer

        def _read_utf8(ptr: int, length: int) -> str:
            if ptr == 0 or length == 0:
                return ""
            base = self._memory.data_ptr(self._store)
            addr = ctypes.addressof(base.contents) + ptr
            return bytes((ctypes.c_ubyte * length).from_address(addr)).decode(
                "utf-8", errors="replace"
            )

        def make_stub(name: str, results):
            if "measureTextWidth" in name:
                def real(font_ptr, font_len, text_ptr, text_len):
                    font = _read_utf8(font_ptr, font_len)
                    text = _read_utf8(text_ptr, text_len)
                    return measurer.measure(font, text)
                return real

            def stub(*_args):
                out = []
                for r in results:
                    rk = str(r)
                    if "f32" in rk or "f64" in rk:
                        out.append(0.0)
                    elif "externref" in rk or "anyref" in rk:
                        out.append(None)
                    else:
                        out.append(0)
                if not out:
                    return None
                if len(out) == 1:
                    return out[0]
                return tuple(out)
            return stub

        for imp in self._module.imports:
            ft = imp.type
            if not isinstance(ft, wasmtime.FuncType):
                continue
            linker.define_func(
                imp.module, imp.name, ft,
                make_stub(imp.name, list(ft.results)),
            )
        return linker

    def _mem_addr(self, offset: int) -> int:
        base = self._memory.data_ptr(self._store)
        return ctypes.addressof(base.contents) + offset

    def _mem_write(self, offset: int, data: bytes) -> None:
        ctypes.memmove(self._mem_addr(offset), data, len(data))

    def _mem_read(self, offset: int, length: int) -> bytes:
        return bytes((ctypes.c_ubyte * length).from_address(self._mem_addr(offset)))

    def _malloc_copy(self, data: bytes) -> int:
        ptr = self._exports["__wbindgen_malloc"](self._store, len(data), 1)
        self._mem_write(ptr, data)
        return ptr

    # -- public API -------------------------------------------------------

    def load(self, path: str | Path) -> "RhwpDocument":
        """Load a HWP or HWPX file from disk."""
        p = Path(path)
        data = p.read_bytes()
        return self.load_bytes(data, name=p.name)

    def load_bytes(self, data: bytes, *, name: str = "<bytes>") -> "RhwpDocument":
        """Load a HWP or HWPX document from an in-memory byte buffer."""
        ptr = self._malloc_copy(data)
        handle, err_ptr, is_err = self._exports["hwpdocument_new"](
            self._store, ptr, len(data)
        )
        if is_err:
            raise RhwpError(f"hwpdocument_new failed for {name}")
        return RhwpDocument(self, handle, name)


class RhwpDocument:
    """A loaded HWP/HWPX document. Do not construct directly; use ``RhwpEngine.load``."""

    def __init__(self, engine: RhwpEngine, handle: int, name: str):
        self._engine = engine
        self._handle = handle
        self.name = name
        self._closed = False
        exports = engine._exports
        self._page_count_fn = exports["hwpdocument_pageCount"]
        self._render_fn = exports["hwpdocument_renderPageSvg"]
        self._render_html_fn = exports.get("hwpdocument_renderPageHtml")
        self._render_tree_fn = exports.get("hwpdocument_getPageRenderTree")
        self._render_canvas_fn = exports.get("hwpdocument_renderPageCanvas")
        self._free_fn = exports["__wbg_hwpdocument_free"]
        self._wb_free = exports["__wbindgen_free"]

    @property
    def page_count(self) -> int:
        self._check()
        return int(self._page_count_fn(self._engine._store, self._handle))

    def render_page_svg(self, page: int, *, embed_fonts: bool = False) -> str:
        """Render a single page to an SVG string.

        Parameters
        ----------
        page : int
            Zero-based page index.
        embed_fonts : bool
            If True, subset and base64-embed used fonts into the SVG so it
            renders identically on any machine. Requires ``fonttools``.

            **Caveat (v0.17.3):** the embedded ``@font-face`` rules are
            honored by browsers and most HTML/SVG viewers, but **not** by
            ``cairosvg`` for CJK text. If your goal is a PNG export, use
            :func:`pyhwpxlib.api.render_to_png` (which uses a different
            font-substitution strategy). See :func:`_embed_fonts_in_svg`
            for details.
        """
        self._check()
        if page < 0 or page >= self.page_count:
            raise IndexError(f"page {page} out of range (0..{self.page_count - 1})")
        svg_ptr, svg_len, _err_ptr, is_err = self._render_fn(
            self._engine._store, self._handle, page
        )
        if is_err:
            raise RhwpError(f"renderPageSvg failed for page {page} of {self.name}")
        data = self._engine._mem_read(svg_ptr, svg_len)
        try:
            self._wb_free(self._engine._store, svg_ptr, svg_len, 1)
        except Exception:
            pass
        svg = data.decode("utf-8", errors="replace")
        if embed_fonts:
            svg = _embed_fonts_in_svg(svg, self._engine._measurer._map)
        return svg

    def render_all_svgs(self, *, embed_fonts: bool = False) -> list[str]:
        """Render every page to SVG strings."""
        return [self.render_page_svg(i, embed_fonts=embed_fonts)
                for i in range(self.page_count)]

    def render_all_svgs_parallel(self, *, embed_fonts: bool = False, max_workers: int | None = None) -> list[str]:
        """Render every page to SVG strings in parallel using a thread pool.

        Note: The underlying WASM engine call is protected by a lock to ensure
        thread-safety, but font embedding (heavy CPU) runs concurrently.
        """
        from concurrent.futures import ThreadPoolExecutor
        import threading

        lock = threading.Lock()
        results = ["" for _ in range(self.page_count)]

        def _worker(i):
            with lock:
                # WASM calls are not thread-safe on a single store
                svg = self.render_page_svg(i, embed_fonts=False)
            
            if embed_fonts:
                # Font embedding is pure Python/CPU, can run in parallel
                svg = _embed_fonts_in_svg(svg, self._engine._measurer._map)
            return i, svg

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            for i, svg in executor.map(_worker, range(self.page_count)):
                results[i] = svg
        
        return results

    def render_page_html(self, page: int) -> str:
        """Render a single page to an HTML fragment string.

        Useful for web embedding and for compact previews (smaller than
        base64 PNG). Requires the bundled rhwp WASM to export
        ``hwpdocument_renderPageHtml``.
        """
        self._check()
        if self._render_html_fn is None:
            raise RhwpError("bundled rhwp WASM does not export renderPageHtml")
        if page < 0 or page >= self.page_count:
            raise IndexError(f"page {page} out of range (0..{self.page_count - 1})")
        ptr, length, _err_ptr, is_err = self._render_html_fn(
            self._engine._store, self._handle, page
        )
        if is_err:
            raise RhwpError(f"renderPageHtml failed for page {page} of {self.name}")
        data = self._engine._mem_read(ptr, length)
        try:
            self._wb_free(self._engine._store, ptr, length, 1)
        except Exception:
            pass
        return data.decode("utf-8", errors="replace")

    def get_page_render_tree(self, page: int) -> dict:
        """Return the layout render tree for a page as a Python dict.

        The tree exposes bounding boxes and types (paragraph, table, image, ...)
        for every node — ideal for automated layout assertions such as
        "does the closing block fit on page 1?" without visual inspection.
        """
        self._check()
        if self._render_tree_fn is None:
            raise RhwpError("bundled rhwp WASM does not export getPageRenderTree")
        if page < 0 or page >= self.page_count:
            raise IndexError(f"page {page} out of range (0..{self.page_count - 1})")
        ptr, length, _err_ptr, is_err = self._render_tree_fn(
            self._engine._store, self._handle, page
        )
        if is_err:
            raise RhwpError(f"getPageRenderTree failed for page {page} of {self.name}")
        data = self._engine._mem_read(ptr, length)
        try:
            self._wb_free(self._engine._store, ptr, length, 1)
        except Exception:
            pass
        import json
        return json.loads(data.decode("utf-8", errors="replace"))

    def render_page_canvas_count(self, page: int) -> int:
        """Return the number of Canvas 2D drawing commands the renderer would emit.

        The bundled WASM's ``renderPageCanvas`` export produces only this count;
        real bitmap output requires a browser ``HtmlCanvasElement`` via
        ``renderPageToCanvas`` which is not accessible from Python.

        The count is still useful as a cheap sanity check (non-zero means the
        page has renderable content) and as a crude layout-complexity proxy.
        """
        self._check()
        if self._render_canvas_fn is None:
            raise RhwpError("bundled rhwp WASM does not export renderPageCanvas")
        if page < 0 or page >= self.page_count:
            raise IndexError(f"page {page} out of range (0..{self.page_count - 1})")
        count, _err_ptr, is_err = self._render_canvas_fn(
            self._engine._store, self._handle, page
        )
        if is_err:
            raise RhwpError(f"renderPageCanvas failed for page {page} of {self.name}")
        return int(count)

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._free_fn(self._engine._store, self._handle, 0)
        except Exception:
            pass
        self._closed = True

    def _check(self):
        if self._closed:
            raise RhwpError("document is closed")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
