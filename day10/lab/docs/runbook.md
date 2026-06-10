# Runbook — Sửa chữa sự cố dữ liệu CS + IT Helpdesk

Runbook này hướng dẫn vận hành viên chẩn đoán và khắc phục sự cố dữ liệu khi RAG Agent trả lời sai thông tin chính sách hoàn tiền hoặc chính sách nhân sự.

---

## Symptom (Triệu chứng)

-   **Triệu chứng trên UI/Agent:** Người dùng phàn nàn Agent trả lời sai nghiệp vụ (ví dụ: trả lời cửa sổ hoàn tiền là "14 ngày làm việc" thay vì "7 ngày làm việc", hoặc trả lời số ngày phép năm của nhân viên mới là "10 ngày" thay vì "12 ngày").
-   **Triệu chứng trong Retrieval Logs:** Citation / trích dẫn trả về doc cũ hoặc text chunk chứa các từ khóa stale/forbidden.

---

## Detection (Phát hiện)

Sự cố được phát hiện qua các kênh giám sát sau:
1.  **Alerting Channel:** Alert tự động gửi tin nhắn đến kênh Slack `#incident-alerts` khi pipeline ETL chạy định kỳ bị lỗi (Halt).
2.  **Validation Failures:** Log của pipeline xuất hiện lỗi dạng:
    `expectation[refund_no_stale_14d_window] FAIL (halt)` hoặc `expectation[hr_leave_no_stale_10d_annual] FAIL`.
3.  **Freshness SLA Breached:** Monitor cảnh báo `freshness_check=FAIL` khi dữ liệu nạp cuối cùng có tuổi lớn hơn `FRESHNESS_SLA_HOURS`.

---

## Diagnosis (Chẩn đoán)

Khi phát hiện sự cố, thực hiện các bước sau để tìm nguyên nhân gốc rễ (Root Cause):

| Bước | Việc làm | Kết quả mong đợi / Dấu hiệu lỗi |
|------|----------|------------------|
| **1** | Kiểm tra file manifest gần nhất tại `artifacts/manifests/manifest_*.json` | Kiểm tra thời gian `latest_exported_at` để biết dữ liệu từ nguồn export có bị trễ (SLA breach) hay không. |
| **2** | Mở file quarantine mới nhất tại `artifacts/quarantine/quarantine_*.csv` | Đọc cột `reason` để biết tại sao bản ghi bị loại (ví dụ: `stale_hr_policy_text`, `corrupted_export_marker`). Dữ liệu bẩn gia tăng là dấu hiệu hệ thống export nguồn bị lỗi format. |
| **3** | Chạy kiểm tra nhanh chất lượng retrieval bằng script | Chạy lệnh: `python eval_retrieval.py --out artifacts/eval/eval_diag.csv` và kiểm tra xem cột `hits_forbidden` có ghi nhận "yes" hay không. |

---

## Mitigation (Khắc phục tạm thời)

1.  **Trường hợp dữ liệu bẩn / sai sót ở hệ thống xuất bản nguồn:**
    *   Yêu cầu đội SME / Ingestion Owner xuất bản lại file dữ liệu sạch mới nhất.
    *   Đặt file CSV sạch vào `data/raw/policy_export_dirty.csv` và chạy lại pipeline chuẩn:
        `$env:PYTHONIOENCODING="utf-8"; python etl_pipeline.py run`
2.  **Trường hợp khẩn cấp (P1 Incident) - Rollback dữ liệu:**
    *   Nếu dữ liệu nguồn mới bị lỗi nặng gây halt pipeline mà cần phục hồi gấp trạng thái phục vụ của Agent:
        *   Rerun pipeline bằng cách trỏ tới file backup sạch gần nhất:
            `python etl_pipeline.py run --raw artifacts/cleaned/cleaned_backup_safe.csv`
3.  **Trường hợp Freshness SLA bị sai số do múi giờ hoặc dữ liệu mock:**
    *   Có thể tạm thời nới rộng ngưỡng kiểm tra freshness SLA thông qua biến môi trường:
        `$env:FRESHNESS_SLA_HOURS="48"`

---

## Prevention (Phòng ngừa)

-   **Data Quality as Code:** Luôn viết sẵn Expectations kiểm tra schema và nội dung nhạy cảm cho mọi nguồn tài liệu mới được whitelisted.
-   **CI/CD Integration:** Tích hợp script `instructor_quick_check.py` vào build pipeline để tự động ngăn chặn deploy dữ liệu lỗi lên production.
-   **Đăng ký Data Contract:** Mọi thay đổi về schema tài liệu phải được khai báo trước tại [data_contract.yaml](file:///c:/Users/Admin/Documents/VinUni/CodeLab/Day10/day10/lab/contracts/data_contract.yaml) để tránh tình trạng quarantine hàng loạt.
