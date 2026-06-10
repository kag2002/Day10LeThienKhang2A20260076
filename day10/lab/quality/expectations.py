"""
Expectation suite đơn giản (không bắt buộc Great Expectations).

Sinh viên có thể thay bằng GE / pydantic / custom — miễn là có halt có kiểm soát.
"""

from __future__ import annotations

import re
import yaml
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
CONTRACT_PATH = ROOT_DIR / "contracts" / "data_contract.yaml"

def _load_allowed_doc_ids() -> set[str]:
    fallback = {"policy_refund_v4", "sla_p1_2026", "it_helpdesk_faq", "hr_leave_policy", "access_control_sop"}
    if not CONTRACT_PATH.is_file():
        return fallback
    try:
        with open(CONTRACT_PATH, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        return set(cfg.get("allowed_doc_ids", fallback))
    except Exception:
        return fallback


@dataclass
class ExpectationResult:
    name: str
    passed: bool
    severity: str  # "warn" | "halt"
    detail: str


def run_expectations(cleaned_rows: List[Dict[str, Any]]) -> Tuple[List[ExpectationResult], bool]:
    """
    Trả về (results, should_halt).

    should_halt = True nếu có bất kỳ expectation severity halt nào fail.
    """
    results: List[ExpectationResult] = []

    # E1: có ít nhất 1 dòng sau clean
    ok = len(cleaned_rows) >= 1
    results.append(
        ExpectationResult(
            "min_one_row",
            ok,
            "halt",
            f"cleaned_rows={len(cleaned_rows)}",
        )
    )

    # E2: không doc_id rỗng
    bad_doc = [r for r in cleaned_rows if not (r.get("doc_id") or "").strip()]
    ok2 = len(bad_doc) == 0
    results.append(
        ExpectationResult(
            "no_empty_doc_id",
            ok2,
            "halt",
            f"empty_doc_id_count={len(bad_doc)}",
        )
    )

    # E3: policy refund không được chứa cửa sổ sai 14 ngày (sau khi đã fix)
    bad_refund = [
        r
        for r in cleaned_rows
        if r.get("doc_id") == "policy_refund_v4"
        and "14 ngày làm việc" in (r.get("chunk_text") or "")
    ]
    ok3 = len(bad_refund) == 0
    results.append(
        ExpectationResult(
            "refund_no_stale_14d_window",
            ok3,
            "halt",
            f"violations={len(bad_refund)}",
        )
    )

    # E4: chunk_text đủ dài
    short = [r for r in cleaned_rows if len((r.get("chunk_text") or "")) < 8]
    ok4 = len(short) == 0
    results.append(
        ExpectationResult(
            "chunk_min_length_8",
            ok4,
            "warn",
            f"short_chunks={len(short)}",
        )
    )

    # E5: effective_date đúng định dạng ISO sau clean (phát hiện parser lỏng)
    iso_bad = [
        r
        for r in cleaned_rows
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", (r.get("effective_date") or "").strip())
    ]
    ok5 = len(iso_bad) == 0
    results.append(
        ExpectationResult(
            "effective_date_iso_yyyy_mm_dd",
            ok5,
            "halt",
            f"non_iso_rows={len(iso_bad)}",
        )
    )

    # E6: không còn marker phép năm cũ 10 ngày trên doc HR (conflict version sau clean)
    bad_hr_annual = [
        r
        for r in cleaned_rows
        if r.get("doc_id") == "hr_leave_policy"
        and "10 ngày phép năm" in (r.get("chunk_text") or "")
    ]
    ok6 = len(bad_hr_annual) == 0
    results.append(
        ExpectationResult(
            "hr_leave_no_stale_10d_annual",
            ok6,
            "halt",
            f"violations={len(bad_hr_annual)}",
        )
    )

    # E7: allowed_doc_ids_only (halt) - Đảm bảo không có doc_id lạ lọt qua
    allowed_ids = _load_allowed_doc_ids()
    bad_docs = [r for r in cleaned_rows if r.get("doc_id") not in allowed_ids]
    ok7 = len(bad_docs) == 0
    results.append(
        ExpectationResult(
            "allowed_doc_ids_only",
            ok7,
            "halt",
            f"violations={len(bad_docs)}",
        )
    )

    # E8: no_corrupted_markers (halt) - Không còn marker lỗi trong cleaned
    bad_markers = [
        r
        for r in cleaned_rows
        if "Nội dung không rõ ràng" in (r.get("chunk_text") or "") or "!!!" in (r.get("chunk_text") or "")
    ]
    ok8 = len(bad_markers) == 0
    results.append(
        ExpectationResult(
            "no_corrupted_markers",
            ok8,
            "halt",
            f"violations={len(bad_markers)}",
        )
    )

    # E9: access_control_sop_no_stale (halt) - Đảm bảo Access Control SOP có ngày hiệu lực chuẩn
    bad_ac_dates = [
        r
        for r in cleaned_rows
        if r.get("doc_id") == "access_control_sop"
        and (r.get("effective_date") or "") < "2026-01-01"
    ]
    ok9 = len(bad_ac_dates) == 0
    results.append(
        ExpectationResult(
            "access_control_sop_no_stale",
            ok9,
            "halt",
            f"violations={len(bad_ac_dates)}",
        )
    )

    # E10: no_repeated_words (warn) - Cảnh báo nếu có từ lặp lại
    bad_repeats = [
        r
        for r in cleaned_rows
        if re.search(r'\b(làm\s+việc\s+)+làm\s+việc\b', r.get("chunk_text") or "", re.IGNORECASE)
    ]
    ok10 = len(bad_repeats) == 0
    results.append(
        ExpectationResult(
            "no_repeated_words",
            ok10,
            "warn",
            f"violations={len(bad_repeats)}",
        )
    )

    halt = any(not r.passed and r.severity == "halt" for r in results)
    return results, halt
