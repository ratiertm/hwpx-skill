"""Fallbacks for HwpxDocument methods that the public python-hwpx fork lacks.

The harness was written against a local build of the ``ratiertm/python-hwpx``
fork. The published fork has no ``add_code_block``, ``add_nested_bullet_list``,
``add_nested_numbered_list`` or ``set_cell_gradient``. Each helper here calls
the native method when the installed library has it, and otherwise builds a
plain equivalent from methods the published fork does have.
"""

from __future__ import annotations

_INDENT = "    "


def _has(doc, name: str) -> bool:
    try:
        return callable(getattr(doc, name))
    except Exception:
        return False


def add_code_block(doc, code: str, *, language: str | None = None,
                   font: str = "D2Coding", font_size: int | None = None,
                   bg_color: str | None = None, text_color: str | None = None,
                   border_color: str | None = None) -> list:
    """Add a code block: one monospace paragraph per line."""
    if _has(doc, "add_code_block"):
        kwargs = {"language": language, "font": font}
        for key, value in (("font_size", font_size), ("bg_color", bg_color),
                           ("text_color", text_color), ("border_color", border_color)):
            if value is not None:
                kwargs[key] = value
        return doc.add_code_block(code, **kwargs)

    style: dict = {"font_hangul": font, "font_latin": font}
    if font_size is not None:
        style["height"] = font_size
    if text_color is not None:
        style["text_color"] = text_color
    if bg_color is not None:
        style["shade_color"] = bg_color
    char_pr = doc.ensure_run_style(**style)
    lines = code.split("\n")
    if language:
        lines = [f"[{language}]"] + lines
    return [doc.add_paragraph(line, char_pr_id_ref=char_pr) for line in lines]


def add_nested_bullet_list(doc, items: list[tuple[int, str]], *,
                           bullet_chars: list[str] | tuple[str, ...] | None = None) -> list:
    """Add a nested bullet list. Without native support, nesting is shown by indent."""
    if _has(doc, "add_nested_bullet_list"):
        if bullet_chars is not None:
            return doc.add_nested_bullet_list(items, bullet_chars=bullet_chars)
        return doc.add_nested_bullet_list(items)

    chars = list(bullet_chars) if bullet_chars else ["●", "○", "■"]
    paragraphs = []
    for level, text in items:
        char = chars[min(level, len(chars) - 1)]
        paragraphs.append(doc.add_paragraph(f"{_INDENT * level}{char} {text}"))
    return paragraphs


def add_nested_numbered_list(doc, items: list[tuple[int, str]]) -> list:
    """Add a nested numbered list. Without native support, numbers are written as text."""
    if _has(doc, "add_nested_numbered_list"):
        return doc.add_nested_numbered_list(items)

    counters: dict[int, int] = {}
    paragraphs = []
    for level, text in items:
        counters[level] = counters.get(level, 0) + 1
        for deeper in [k for k in counters if k > level]:
            del counters[deeper]
        paragraphs.append(doc.add_paragraph(f"{_INDENT * level}{counters[level]}. {text}"))
    return paragraphs


def set_cell_gradient(doc, table_index: int, row: int, col: int, **kwargs) -> None:
    """Set a gradient fill on a table cell, where the installed library supports it."""
    if not _has(doc, "set_cell_gradient"):
        raise RuntimeError(
            "This python-hwpx build has no gradient fill for table cells. "
            "Use 'table set-bgcolor' for a solid color instead."
        )
    doc.set_cell_gradient(table_index, row, col, **kwargs)
