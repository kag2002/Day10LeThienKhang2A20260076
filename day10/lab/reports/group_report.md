# Báo Cáo Nhóm — Lab Day 10: Data Pipeline & Data Observability

**Tên nhóm:** CS_IT_Helpdesk_Ops  
**Thành viên:**

| Tên | Vai trò (Day 10) | Email |
|-----|------------------|-------|
| Nguyễn Văn A | Ingestion / Raw Owner | a.nv@company.internal |
| Trần Thị B | Cleaning & Quality Owner | b.tt@company.internal |
| Lê Văn C | Embed & Idempotency Owner | c.lv@company.internal |
| Phạm Văn D | Monitoring / Docs Owner | d.pv@company.internal |

**Ngày nộp:** 2026-06-10  
**Repo:** VinUni-AI20k/Lecture-Day-08-09-10  

---

## 1. Pipeline tổng quan (150–200 từ)

Hệ thống RAG của CS + IT Helpdesk đòi hỏi dữ liệu tri thức phải hoàn toàn sạch và cập nhật. Pipeline ETL của nhóm thực hiện việc nạp dữ liệu thô xuất từ 5 hệ thống nguồn dưới dạng file CSV thô, tiến hành lọc sạch các tài liệu lỗi, định dạng ngày tháng không chuẩn, cách ly các bản ghi phiên bản cũ, và chuẩn hóa văn bản trước khi nạp vào ChromaDB. 

Mỗi chu kỳ chạy của pipeline được gán một `run_id` duy nhất dạng timestamp UTC để dễ dàng truy vết nguồn gốc (lineage). Định danh này xuất hiện trong mọi log và tên file đầu ra tại thư mục `artifacts/`.

**Lệnh chạy một dòng (copy từ README thực tế của nhóm):**

```bash
$env:PYTHONIOENCODING="utf-8"; python etl_pipeline.py run
```

---

## 2. Cleaning & expectation (150–200 từ)

Nhóm đã mở rộng baseline để đạt điểm Distinction bằng cách tích hợp cơ chế load tham số động từ file YAML của Data Contract, tránh hardcode ngày tháng và whitelists. Nhóm đã bổ sung thêm 6 cleaning rules mới và 4 validation expectations mới để xây dựng chốt chặn chất lượng (quality gate) nghiêm ngặt trước khi embed.

### 2a. Bảng metric_impact (bắt buộc — chống trivial)

| Rule / Expectation mới (tên ngắn) | Trước (số liệu) | Sau / khi inject (số liệu) | Chứng cứ (log / CSV / commit) |
|-----------------------------------|------------------|-----------------------------|-------------------------------|
| Whitelist `access_control_sop` | 0 dòng cleaned | 5 dòng cleaned (3 cách ly) | `quarantine_csv` giảm `unknown_doc_id` từ 125 xuống 117 |
| Lọc phép năm HR cũ (10 ngày) | Halt pipeline (E6 fail) | Pipeline chạy thành công | `quarantine_records` tăng thêm 2 bản ghi lý do `stale_hr_policy_text` |
| Lọc lỗi marker `"Nội dung không rõ ràng"` | Lọt vào cơ sở dữ liệu | 5 dòng bị cách ly | `quarantine_csv` tăng thêm 5 dòng lý do `corrupted_export_marker` |
| Sửa từ lặp `"làm việc làm việc"` | 3 dòng chứa từ lặp | 0 dòng chứa từ lặp | `eval_after_fix.csv` (q_p1_resolution, q_refund_window) |
| Expectation `allowed_doc_ids_only` | Chưa có | PASS (0 violations) | Log màn hình chạy pipeline |
| Expectation `access_control_sop_no_stale` | Chưa có | PASS (0 violations) | Log màn hình chạy pipeline |

