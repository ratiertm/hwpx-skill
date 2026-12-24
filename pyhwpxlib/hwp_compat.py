# -*- coding: utf-8 -*-
"""HWP 5.x(OLE2) 입력을 읽기 경로에서 투명하게 받기 위한 도우미.

extract_text/extract_markdown/extract_html/HwpxDocument.open/
convert_hwpx_to_html이 HWP 파일을 받으면 hwp2hwpx로 임시 HWPX를 만들어
같은 파서를 태운다. 판별은 확장자가 아니라 매직 바이트로 한다.
olefile 미설치 시 ImportError가 그대로 전파된다 (pip install pyhwpxlib[hwp]).
"""
from __future__ import annotations

import os
import tempfile

_OLE_MAGIC = b"\xd0\xcf\x11\xe0"


def is_hwp(filepath: str) -> bool:
    """HWP 5.x(OLE2 Compound File)인지 매직 바이트로 판별."""
    try:
        with open(filepath, "rb") as fh:
            return fh.read(4) == _OLE_MAGIC
    except OSError:
        return False


def ensure_hwpx(filepath: str) -> tuple[str, bool]:
    """HWP면 임시 HWPX로 변환해 (경로, 임시파일여부)를 돌려준다.

    임시파일여부가 True면 호출자가 사용 후 os.unlink 해야 한다.
    """
    if not is_hwp(filepath):
        return filepath, False
    from pyhwpxlib.hwp2hwpx import convert as _hwp2hwpx

    fd, tmp = tempfile.mkstemp(suffix=".hwpx", prefix="pyhwpxlib_hwp_")
    os.close(fd)
    try:
        _hwp2hwpx(filepath, tmp)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return tmp, True
