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

- [x] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`) — hiển thị đầy đủ 4 Golden Signals, biểu đồ p50/p95/p99/avg, RPS theo status code, LLM latency, tokens/s, cost burn rate, retrieval hit ratio và 3 instances đang hoạt động.
- [x] Một trace chậm trong Jaeger (`screenshots/jaeger-slow-trace.png`) — tổng thời gian ~1.8s, span `chat mock-llm-small` chiếm ~1.7s.
- [x] Một trace lỗi trong Jaeger (`screenshots/jaeger-error-trace.png`) — `POST /ask` trả `503`, span `chat mock-llm-small` đánh dấu lỗi (red `!`) với upstream `503 Service Unavailable`.
- [x] Trang Alerts của Prometheus với **4 alert cùng đang firing** (`screenshots/prometheus-alert-firing.png`): `AgentHighErrorRate`, `AgentHighLatencyP95`, `AgentInstanceDown`, `LLMCostBurnRateHigh`.

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` (`for: 1m`) | ~87.1 giây (~1 phút 27 giây) | **Error rate** (Golden Signals đỏ), **Requests/s theo status code** (`503` tăng mạnh), **LLM calls theo kết quả** (`error`) |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` (`for: 2m`) | ~147.2 giây (~2 phút 27 giây) | **Latency /ask — p50 / p95 / p99** (p95 vọt vượt ngưỡng 1s), **LLM latency p95 theo model** |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` (`for: 2m`) | ~177.3 giây (~2 phút 57 giây) | **Cost burn rate (USD/giờ)** vượt xa ngưỡng \$2/giờ, **LLM cost** |
| D | `docker pause k5-day14-observability-agent-2` | `AgentInstanceDown` (`for: 30s`) | ~45.2 giây (tính từ lúc pause) | **Instances up** giảm, **Prometheus Targets (`up == 0`)**; lưu ý lỗi 504 từ Nginx không hiện trong Error rate của agent vì request không được agent xử lý xong |
| E | `AGENT_VERSION=v1` | **Không có alert nào firing** | N/A | **Retrieval hit ratio** mất (v1 không có RAG), **Tokens/s** giảm (prompt ngắn hơn), bảng **Agent version** đổi sang `v1` |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**
Các metric hạ tầng (RPS, latency, error rate, CPU/RAM) đều xanh vì agent v1 vẫn trả HTTP `200 OK` và thậm chí còn nhanh, tốn ít token hơn v2. Để phát hiện suy giảm chất lượng trong production cần kết hợp:
1. **CI/CD Quality Gate trước khi deploy:** Chạy bộ eval trên golden dataset (`run_eval.py --min-accuracy 0.85 --baseline ...`) chặn merge/deploy khi accuracy giảm hoặc có regression.
2. **Online evaluation & business metrics:** Chấm điểm tự động theo mẫu (sampling + LLM-as-judge), theo dõi **retrieval hit ratio** (cảnh báo nếu tụt bất thường về 0%), và thu thập tín hiệu người dùng (thumbs up/down, tỉ lệ hỏi lại).
3. **Canary release / shadow traffic:** So sánh chất lượng và phiên bản (`agent_info{version=...}`) trước khi mở 100% traffic.

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất tìm được trong Jaeger (`screenshots/jaeger-slow-trace.png`):

- `trace_id`: `8eb0a24ba018c04c681d9e70cdcfe0bb`
- Tổng thời gian: **1836.2 ms** (~1.8s trên Jaeger UI)
- Span chiếm nhiều thời gian nhất: **`chat mock-llm-small`** (**~1700 ms**, chiếm **~92.6%** tổng thời gian), trong khi bước `agent.retrieve_context` chỉ mất **14.4 ms** (~0.8%). Điều này chứng minh nút thắt nằm ở lời gọi LLM upstream (tail latency) chứ không phải code retrieval hay FastAPI.
- Dòng log JSON tương ứng (grep từ `docker compose -p k5-day14-observability logs agent` theo `trace_id`):

```json
{"ts": "2026-11-26T12:50:01.761577+00:00", "level": "INFO", "service": "observable-agent", "instance": "ead293ed892d", "event": "http_request", "trace_id": "8eb0a24ba018c04c681d9e70cdcfe0bb", "span_id": "478aff7912dba030", "request_id": "20f4ef7f43bf", "method": "POST", "route": "/ask", "status": 200, "ms": 1836.2}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | Tổng reqs (Aggregated) | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 7,851 (`POST /ask`: 7,122) | 65.99 (`POST /ask`: 59.86) | 190 | 230 (`POST /ask`: 240) | 1700 | 72 (0.92%) |
| 3 | 7,889 (`POST /ask`: 7,160) | 66.34 (`POST /ask`: 60.21) | 190 | 220 (`POST /ask`: 220) | 1700 | 73 (0.93%) |

*(Nguồn dữ liệu: `benchmark-results/scale_1_stats.csv` và `benchmark-results/scale_3_stats.csv`)*

**Giải thích kết quả:** Scale từ 1 lên 3 instance chỉ giúp p95 của `POST /ask` giảm nhẹ (240 ms → 220 ms), trong khi RPS (~66 req/s), p50 (190 ms) và p99 (1700 ms) gần như không đổi. Nguyên nhân là vì agent chạy **async I/O** (`asyncio.sleep` mô phỏng gọi LLM), tải 100 users (có wait time giữa các request) chưa làm bão hòa CPU của 1 container; **nút thắt chính nằm ở thời gian chờ upstream LLM** (bao gồm ~3% tail latency 1500 ms gây ra p99 = 1700 ms) chứ không phải tài nguyên compute của agent. Tuy nhiên, chạy 3 instance vẫn mang lại **high availability (chịu lỗi)** khi một instance gặp sự cố hoặc restart.

---

## 6. Kết luận

- **3 điều học được về benchmark & observability:**
  1. **Không dùng latency trung bình để đặt SLO:** Trung bình bị làm phẳng bởi đa số request nhanh, trong khi `p95`/`p99` mới phơi bày đúng trải nghiệm tail latency của người dùng.
  2. **Chất lượng phải đo song song với hiệu năng và chi phí:** Metric hạ tầng không bắt được lỗi chất lượng (thí nghiệm E với agent v1); cần golden dataset eval + quality gate trong CI và so sánh bằng **cost / câu đúng**.
  3. **Liên kết 3 trụ cột Metrics – Traces – Logs:** Metrics (Prometheus/Grafana) báo động *khi nào* có sự cố, Traces (OpenTelemetry/Jaeger) chỉ ra *bước nào* chậm/lỗi, và `trace_id` giúp nhảy thẳng sang dòng JSON log chi tiết để debug nhanh.
- **Nếu đưa agent này lên production thật, cần thêm metric / alert:**
  1. **Load balancer / Synthetic monitoring từ bên ngoài** (bắt lỗi `502`/`504` từ Nginx mà metric nội bộ của agent không nhìn thấy, như ở thí nghiệm D).
  2. **Budget / Quota & Rate-limit metrics** (`rate_limit_rejected_total`, `cost_guard_rejected_total`, cảnh báo khi chi phí đạt 70%–90% ngân sách ngày/tháng).
  3. **Online quality metrics** (retrieval hit ratio thấp bất thường, tỉ lệ fallback/empty response, tỉ lệ phản hồi tiêu cực từ người dùng).
