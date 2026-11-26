# Benchmark & Observability Report — Day 14

> Mọi con số dưới đây được trích xuất trực tiếp từ các file JSON/CSV và ảnh chụp thật trong repo.

**Họ tên:** Hoàng Đức An (MSSV: 2A202603800)  
**Ngày chạy:** 2026-11-26  
**Môi trường:** Windows 11, Python 3.12.6, Docker Desktop 29.9.3 (WSL2 backend)

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | `< 500 ms` | Đảm bảo 95% người dùng nhận phản hồi dưới nửa giây (trải nghiệm chat mượt mà), đồng thời chấp nhận một tỉ lệ nhỏ tail latency. |
| Error rate `/ask` | `< 2.0 %` | Cho phép mức lỗi nhỏ từ upstream LLM (`MOCK_ERROR_RATE=0.01` ~ 1%) nhưng phát hiện sớm khi lỗi tăng đột biến. |
| Accuracy trên golden dataset | `≥ 85 %` (mục tiêu sau sửa KB: `100 %`) | Đảm bảo agent trả lời đúng kiến thức cốt lõi trước khi deploy và không bị regression so với phiên bản trước. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2, 300 requests/mức)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---:|---:|---:|---:|---:|---:|:---:|
| 1 | 4.14 | 208.3 | 278.7 | 1696.1 | 1.00% | ✅ PASS |
| 10 | 35.65 | 219.8 | 426.2 | 1795.5 | 1.33% | ✅ PASS |
| 50 | 28.55 | 1186.0 | 4342.3 | 5612.3 | 0.67% | ❌ FAIL |
| 100 | 32.47 | 1539.8 | 6326.3 | 7428.1 | 0.00% | ❌ FAIL |

*(Nguồn dữ liệu: `reports/load_v2_c1.json`, `reports/load_v2_c10.json`, `reports/load_v2_c50.json`, `reports/load_v2_c100.json`)*

**Nhận xét:** RPS **không tăng tuyến tính** theo concurrency. Từ concurrency 1 → 10, RPS tăng mạnh (4.14 → 35.65 req/s) vì tận dụng tốt async I/O. Tuy nhiên ở concurrency 50 và 100, RPS bão hòa quanh mức ~28–33 req/s trong khi p50/p95/p99 tăng vọt (p95 lên 4.3s – 6.3s) do nghẽn cổ chai tài nguyên trên 1 process đơn lẻ (event loop scheduling, socket/connection queue trên máy local).

### 2.2 Tail latency (`concurrency=20`, 300 requests/mức)

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| 0 | 211.2 | 280.0 | 324.3 |
| 0.03 (mặc định) | 275.6 | 362.1 | 1732.1 |
| 0.1 | 338.3 | 1707.2 | 1752.1 |

*(Nguồn dữ liệu: `reports/load_v2_slow_0.json`, `reports/load_v2_slow_0.03.json`, `reports/load_v2_slow_0.1.json`)*

**Nhận xét:** **p99 và p95** nhạy nhất với request chậm: khi `MOCK_SLOW_RATE` tăng từ `0` lên `0.03`, `avg` chỉ tăng nhẹ (+64.4 ms) nhưng `p99` nhảy vọt hơn 5 lần (324.3 ms → 1732.1 ms); khi tăng lên `0.1`, `p95` cũng vọt lên `1707.2 ms` và làm vi phạm SLO. Vì `average` bị làm phẳng bởi đa số request nhanh nên che giấu trải nghiệm tệ của nhóm người dùng ở đuôi phân phối; do đó SLO phải đặt theo **p95/p99**.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---:|---:|---:|
| Accuracy | 4.35% (1/23) | 91.30% (21/23) | 100.00% (23/23) |
| Avg tokens / câu | 58.3 | 108.7 | 114.1 |
| Tổng cost (USD) | $0.000421 | $0.000756 | $0.000794 |
| Cost / câu đúng (USD) | $0.00042135 | $0.00003599 | $0.00003453 |
| Quality gate | FAIL | PASS | PASS (0 regression) |

*(Nguồn dữ liệu: `reports/eval_v1.json`, `reports/eval_v2.json`, `reports/eval_v2_fixed.json`)*

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry về `jwt` (so sánh API key vs JWT có chữ ký số, thời điểm hết hạn, xác minh stateless) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` và `production/utils/mock_llm.py`. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry về `hpa`, `kubernetes`, `autoscal` (Kubernetes HPA tự động scale pod theo CPU, memory hoặc custom metrics) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` và `production/utils/mock_llm.py`. |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**
Agent v2 có thêm bước retrieval (RAG) nên prompt dài hơn (avg tokens tăng từ 58.3 → 114.1), tổng chi phí 23 câu tăng gần gấp đôi ($0.000421 → $0.000794) và thêm ~20 ms latency retrieval. Tuy nhiên, độ chính xác tăng vượt bậc từ 4.35% lên 100%, giúp **cost / câu đúng** giảm hơn **12 lần** ($0.00042135 → $0.00003453). Do đó, "cost / câu đúng" phản ánh đúng hiệu quả kinh tế hơn "cost / câu".

**CI Quality Gate (Exercise 7.3):** Đã tạo workflow `.github/workflows/eval.yml` tự động chạy agent v2 và `python eval/run_eval.py --url http://localhost:8000 --min-accuracy 0.85` trên mỗi Pull Request. Khi accuracy < 85% hoặc có câu bị regression, `run_eval.py` thoát với **exit code 1**, khiến GitHub Actions job fail và chặn merge PR.

---

## 4. Observability stack (production)

### 4.1 Screenshot

- [ ] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`)
- [ ] Một trace chậm trong Jaeger (`screenshots/jaeger-slow-trace.png`)
- [ ] Một trace lỗi trong Jaeger (`screenshots/jaeger-error-trace.png`)
- [ ] Trang Alerts của Prometheus với ≥ 2 alert đang **firing** (`screenshots/prometheus-alert-firing.png`)

### 4.2 Thí nghiệm "phá hệ thống"

*(Đang cập nhật ở CP8)*

### 4.3 Debug bằng trace

*(Đang cập nhật ở CP8)*

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

*(Đang cập nhật ở CP8)*

---

## 6. Kết luận

*(Đang cập nhật ở CP8)*