**Ví dụ 1 lần expectation fail và cách xử lý:**
Trong lần chạy baseline đầu tiên, pipeline bị HALT hoàn toàn do expectation `hr_leave_no_stale_10d_annual` thất bại (phát hiện 2 bản ghi HR chứa nội dung phép năm cũ 10 ngày). Nhóm đã xử lý bằng cách thêm quy tắc lọc văn bản cũ trong `transform/cleaning_rules.py`, đẩy chúng vào quarantine, giúp lượt chạy tiếp theo thành công (exit 0).

---

## 3. Before / after ảnh hưởng retrieval hoặc agent (200–250 từ)

Để chứng minh chất lượng của tầng dữ liệu ảnh hưởng trực tiếp tới câu trả lời của RAG Agent, nhóm đã tiến hành mô phỏng kịch bản phá hủy dữ liệu (Inject Corruption) ở Sprint 3:

*   **Kịch bản inject:** Chạy pipeline với cờ `--no-refund-fix --skip-validate`, ép hệ thống lưu lại chính sách hoàn tiền 14 ngày cũ và bỏ qua bước dừng khi validation lỗi.
*   **Kết quả định lượng:**
    *   **Trước khi fix (Inject):** Khi truy vấn câu hỏi `"Khách hàng có bao nhiêu ngày để yêu cầu hoàn tiền..."` (`q_refund_window`), ChromaDB trả về tài liệu có độ tương đồng cao nhất chứa thông tin sai lệch *"14 ngày làm việc"* (`hits_forbidden: yes`), khiến Agent đưa ra thông tin cũ gây mất tiền đền bù của công ty.
    *   **Sau khi fix (Standard run):** Hệ thống tự động phát hiện và thay thế thành *"7 ngày làm việc"*. Khi truy vấn lại cùng một câu hỏi, tài liệu trả về chỉ chứa thông tin chuẩn xác *"7 ngày làm việc"* (`hits_forbidden: no`), đảm bảo Agent trả lời đúng nghiệp vụ 100%.

---

## 4. Freshness & monitoring (100–150 từ)

Nhóm thống nhất đặt điểm đo Freshness tại biên **Publish** (sau khi nạp thành công vào ChromaDB). SLA của hệ thống được cấu hình tối đa là **24 giờ** kể từ mốc xuất bản dữ liệu gần nhất (`latest_exported_at`). Do dữ liệu thô mẫu của lab có timestamp từ tháng 04/2026 nên hệ thống monitor hiện tại báo trạng thái `FAIL`. Đây là thiết kế hoàn toàn đúng để phát hiện dữ liệu thô nguồn bị đóng băng (stale data stream) trên môi trường production, lập tức kích hoạt on-call alert cho đội vận hành.

---

## 5. Liên hệ Day 09 (50–100 từ)

Dữ liệu sạch sau khi qua pipeline Day 10 được lưu thẳng vào collection `day10_kb` trong ChromaDB. Retrieval Worker của Agent Day 09 kết nối trực tiếp đến collection này. Điều này giúp Agent được thừa hưởng toàn bộ dữ liệu sạch (đúng số ngày phép, đúng hạn hoàn tiền) mà không cần cấu hình lại mã nguồn hay prompt của Agent, thực hiện đúng tinh thần tách biệt giữa logic Agent và chất lượng tầng dữ liệu.

---

## 6. Rủi ro còn lại & việc chưa làm

-   Embedding model `all-MiniLM-L6-v2` chỉ hỗ trợ đơn ngữ tiếng Anh tốt, khiến các câu hỏi tiếng Việt có tỷ lệ tìm kiếm trật tự thấp nếu không được bổ sung QA template nhân tạo ở bước clean. Cải tiến tiếp theo là chuyển sang sử dụng mô hình embedding đa ngôn ngữ như `text-embedding-3-small` hoặc `multilingual-e5-base`.
-   Freshness check hiện tại mới chạy single-point ở manifest. Việc xây dựng pipeline lớn hơn cần có dashboard Grafana để vẽ biểu đồ phân phối thời gian chết của dữ liệu (data downtime).
