# Kiến trúc pipeline — Lab Day 10

**Nhóm:** CS_IT_Helpdesk_Ops  
**Cập nhật:** 2026-06-10

---

## 1. Sơ đồ luồng (Diagram)

```
[RAW EXPORT (CSV)] 
       │
       ▼
[INGESTION & CLEANING] 
       │ ──(Lọc dữ liệu bẩn / không thuộc allowed_doc_ids)──► [QUARANTINE CSV]
       ▼
[VALIDATION (Expectation Suite)] 
       │ ──(Nếu có Expectation FAIL với severity "halt")──► [PIPELINE HALT]
       ▼
[EMBEDDING & SNAPSHOT PUBLISH] ──► [ChromaDB (day10_kb)] ──► [RETRIEVAL / AGENT DAY 09]
```

*   **Freshness Point:** Đo tại thời điểm **Publish** (sau khi nạp thành công vào ChromaDB), bằng cách ghi nhận `latest_exported_at` của tất cả các cleaned records và so sánh với timestamp hiện tại trong manifest.
*   **Run ID:** Được sinh tự động theo định dạng UTC timestamp (hoặc do người dùng chỉ định qua CLI) và được ghi vào mọi artifact bao gồm log, manifest, cleaned CSV, quarantine CSV.
*   **Quarantine:** Bản ghi lỗi được cách ly ra file `artifacts/quarantine/quarantine_<run_id>.csv` kèm theo cột `reason` ghi rõ nguyên nhân lỗi (ví dụ: `stale_hr_policy_text`, `corrupted_export_marker`).

---

## 2. Ranh giới trách nhiệm

| Thành phần | Input | Output | Owner nhóm |
|------------|-------|--------|--------------|
| **Ingest** | `data/raw/policy_export_dirty.csv` | List of raw dict records | Ingestion / Raw Owner |
| **Transform** | Raw dict records, Whitelist & Cutoffs từ `data_contract.yaml` | Cleaned records & Quarantine records | Cleaning & Quality Owner |
| **Quality** | Cleaned records | Expectation results (Pass/Fail) | Cleaning & Quality Owner |
| **Embed** | Cleaned CSV | ChromaDB Collection `day10_kb` | Embed & Idempotency Owner |
| **Monitor** | Pipeline Manifest | Status (`PASS`/`WARN`/`FAIL`) | Monitoring / Docs Owner |

---

## 3. Idempotency & rerun

*   **Chiến lược Idempotency:** Sử dụng **Natural Key Upsert** kết hợp với **Snapshot Pruning**.
    *   **Chunk ID ổn định:** Mỗi chunk được định danh bằng `chunk_id` có cấu trúc: `{doc_id}_{seq}_{hash}` với phần `hash` được tính toán dựa trên nội dung text của chunk. Điều này đảm bảo khi rerun cùng một nội dung thì `chunk_id` thu được luôn không đổi.
    *   **Upsert:** ChromaDB thực hiện `upsert` theo `chunk_id` ổn định này, giúp tránh việc ghi đè hoặc tạo bản sao trùng lặp khi chạy lại nhiều lần.
    *   **Pruning (Xóa mồi cũ):** Trước khi embed, pipeline sẽ truy vấn toàn bộ ID hiện có trong ChromaDB Collection và thực hiện xóa (`col.delete()`) bất kỳ ID nào không có mặt trong tập hợp `cleaned_records` của lượt chạy hiện tại. Chiến lược này giúp đồng bộ hoàn toàn cơ sở dữ liệu với phiên bản dữ liệu sạch mới nhất, loại bỏ hoàn toàn "mồi cũ" (vector cũ không còn hiệu lực).

---

## 4. Liên hệ Day 09

*   Pipeline này cung cấp tầng lưu trữ và tìm kiếm tri thức sạch (Grounded Knowledge Base) cho các Agent của Day 09.
*   Cụ thể, `retrieval_worker.py` trong mô hình đa Agent của Day 09 sẽ gọi trực tiếp ChromaDB Collection `day10_kb` để lấy context. Do dữ liệu đã được lọc sạch ở Day 10 (loại bỏ chính sách HR cũ năm 2025, sửa đổi chính sách hoàn tiền 14 ngày thành 7 ngày), Agent của Day 09 sẽ tự động đưa ra các câu trả lời chính xác mà không cần sửa đổi Prompt hay mô hình.

---

## 5. Rủi ro đã biết

-   **Monolingual Model Limitations:** Embedding model `all-MiniLM-L6-v2` hoạt động tốt nhất trên tiếng Anh. Các thuật ngữ tiếng Việt quan trọng (như `tự động escalate`) có thể bị xếp hạng thấp khi truy vấn. Để khắc phục, pipeline đã tích hợp bước làm giàu dữ liệu (bilingual synonym enrichment) dưới dạng Q&A template cho các chunk chứa kỹ thuật ngữ này.
-   **Manifest SLA Failures:** Dữ liệu xuất từ các hệ thống nguồn offline thường có timestamp cố định trong quá khứ, dẫn đến việc Monitor Freshness báo `FAIL` mặc dù dữ liệu hoàn toàn sạch. Vận hành viên cần chú ý cấu hình `FRESHNESS_SLA_HOURS` phù hợp trong file môi trường `.env`.
