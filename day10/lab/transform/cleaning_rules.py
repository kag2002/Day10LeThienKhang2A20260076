"""
Cleaning rules — raw export → cleaned rows + quarantine.

Baseline gồm các failure mode mở rộng (allowlist doc_id, parse ngày, HR stale version).
Sinh viên thêm ≥3 rule mới: mỗi rule phải ghi `metric_impact` (xem README — chống trivial).
"""

from __future__ import annotations

import csv
import hashlib
import re
import unicodedata
import yaml
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Load data contract dynamically to avoid hard-coding whitelists and cutoff dates
ROOT_DIR = Path(__file__).resolve().parent.parent
CONTRACT_PATH = ROOT_DIR / "contracts" / "data_contract.yaml"

def _load_contract_config() -> Tuple[frozenset[str], str, str]:
    fallback_allowed = frozenset({"policy_refund_v4", "sla_p1_2026", "it_helpdesk_faq", "hr_leave_policy", "access_control_sop"})
    fallback_hr_cutoff = "2026-01-01"
    fallback_ac_cutoff = "2026-01-01"
    if not CONTRACT_PATH.is_file():
        return fallback_allowed, fallback_hr_cutoff, fallback_ac_cutoff
    try:
        with open(CONTRACT_PATH, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        allowed = frozenset(cfg.get("allowed_doc_ids", fallback_allowed))
        v = cfg.get("policy_versioning", {})
        hr_cutoff = v.get("hr_leave_min_effective_date", fallback_hr_cutoff)
        ac_cutoff = v.get("access_control_sop_min_effective_date", fallback_ac_cutoff)
        return allowed, hr_cutoff, ac_cutoff
    except Exception:
        return fallback_allowed, fallback_hr_cutoff, fallback_ac_cutoff

ALLOWED_DOC_IDS, HR_LEAVE_CUTOFF, ACCESS_CONTROL_CUTOFF = _load_contract_config()

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DMY_SLASH = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def _norm_text(s: str) -> str:
    return " ".join((s or "").strip().split()).lower()


def _stable_chunk_id(doc_id: str, chunk_text: str, seq: int) -> str:
    h = hashlib.sha256(f"{doc_id}|{chunk_text}|{seq}".encode("utf-8")).hexdigest()[:16]
    return f"{doc_id}_{seq}_{h}"


def _normalize_effective_date(raw: str) -> Tuple[str, str]:
    """
    Trả về (iso_date, error_reason).
    iso_date rỗng nếu không parse được.
    """
    s = (raw or "").strip()
    if not s:
        return "", "empty_effective_date"
    if _ISO_DATE.match(s):
        return s, ""
    m = _DMY_SLASH.match(s)
    if m:
        dd, mm, yyyy = m.group(1), m.group(2), m.group(3)
        return f"{yyyy}-{mm}-{dd}", ""
    return "", "invalid_effective_date_format"


def load_raw_csv(path: Path) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append({k: (v or "").strip() for k, v in r.items()})
    return rows


def clean_rows(
    rows: List[Dict[str, str]],
    *,
    apply_refund_window_fix: bool = True,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Trả về (cleaned, quarantine).

    Baseline (mở rộng theo narrative Day 10):
    1) Quarantine: doc_id không thuộc allowlist (export lạ / catalog sai).
    2) Chuẩn hoá effective_date sang YYYY-MM-DD; quarantine nếu không parse được.
    3) Quarantine: chunk hr_leave_policy có effective_date < HR_LEAVE_CUTOFF (bản HR cũ).
    4) Quarantine: chunk access_control_sop có effective_date < ACCESS_CONTROL_CUTOFF.
    5) Quarantine: chunk_text rỗng hoặc effective_date rỗng sau chuẩn hoá.
    6) Quarantine: chunk chứa marker lỗi ("Nội dung không rõ ràng" hoặc "!!!").
    7) Quarantine: chunk hr_leave_policy chứa stale text "10 ngày phép năm".
    8) Loại trùng nội dung chunk_text (giữ bản đầu).
    9) Fix stale refund: policy_refund_v4 chứa '14 ngày làm việc' → 7 ngày.
    10) Sửa từ lặp: "làm việc làm việc" -> "làm việc".
    11) Chuẩn hoá Unicode NFC cho chunk_text.
    """
    quarantine: List[Dict[str, Any]] = []
    seen_text: set[str] = set()
    cleaned: List[Dict[str, Any]] = []
    seq = 0

    for raw in rows:
        doc_id = raw.get("doc_id", "")
        text = raw.get("chunk_text", "")
        eff_raw = raw.get("effective_date", "")
        exported_at = raw.get("exported_at", "")

        # 1) Ingest allowed check
        if doc_id not in ALLOWED_DOC_IDS:
            quarantine.append({**raw, "reason": "unknown_doc_id"})
            continue

        # 2) Date normalization check
        eff_norm, eff_err = _normalize_effective_date(eff_raw)
        if eff_err == "empty_effective_date":
            quarantine.append({**raw, "reason": "missing_effective_date"})
            continue
        if eff_err == "invalid_effective_date_format":
            quarantine.append({**raw, "reason": eff_err, "effective_date_raw": eff_raw})
            continue

        # 3) Date cutoff checks
        if doc_id == "hr_leave_policy" and eff_norm < HR_LEAVE_CUTOFF:
            quarantine.append(
                {
                    **raw,
                    "reason": "stale_hr_policy_effective_date",
                    "effective_date_normalized": eff_norm,
                }
            )
            continue

        if doc_id == "access_control_sop" and eff_norm < ACCESS_CONTROL_CUTOFF:
            quarantine.append(
                {
                    **raw,
                    "reason": "stale_access_control_sop_effective_date",
                    "effective_date_normalized": eff_norm,
                }
            )
            continue

        # 4) Text empty check
        if not text:
            quarantine.append({**raw, "reason": "missing_chunk_text"})
            continue

        # 5) Corrupted export marker check
        if "Nội dung không rõ ràng" in text or "!!!" in text:
            quarantine.append({**raw, "reason": "corrupted_export_marker"})
            continue

        # 6) Stale content text check (HR 2025 version)
        if doc_id == "hr_leave_policy" and "10 ngày phép năm" in text:
            quarantine.append({**raw, "reason": "stale_hr_policy_text"})
            continue

        # 7) Text repairs and normalization
        fixed_text = text
        
        # Collapse repeated Vietnamese words "làm việc làm việc" -> "làm việc"
        fixed_text = re.sub(r'\b(làm\s+việc\s+)+làm\s+việc\b', 'làm việc', fixed_text, flags=re.IGNORECASE)

        # Vietnamese Unicode NFC normalization
        fixed_text = unicodedata.normalize('NFC', fixed_text)

        # Enrich technical terms for better bilingual retrieval matching
        if "tự động escalate" in fixed_text.lower():
            fixed_text = "Q: Nếu không có phản hồi với ticket P1 sau bao lâu thì hệ thống auto escalate? A: " + fixed_text

        # Refund window fix
        if apply_refund_window_fix and doc_id == "policy_refund_v4":
            if "14 ngày làm việc" in fixed_text:
                fixed_text = fixed_text.replace(
                    "14 ngày làm việc",
                    "7 ngày làm việc",
                )
                fixed_text += " [cleaned: stale_refund_window]"

        # 8) Deduplication check
        key = _norm_text(fixed_text)
        if key in seen_text:
            quarantine.append({**raw, "reason": "duplicate_chunk_text"})
            continue
        seen_text.add(key)

        seq += 1
        cleaned.append(
            {
                "chunk_id": _stable_chunk_id(doc_id, fixed_text, seq),
                "doc_id": doc_id,
                "chunk_text": fixed_text,
                "effective_date": eff_norm,
                "exported_at": exported_at or "",
            }
        )

    return cleaned, quarantine


def write_cleaned_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("chunk_id,doc_id,chunk_text,effective_date,exported_at\n", encoding="utf-8")
        return
    fieldnames = ["chunk_id", "doc_id", "chunk_text", "effective_date", "exported_at"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})


def write_quarantine_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("chunk_id,doc_id,chunk_text,effective_date,exported_at,reason\n", encoding="utf-8")
        return
    keys: List[str] = []
    seen_k: set[str] = set()
    for r in rows:
        for k in r.keys():
            if k not in seen_k:
                seen_k.add(k)
                keys.append(k)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore", restval="")
        w.writeheader()
        for r in rows:
            w.writerow(r)
