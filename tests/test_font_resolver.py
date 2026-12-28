"""Font stack resolution for the PNG pipeline — T-FONT-R-01..10.

rhwp emits ``font-family`` stacks; the PNG path must reduce each to one
installed family (document font first, bundled NanumGothic last) and measure
text with that same font. Unit tests pin the index so they do not depend on
the fonts of the machine running them.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from pyhwpxlib.font_resolver import (
    FontEntry,
    FontResolver,
    _parse_fc_list,
    needs_cjk,
    rewrite_svg_fonts,
    split_font_stack,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_HWPX = PROJECT_ROOT / "samples" / "(양식) 참여확인서.hwpx"

BATANG = FontEntry("HCR Batang", "/fonts/HCRBatang.ttf", 0, korean=True)
MYUNGJO = FontEntry("AppleMyungjo", "/fonts/AppleMyungjo.ttf", 0, korean=True)
ARIAL = FontEntry("Arial", "/fonts/Arial.ttf", 0, korean=False)
NANUM = FontEntry("NanumGothic", "/fonts/NanumGothic-Regular.ttf", 0, korean=True)

INDEX = {
    "hcr batang": BATANG, "함초롬바탕": BATANG,
    "applemyungjo": MYUNGJO,
    "arial": ARIAL,
    "nanumgothic": NANUM, "나눔고딕": NANUM,
}

BATANG_STACK = "함초롬바탕,&apos;Batang&apos;,&apos;바탕&apos;,&apos;AppleMyungjo&apos;,&apos;Noto Serif KR&apos;,serif"


# ── fc-list parsing ────────────────────────────────────────────────


def test_T_FONT_R_01_parse_prefers_regular_face_and_ascii_name():
    listing = "\n".join([
        "Apple SD Gothic Neo,Apple SD 산돌고딕 Neo|Bold,볼드체|/s/AppleSDGothicNeo.ttc|6",
        "Apple SD Gothic Neo,Apple SD 산돌고딕 Neo|Regular,일반체|/s/AppleSDGothicNeo.ttc|0",
        ".Apple SD Gothic NeoI,Apple SD 산돌고딕 Neo|Regular,일반체|/s/AppleSDGothicNeo.ttc|1",
        "Arial|Regular|/s/Arial.ttf|0",
        "한글만있는글꼴|Regular|/s/k.ttf|0",
        "broken line",
    ])
    index = _parse_fc_list(listing, {("/s/AppleSDGothicNeo.ttc", 0)})

    neo = index["apple sd gothic neo"]
    assert (neo.family, neo.index, neo.korean) == ("Apple SD Gothic Neo", 0, True)
    # the localized name reaches the same entry
    assert index["apple sd 산돌고딕 neo"] == neo
    assert index["arial"].korean is False
    # no ASCII name → Cairo could not select it
    assert "한글만있는글꼴" not in index


# ── stack resolution ───────────────────────────────────────────────


def test_T_FONT_R_02_original_font_wins_when_installed():
    r = FontResolver(index=INDEX)
    assert r.resolve(split_font_stack("함초롬바탕,'Batang',serif")) == BATANG


def test_T_FONT_R_03_lookalikes_later_in_the_stack_are_not_used():
    index = {k: v for k, v in INDEX.items() if v is not BATANG}
    r = FontResolver(index=index)
    families = ["함초롬바탕", "Batang", "바탕", "AppleMyungjo", "Noto Serif KR", "serif"]
    # AppleMyungjo is installed but its advances differ from 함초롬바탕's —
    # rhwp's glyph slots would overflow — so the fallback is used instead.
    assert r.resolve(families).family == "NanumGothic"
    # ...while a document that asks for AppleMyungjo itself gets it.
    assert r.resolve(["AppleMyungjo", "serif"]) == MYUNGJO


def test_T_FONT_R_04_fallback_when_nothing_installed():
    r = FontResolver(index=INDEX)
    got = r.resolve(["HY헤드라인M", "Malgun Gothic", "sans-serif"])
    assert (got.family, got.source) == ("NanumGothic", "fallback")


def test_T_FONT_R_05_latin_only_font_skipped_for_korean_text():
    r = FontResolver(index=INDEX)
    assert r.resolve(["Arial", "sans-serif"], need_korean=True).family == "NanumGothic"
    assert r.resolve(["Arial", "sans-serif"], need_korean=False) == ARIAL


def test_T_FONT_R_06_empty_index_uses_bundled_font():
    from pyhwpxlib.vendor import NANUM_GOTHIC_REGULAR
    r = FontResolver(index={})
    got = r.resolve(["함초롬바탕", "serif"])
    assert got.family == "NanumGothic"
    assert got.path == str(NANUM_GOTHIC_REGULAR)


def test_T_FONT_R_07_needs_cjk():
    assert needs_cjk("한글") and needs_cjk("A 가") and needs_cjk("「") and needs_cjk("")
    assert not needs_cjk("Report 2026-12")


# ── SVG rewrite ────────────────────────────────────────────────────


def test_T_FONT_R_08_rewrite_svg_resolves_each_run():
    svg = (
        f'<text x="1" font-family="{BATANG_STACK}" font-size="16">제목</text>'
        '<text x="2" font-family="Arial,&apos;Helvetica&apos;,sans-serif">Report</text>'
        '<text x="3" font-family="Arial,&apos;Helvetica&apos;,sans-serif">보고서</text>'
    )
    out = rewrite_svg_fonts(svg, FontResolver(index=INDEX))
    assert re.findall(r'font-family="([^"]*)"', out) == ["HCR Batang", "Arial", "NanumGothic"]
    # everything but the font-family values is untouched
    assert re.sub(r'font-family="[^"]*"', "", out) == re.sub(r'font-family="[^"]*"', "", svg)


def test_T_FONT_R_11_faux_bold_only_when_family_has_no_bold_face():
    import dataclasses
    light = dataclasses.replace(MYUNGJO, has_bold=False)
    index = {"applemyungjo": light, "nanumgothic": NANUM}
    svg = (
        '<text x="1" font-family="AppleMyungjo,serif" font-size="20" font-weight="bold" fill="#112233">가</text>'
        '<text x="2" font-family="AppleMyungjo,serif" font-size="20" fill="#112233">나</text>'
        '<text x="3" font-family="NanumGothic,sans-serif" font-size="20" font-weight="bold">다</text>'
    )
    out = rewrite_svg_fonts(svg, FontResolver(index=index))
    tags = re.findall(r"<text[^>]*>", out)
    assert 'stroke="#112233" stroke-width="0.600"' in tags[0]
    assert "stroke" not in tags[1]      # not bold
    assert "stroke" not in tags[2]      # family has a real bold face


def test_T_FONT_R_12_parse_records_bold_faces():
    listing = "\n".join([
        "NanumGothic,나눔고딕|Regular|/s/NanumGothic-Regular.ttf|0",
        "NanumGothic,나눔고딕|Bold|/s/NanumGothic-Bold.ttf|0",
        "AppleMyungjo|Regular,일반체|/s/AppleMyungjo.ttf|0",
    ])
    index = _parse_fc_list(listing, set())
    assert index["나눔고딕"].has_bold is True
    assert index["나눔고딕"].path == "/s/NanumGothic-Regular.ttf"
    assert index["applemyungjo"].has_bold is False


# ── measurement uses the resolved font ─────────────────────────────


def test_T_FONT_R_09_measurer_uses_resolver(monkeypatch):
    import pyhwpxlib.rhwp_bridge as rb

    seen = []

    def fake(font_path, size_int, text, is_bold, index=0):
        seen.append((font_path, index))
        return 1.0

    monkeypatch.setattr(rb, "_measure_text_cached", fake)
    ttc = FontEntry("Apple SD Gothic Neo", "/s/AppleSDGothicNeo.ttc", 4, korean=True)
    m = rb._TextMeasurer(resolver=FontResolver(index={"apple sd gothic neo": ttc, **INDEX}))

    m.measure("16px 함초롬바탕, 'Batang', serif", "가나다")
    m.measure("bold 16px 'Apple SD Gothic Neo', sans-serif", "가나다")
    m.measure("16px Arial, sans-serif", "abc")
    m.measure("16px Arial, sans-serif", "가나다")
    assert seen == [
        (BATANG.path, 0),
        (ttc.path, 4),          # face index of a .ttc is passed through
        (ARIAL.path, 0),
        (NANUM.path, 0),        # Latin-only font cannot draw Korean
    ]


# ── end to end: what reaches cairosvg ──────────────────────────────


def _have_render_deps() -> bool:
    try:
        import wasmtime  # noqa: F401
        import cairosvg  # noqa: F401
    except ImportError:
        return False
    return True


@pytest.mark.skipif(not SAMPLE_HWPX.exists(), reason="sample HWPX missing")
@pytest.mark.skipif(not _have_render_deps(), reason="needs [preview] extra + cairosvg")
def test_T_FONT_R_10_png_pipeline_font_families(tmp_path, monkeypatch):
    import cairosvg
    from pyhwpxlib.api import render_to_png
    from pyhwpxlib.font_resolver import system_font_index

    captured = {}
    real = cairosvg.svg2png

    def spy(*args, **kwargs):
        captured["svg"] = kwargs["bytestring"].decode("utf-8")
        return real(*args, **kwargs)

    monkeypatch.setattr(cairosvg, "svg2png", spy)

    def families():
        return set(re.findall(r'font-family="([^"]*)"', captured["svg"]))

    render_to_png(str(SAMPLE_HWPX), str(tmp_path / "a.png"), scale=1.0,
                  register_fonts=False)
    resolved = families()
    installed = {e.family for e in system_font_index().values()} | {"NanumGothic"}
    assert resolved and resolved <= installed
    assert not any("," in f for f in resolved)   # one family each, no stacks

    render_to_png(str(SAMPLE_HWPX), str(tmp_path / "b.png"), scale=1.0,
                  register_fonts=False, force_font=True)
    assert families() == {"NanumGothic"}
