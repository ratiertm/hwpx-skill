# -*- coding: utf-8 -*-
"""자간 자동조정 (letter-spacing autofit) — 줄 끝 단어 분할을 자간으로 없앤다.

    from pyhwpxlib.autofit import autofit_spacing
    report = autofit_spacing("in.hwpx", "out.hwpx")
    print(report.summary())

한컴오피스 없이 동작한다. 글자 폭·줄 나눔 모델은 kordoc(MIT)에서 옮겼다
(``metrics.py`` / ``wrap.py`` / ``LICENSE.kordoc``).

한계: 조판 모델은 한컴을 근사한다(저장본 줄 나눔 재현율 글자 단위 문단 약 77%, 어절 단위
약 95%). 그래서 모델이 원본 줄 나눔을 재현하는 문단만 기본으로 고친다 — 결과는 한컴에서
확인해야 한다.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import asdict, dataclass, field
from typing import List, Optional

try:
    from lxml import etree
except ImportError as e:  # pragma: no cover
    raise ImportError(
        "자간 자동조정에는 lxml 이 필요합니다: pip install 'pyhwpxlib[lxml]'"
    ) from e

from .apply import CharPrPool, rewrite_paragraph
from .engine import ParaPlan, find_splits, plan_paragraph, predict_lines
from .geometry import SectionGeometry, area_width, line_avail
from .para import HP, build_para_model
from .styles import load_styles

__all__ = ["autofit_spacing", "detect_word_splits", "AutofitReport", "ParaResult"]

_SECTION_RE = re.compile(r"^Contents/section\d+\.xml$", re.IGNORECASE)


@dataclass
class ParaResult:
    section: str
    status: str                 # fixed | unverified | manual | unsupported
    splits: List[str]           # 잘린 단어 "앞|뒤"
    text: str                   # 문단 앞부분
    max_delta: int = 0          # 적용(또는 필요)한 최대 자간 증감(%)
    reason: str = ""
    applied: bool = False
    verified_by: str = ""       # model = 조판 모델로 검증, anchor = 저장된 줄 기준 검증


@dataclass
class AutofitReport:
    input: str
    output: Optional[str]
    paragraphs: List[ParaResult] = field(default_factory=list)
    no_lineseg_paragraphs: int = 0      # 줄 정보가 없어 판단하지 못한 문단

    def _count(self, status: str) -> int:
        return sum(1 for p in self.paragraphs if p.status == status)

    @property
    def splits_found(self) -> int:
        return sum(len(p.splits) for p in self.paragraphs)

    @property
    def splits_fixed(self) -> int:
        return sum(len(p.splits) for p in self.paragraphs if p.applied)

    @property
    def manual_fix_needed(self) -> List[ParaResult]:
        return [p for p in self.paragraphs if not p.applied]

    def to_dict(self) -> dict:
        return {
            "input": self.input,
            "output": self.output,
            "splits_found": self.splits_found,
            "splits_fixed": self.splits_fixed,
            "fixed": self._count("fixed"),
            "fixed_by_model": sum(1 for p in self.paragraphs if p.verified_by == "model"),
            "fixed_by_anchor": sum(1 for p in self.paragraphs if p.verified_by == "anchor"),
            "fixed_by_prediction": sum(1 for p in self.paragraphs if p.verified_by == "predicted"),
            "unverified": self._count("unverified"),
            "manual": self._count("manual"),
            "unsupported": self._count("unsupported"),
            "no_lineseg_paragraphs": self.no_lineseg_paragraphs,
            "paragraphs": [asdict(p) for p in self.paragraphs],
        }

    def summary(self) -> str:
        lines = [
            f"단어 분할 {self.splits_found}건 중 {self.splits_fixed}건 조정"
            f" (문단: 조정 {sum(1 for p in self.paragraphs if p.applied)}"
            f" / 미조정 {len(self.manual_fix_needed)})",
        ]
        kinds = [(k, sum(1 for p in self.paragraphs if p.applied and p.verified_by == v))
                 for k, v in (("모델 검증", "model"), ("기준선 검증", "anchor"), ("줄 예측", "predicted"))]
        kinds = [f"{k} {n}" for k, n in kinds if n]
        if kinds:
            lines.append("  조정 근거 — " + ", ".join(kinds) + " (문단)")
        for label, status in (("검증 불가", "unverified"), ("자간 한도 초과", "manual"),
                              ("미지원 문단", "unsupported")):
            n = sum(1 for p in self.paragraphs if p.status == status and not p.applied)
            if n:
                lines.append(f"  미조정 — {label}: {n}문단")
        if self.no_lineseg_paragraphs:
            lines.append(f"  줄 정보(lineseg) 없는 문단 {self.no_lineseg_paragraphs}개는 판단하지 못함")
        return "\n".join(lines)


def _iter_plans(root, styles, max_percent, report: AutofitReport, section: str, predict: bool):
    sec = None
    for p in root.iter(f"{HP}p"):
        model = build_para_model(p, styles)
        predicted = False
        if not model.line_pos or (model.line_widths and model.line_widths[0] == 0):
            # 줄 정보가 없다 — 가용 폭을 계산해 조판 모델로 줄 나눔을 예측한다
            if predict:
                if sec is None:
                    sec = SectionGeometry(root)
                area = area_width(p, sec)
                if area is not None:
                    model.line_pos, model.line_widths = [], []
                    predicted = predict_lines(model, styles, line_avail(area, model.geom))
            if not predicted:
                if len(model.chars) > 40:
                    report.no_lineseg_paragraphs += 1
                continue
        plan = plan_paragraph(model, styles, max_percent)
        if plan is None:
            continue
        if predicted and plan.verified_by:
            plan.verified_by = "predicted"
        yield p, model, plan


def detect_word_splits(path: str) -> AutofitReport:
    """줄 끝 단어 분할만 찾아 보고한다 (파일을 바꾸지 않는다)."""
    return autofit_spacing(path, None, dry_run=True)   # 줄 정보가 없으면 예측한 줄 기준


def autofit_spacing(
    input_path: str,
    output_path: Optional[str] = None,
    *,
    max_percent: int = 15,
    allow_unverified: bool = False,
    dry_run: bool = False,
    predict_lines: bool = True,
) -> AutofitReport:
    """줄 끝에서 단어가 잘린 문단의 자간을 조정해 단어 분할을 없앤다.

    Parameters
    ----------
    input_path : HWPX 경로 (.hwp 는 먼저 hwp2hwpx 로 변환).
    output_path : 저장 경로. None 이면 ``dry_run`` 으로 동작.
    max_percent : 글자당 자간 증감 한도(%). 넘어야 하는 문단은 건드리지 않고 보고.
    allow_unverified : 조판 모델이 원본 줄 나눔을 재현하지 못한 문단(검증 불가)도 적용.
    dry_run : 계획만 세우고 저장하지 않는다.
    predict_lines : 줄 정보(lineseg)가 없는 문단은 쪽·문단·표 칸 폭에서 가용 폭을 계산해
        조판 모델로 줄 나눔을 예측한 뒤 조정한다(한 단 본문과 표 칸의 글자만 있는 문단).
        결과의 ``verified_by`` 가 "predicted" — 한컴이 저장한 줄이 없어 모델 예측에만 기댄다.
    """
    from pyhwpxlib.package_ops import ZipArchive, read_zip_archive, write_zip_archive

    if output_path is None:
        dry_run = True
    if not zipfile.is_zipfile(input_path):
        raise ValueError(
            "HWPX(zip) 파일이 아닙니다. .hwp 는 먼저 pyhwpxlib.hwp2hwpx.convert() 로 변환하세요."
        )
    archive = read_zip_archive(input_path)
    files = dict(archive.files)
    report = AutofitReport(input=input_path, output=None if dry_run else output_path)
    header_name = next((n for n in files if n.lower().endswith("header.xml")), None)
    if header_name is None:
        raise ValueError("header.xml 이 없는 파일입니다")
    version_xml = files.get("version.xml")
    styles = load_styles(files[header_name], version_xml.decode("utf-8", "replace") if version_xml else None)

    header_raw = files[header_name]
    header_root = etree.fromstring(header_raw)
    pool = CharPrPool(header_root)

    for name in sorted(n for n in files if _SECTION_RE.match(n)):
        raw = files[name]
        root = etree.fromstring(raw)
        changed = False
        for p, model, plan in _iter_plans(root, styles, max_percent, report, name, predict_lines):
            apply = plan.status == "fixed" or (plan.status == "unverified" and allow_unverified)
            report.paragraphs.append(ParaResult(
                section=name, status=plan.status, splits=plan.splits,
                text=model.text[:40].replace("\n", " "), max_delta=plan.max_delta,
                reason=plan.reason, applied=apply and not dry_run,
                verified_by=plan.verified_by,
            ))
            if apply and not dry_run:
                rewrite_paragraph(p, model, plan.new_starts, plan.deltas, pool)
                changed = True
        if changed:
            files[name] = _serialize(raw, root)

    if dry_run:
        return report
    if pool.changed:
        files[header_name] = _serialize(header_raw, header_root)
    write_zip_archive(output_path, ZipArchive(infos=archive.infos, files=files))
    return report


def _serialize(original: bytes, root) -> bytes:
    """원본의 XML 선언을 그대로 두고 루트만 다시 쓴다 (lxml 왕복은 바이트 보존)."""
    head = b""
    if original.lstrip().startswith(b"<?xml"):
        end = original.find(b"?>")
        nxt = original.find(b"<", end + 2) if end >= 0 else -1
        if nxt >= 0:
            head = original[:nxt]
    return head + etree.tostring(root, encoding="unicode").encode("utf-8")
