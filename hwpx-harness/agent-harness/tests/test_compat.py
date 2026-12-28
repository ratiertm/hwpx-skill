"""The harness must work on a python-hwpx build without the newest helpers."""

from __future__ import annotations

import pytest
from click.testing import CliRunner

from cli_anything.hwpx.core import compat
from cli_anything.hwpx.core import document as doc_mod
from cli_anything.hwpx.core import text as text_mod
from cli_anything.hwpx.hwpx_cli import cli


class _Without:
    """Proxy that hides some methods of a document, as an older build would."""

    def __init__(self, doc, hidden):
        self._doc = doc
        self._hidden = set(hidden)

    def __getattr__(self, name):
        if name in self._hidden:
            raise AttributeError(name)
        return getattr(self._doc, name)


def _text(doc) -> str:
    return text_mod.extract_text(doc)


def test_code_block_fallback_keeps_every_line():
    doc = doc_mod.new_document()
    old = _Without(doc, ["add_code_block"])
    paras = compat.add_code_block(old, "a = 1\nprint(a)", language="python")
    assert len(paras) == 3
    out = _text(doc)
    assert "[python]" in out and "a = 1" in out and "print(a)" in out


def test_nested_bullet_fallback_indents_by_level():
    doc = doc_mod.new_document()
    old = _Without(doc, ["add_nested_bullet_list"])
    compat.add_nested_bullet_list(old, [(0, "A"), (1, "Sub"), (0, "B")])
    lines = [line for line in _text(doc).splitlines() if line.strip()]
    assert lines == ["● A", "    ○ Sub", "● B"]


def test_nested_numbered_fallback_restarts_sublevel():
    doc = doc_mod.new_document()
    old = _Without(doc, ["add_nested_numbered_list"])
    compat.add_nested_numbered_list(
        old, [(0, "One"), (1, "x"), (1, "y"), (0, "Two"), (1, "z")])
    lines = [line for line in _text(doc).splitlines() if line.strip()]
    assert lines == ["1. One", "    1. x", "    2. y", "2. Two", "    1. z"]


def test_gradient_without_support_is_a_clear_error():
    doc = doc_mod.new_document()
    old = _Without(doc, ["set_cell_gradient"])
    with pytest.raises(RuntimeError, match="set-bgcolor"):
        compat.set_cell_gradient(old, 0, 0, 0, start_color="#FF0000", end_color="#0000FF")


def test_cli_new_then_convert_markdown(tmp_path):
    runner = CliRunner()
    new = tmp_path / "new.hwpx"
    assert runner.invoke(cli, ["document", "new", "-o", str(new)]).exit_code == 0
    assert new.exists()

    src = tmp_path / "in.md"
    src.write_text("# T\n\n- a\n  - nested\n\n1. one\n   1. sub\n\n```python\nprint(1)\n```\n",
                   encoding="utf-8")
    out = tmp_path / "out.hwpx"
    result = runner.invoke(cli, ["convert", str(src), "-o", str(out)])
    assert result.exit_code == 0, result.output
    text = _text(doc_mod.open_document(str(out)))
    assert "nested" in text and "sub" in text and "print(1)" in text
