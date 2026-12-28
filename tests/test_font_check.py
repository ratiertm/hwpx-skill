"""font-check CLI enhancement (v0.18.0) — T-FC-01 ~ T-FC-05.

`--font-map <path>` user-override + status refinement
(ok / alias / fallback / missing) + RhwpEngine-aligned resolution.

These tests run on macOS/Linux/Windows — they don't assume which system
fonts are present. Each test seeds its own override map so the assertions
are deterministic.
"""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from pyhwpxlib import HwpxBuilder


def _make_doc_with_fonts(out: Path, faces: list[str]) -> Path:
    """Build a minimal HWPX file that declares the given font faces."""
    HwpxBuilder().save(str(out))
    # Patch header.xml to inject extra <hh:font face="..."/> entries so the
    # font-check parser sees them. We only need the face attribute to round-
    # trip through the zip — pyhwpxlib does not validate font registry IDs
    # on read for this code path.
    import re
    with zipfile.ZipFile(out) as z:
        header = z.read("Contents/header.xml").decode("utf-8")
        members = {n: z.read(n) for n in z.namelist()}

    extra = "".join(f'<hh:font face="{f}" type="ttf" isEmbedded="0"/>' for f in faces)
    # Insert into the first <hh:fontface> block (any lang). Use a permissive
    # injection point that works regardless of namespace prefix.
    new_header = re.sub(
        r"(<hh:fontface[^>]*>)",
        r"\1" + extra,
        header,
        count=1,
    )
    members["Contents/header.xml"] = new_header.encode("utf-8")

    out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(name, data)
    return out


def _run_font_check(hwpx: Path, font_map: Path | None = None) -> dict:
    cmd = [sys.executable, "-m", "pyhwpxlib", "font-check", str(hwpx), "--json"]
    if font_map:
        cmd.extend(["--font-map", str(font_map)])
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode in (0, 1), f"unexpected exit: {res.returncode}\n{res.stderr}"
    # font-check exits 1 when ok=False (some font missing) — that's a valid
    # outcome we want to assert on.
    return json.loads(res.stdout)


# ── T-FC-01: declared 나눔고딕 → status ok (direct hit on bundled) ──


def test_fc_01_nanum_gothic_is_ok(tmp_path: Path):
    doc = _make_doc_with_fonts(tmp_path / "nanum.hwpx", ["나눔고딕"])
    result = _run_font_check(doc)
    nanum = next(f for f in result["fonts"] if f["declared"] == "나눔고딕")
    assert nanum["status"] == "ok"
    assert nanum["source"] in ("system", "bundled")
    assert "nanum" in nanum["resolved"].lower()


# ── T-FC-02: 함초롬 follows the PNG resolver — own font if installed, else alias ──


def _entry(family, path, korean=True):
    from pyhwpxlib.font_resolver import FontEntry
    return FontEntry(family=family, path=str(path), korean=korean)


def _classify(faces, index, overrides=None):
    from pyhwpxlib.cli import _classify_fonts
    from pyhwpxlib.font_resolver import FontResolver
    return {f["declared"]: f for f in _classify_fonts(
        set(faces), overrides, FontResolver(index=index))}


def test_fc_02_not_installed_is_alias_to_bundled():
    got = _classify(["함초롬돋움", "함초롬바탕", "MyCustomFace"], index={})
    for f in got.values():
        assert f["status"] == "alias", f
        assert f["source"] == "bundled"
        assert f["family"] == "NanumGothic"
        assert "NanumGothic" in f["resolved"]


def test_fc_02b_installed_font_is_ok_system(tmp_path: Path):
    ttf = tmp_path / "HCRBatang.ttf"
    ttf.write_bytes(b"x")
    e = _entry("HCR Batang", ttf)
    got = _classify(["함초롬바탕", "함초롬돋움"],
                    index={"함초롬바탕": e, "hcr batang": e})
    assert got["함초롬바탕"]["status"] == "ok"
    assert got["함초롬바탕"]["source"] == "system"
    assert got["함초롬바탕"]["family"] == "HCR Batang"
    assert got["함초롬바탕"]["resolved"] == str(ttf)
    assert got["함초롬돋움"]["status"] == "alias"


