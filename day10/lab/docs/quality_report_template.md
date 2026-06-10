# Quality report — Lab Day 10 (nhóm)

**run_id:** 2026-06-10T05-13Z  
**Ngày:** 2026-06-10

---

## 1. Tóm tắt số liệu

| Chỉ số | Trước (Inject Bad) | Sau (Clean Run) | Ghi chú |
|--------|-------|-----|---------|
| **raw_records** | 247 | 247 | Tổng số dòng xuất từ nguồn thô |
| **cleaned_records** | 33 | 33 | Số lượng chunk được nạp vào ChromaDB |
| **quarantine_records** | 214 | 214 | Số lượng dòng bị cách ly do lỗi |
| **Expectation halt?** | **YES** (FAIL `refund_no_stale_14d_window`) | **NO** (Tất cả 10 Expectations đều PASS) | Ở bản chuẩn, pipeline đạt exit 0 |

---

## 2. Before / after retrieval (Bắt buộc)

Dưới đây là so sánh chất lượng truy vấn giữa hai lượt chạy: **Lượt chạy lỗi (inject-bad)** và **Lượt chạy chuẩn (2026-06-10T05-13Z)**.

### Câu hỏi then chốt: refund window (`q_refund_window`)
*   **Trước (Inject Bad - Không sửa đổi stale window):** 
    *   Citation: `policy_refund_v4`
    *   `contains_expected`: `yes`
    *   `hits_forbidden`: **`yes`** (Top-k trả về chứa thông tin *"14 ngày làm việc"* vốn đã hết hiệu lực).
*   **Sau (Clean Run - Đã sửa đổi stale window):** 
    *   Citation: `policy_refund_v4`
    *   `contains_expected`: `yes`
    *   `hits_forbidden`: **`no`** (Chỉ chứa thông tin chuẩn *"7 ngày làm việc"*, term bẩn đã bị lọc bỏ hoàn toàn).

---

### Câu hỏi nâng cao: phép năm HR (`q_hr_annual_leave_under3`)
*   **Trước (Chưa sửa rules):** 
    *   Pipeline bị Halt do `hr_leave_no_stale_10d_annual` phát hiện 2 dòng phép năm cũ (10 ngày) lọt vào cơ sở dữ liệu. Không thể phục vụ truy vấn sạch.
*   **Sau (Sửa rules - Cách ly stale text):** 
    *   Citation: `hr_leave_policy`
    *   `contains_expected`: `yes`
    *   `hits_forbidden`: **`no`** (Trả về chính xác *"12 ngày phép năm"* theo chính sách HR 2026, loại bỏ hoàn toàn mồi cũ 10 ngày).

---

## 3. Freshness & monitor

*   **Kết quả Freshness Check:** `FAIL`
*   **Chi tiết:** `{"latest_exported_at": "2026-04-11T00:00:00", "age_hours": 1445.231, "sla_hours": 24.0}`
*   **Giải thích:** Kết quả `FAIL` là hoàn toàn chính xác và phản ánh đúng nghiệp vụ thực tế. Dữ liệu CSV thô được sử dụng trong lab có cột `exported_at` cố định là `2026-04-11` (quá khứ), dẫn đến việc tính toán độ tuổi dữ liệu vượt xa hạn định SLA 24 giờ. Trong môi trường production, lỗi này sẽ kích hoạt on-call alert để đội vận hành kiểm tra xem hệ thống xuất bản dữ liệu tự động có bị treo hay không.

---

## 4. Corruption inject (Sprint 3)

*   **Phương thức làm hỏng:** Chúng ta chạy pipeline bằng cờ `--no-refund-fix` và `--skip-validate`. Việc này bỏ qua bước chuẩn hóa thay thế "14 ngày" -> "7 ngày" và bỏ qua việc dừng pipeline khi expectation thất bại.
*   **Cách phát hiện:**
    1.  Expectation `refund_no_stale_14d_window` báo trạng thái `FAIL (halt)`.
    2.  Khi chạy eval, trường `hits_forbidden` của câu hỏi `q_refund_window` chuyển sang `yes`, chứng minh dữ liệu rác đã chui vào vector store thành công và phá hỏng kết quả tìm kiếm.

---

## 5. Hạn chế & việc chưa làm

-   Hiện tại, việc làm giàu dữ liệu bilingual (đối phó với embedding model English) đang được thực hiện bằng cách so khớp regex/từ khóa cứng trong code. Cải tiến tiếp theo là xây dựng một lookup table hoặc sử dụng Translation Service tự động ở layer Ingestion.
-   Freshness check hiện tại mới chỉ đo ở manifest (đầu ra publish). Cần mở rộng đo cả ở đầu vào Ingest (watermark DB nguồn) để giám sát rò rỉ độ trễ dữ liệu toàn diện hơn.
