# Data contract — Lab Day 10

Tài liệu này đặc tả Data Contract cho tập dữ liệu tri thức của CS + IT Helpdesk Agent. Toàn bộ các quy tắc whitelist và versioning được đồng bộ trực tiếp với [data_contract.yaml](file:///c:/Users/Admin/Documents/VinUni/CodeLab/Day10/day10/lab/contracts/data_contract.yaml).

---

## 1. Nguồn dữ liệu (Source Map)

| Nguồn | Phương thức Ingest | Failure Mode chính | Metric / Alert |
|-------|-------------------|-------------------|----------------|
| **policy_refund_v4** | Export batch CSV từ CS CRM | - Chứa nội dung hoàn tiền cũ (14 ngày làm việc)<br>- Thiếu ngày hiệu lực | - `quarantine_records` tăng<br>- `refund_no_stale_14d_window` fail |
| **sla_p1_2026** | Export batch CSV từ IT Support | - Nội dung xuất bị lỗi unicode hoặc bị lặp từ ("làm việc")<br>- Chứa marker lỗi hệ thống | - `no_corrupted_markers` fail<br>- `no_repeated_words` warning |
| **hr_leave_policy** | Sync PDF từ hệ thống HR Portal | - Xung đột phiên bản chính sách nghỉ phép 2025 vs 2026 (10 vs 12 ngày phép) | - `hr_leave_no_stale_10d_annual` fail |
| **access_control_sop** | Export SOP từ IT Security | - Doc ID chưa đăng ký trong allowlist dẫn đến mất dữ liệu | - `allowed_doc_ids_only` fail |

---

## 2. Schema Cleaned

Các cột dữ liệu bắt buộc sau khi đi qua bước Transform & Validate:

| Cột | Kiểu | Bắt buộc | Ghi chú |
|-----|------|----------|---------|
| **chunk_id** | string | Có | Định danh duy nhất và ổn định, dạng `{doc_id}_{seq}_{hash}` |
| **doc_id** | string | Có | Tên logic tài liệu nguồn (ví dụ: `access_control_sop`) |
| **chunk_text** | string | Có | Nội dung text đã chuẩn hóa, độ dài tối thiểu 8 ký tự, bảng mã NFC |
| **effective_date** | date | Có | Ngày hiệu lực của tài liệu, định dạng ISO `YYYY-MM-DD` |
| **exported_at** | datetime | Có | Thời gian trích xuất dữ liệu, định dạng ISO |

---

## 3. Quy tắc Quarantine vs Drop

*   **Quarantine (Cách ly):** 
    *   Áp dụng cho các bản ghi lỗi cấu trúc hoặc stale dữ liệu nhưng thuộc về các nguồn tài liệu hợp lệ (ví dụ: thiếu ngày hiệu lực, ngày hiệu lực quá cũ, text chứa marker lỗi `"Nội dung không rõ ràng"`, hay phiên bản nghỉ phép năm cũ).
    *   Bản ghi bị flag sẽ được đẩy vào file `artifacts/quarantine/quarantine_<run_id>.csv` kèm cột `reason` để phân tích và khắc phục lỗi từ phía hệ thống nguồn.
*   **Silent Drop (Bỏ qua không lưu):**
    *   Áp dụng cho các dòng dữ liệu hoàn toàn vô nghĩa, không có doc_id hoặc doc_id hoàn toàn lạ không thuộc allowed list, hoặc các dòng trắng hoàn toàn. Những dữ liệu này không cần lưu vết để sửa đổi.

---

## 4. Phiên bản & Canonical

*   **Canonical Source của Chính sách hoàn tiền:**
    *   File nguồn gốc: `data/docs/policy_refund_v4.txt`
    *   Phiên bản hợp lệ: v4.
    *   Quy định cửa sổ hoàn tiền: **7 ngày làm việc** (mọi bản ghi CRM cũ đề cập 14 ngày làm việc đều được sửa đổi tự động sang 7 ngày hoặc bị cách ly nếu không thể xử lý).
*   **Canonical Source của Chính sách nhân sự (HR Leave):**
    *   File nguồn gốc: `data/docs/hr_leave_policy.txt`
    *   Phiên bản hợp lệ: 2026 (hiệu lực từ `2026-01-01`).
    *   Quy định ngày phép năm cho nhân viên < 3 năm kinh nghiệm: **12 ngày** (bất kỳ bản ghi nào chứa "10 ngày phép năm" của bản HR 2025 đều bị loại bỏ triệt để).