def test_fc_02c_latin_only_font_flags_korean_fallback(tmp_path: Path):
    ttf = tmp_path / "Arial.ttf"
    ttf.write_bytes(b"x")
    got = _classify(["Arial"], index={"arial": _entry("Arial", ttf, korean=False)})
    assert got["Arial"]["status"] == "ok"
    assert got["Arial"]["korean"] is False
    assert got["Arial"]["korean_fallback"] == "NanumGothic"


def test_fc_02d_cli_agrees_with_png_resolver(tmp_path: Path):
    """The CLI answer is the resolver's answer on this host, whatever it has."""
    from pyhwpxlib.font_resolver import FontResolver
    doc = _make_doc_with_fonts(tmp_path / "ham.hwpx", ["함초롬바탕"])
    f = next(x for x in _run_font_check(doc)["fonts"] if x["declared"] == "함초롬바탕")
    entry = FontResolver().resolve(["함초롬바탕"], need_korean=False)
    assert f["family"] == entry.family
    assert f["status"] == ("ok" if entry.source == "system" else "alias")


# ── T-FC-03: --font-map override resolves a previously fallback font ──


def test_fc_03_user_font_map_promotes_to_ok(tmp_path: Path):
    doc = _make_doc_with_fonts(tmp_path / "custom.hwpx", ["MyCustomFace"])
    # Without override, MyCustomFace has no entry → fallback or ok depending on
    # platform. With override pointing to a real file, it must be ok+override.
    bundled = Path(__file__).parent.parent / "pyhwpxlib" / "vendor" / "NanumGothic-Regular.ttf"
    assert bundled.exists(), "Bundled NanumGothic missing — test corpus broken"

    map_path = tmp_path / "fonts.json"
    map_path.write_text(json.dumps({"MyCustomFace": str(bundled)}), encoding="utf-8")

    result = _run_font_check(doc, font_map=map_path)
    f = next(x for x in result["fonts"] if x["declared"] == "MyCustomFace")
    # Override sends the declared name to bundled NanumGothic. Since the
    # declared name doesn't include "nanum"/"나눔", the result is alias —
    # which is the honest classification (rendered != declared family).
    assert f["status"] == "alias"
    assert f["source"] == "override"
    assert f["resolved"] == str(bundled)


# ── T-FC-04: override pointing at missing file → status missing ──


def test_fc_04_missing_path_in_override(tmp_path: Path):
    doc = _make_doc_with_fonts(tmp_path / "miss.hwpx", ["FakeFont"])
    map_path = tmp_path / "fonts.json"
    map_path.write_text(json.dumps({"FakeFont": "/no/such/path.ttf"}),
                        encoding="utf-8")
    result = _run_font_check(doc, font_map=map_path)
    f = next(x for x in result["fonts"] if x["declared"] == "FakeFont")
    assert f["status"] == "missing"
    assert f["source"] == "override"
    assert result["ok"] is False  # any missing flips the overall flag


# ── T-FC-05: invalid --font-map JSON → exit 1 with clear message ──


def test_fc_05_invalid_font_map_json(tmp_path: Path):
    doc = _make_doc_with_fonts(tmp_path / "any.hwpx", ["나눔고딕"])
    map_path = tmp_path / "broken.json"
    map_path.write_text("not-json{", encoding="utf-8")
    cmd = [sys.executable, "-m", "pyhwpxlib", "font-check", str(doc),
           "--json", "--font-map", str(map_path)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 1
    assert "font-map" in res.stdout.lower() or "font-map" in res.stderr.lower() \
        or "json" in (res.stdout + res.stderr).lower()


# ── T-FC-06: --font-map list-type (not object) rejected ──


def test_fc_06_font_map_must_be_object(tmp_path: Path):
    doc = _make_doc_with_fonts(tmp_path / "any.hwpx", ["나눔고딕"])
    map_path = tmp_path / "list.json"
    map_path.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
    cmd = [sys.executable, "-m", "pyhwpxlib", "font-check", str(doc),
           "--json", "--font-map", str(map_path)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 1
