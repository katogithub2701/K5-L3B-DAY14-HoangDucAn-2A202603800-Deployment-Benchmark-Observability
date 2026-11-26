# Day 14 Lab — Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns phát hiện trong `01-localhost-vs-production/develop/app.py`

1. **Hardcode secrets trực tiếp trong mã nguồn** (dòng 17–18): `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"`. Nếu push lên GitHub, bí mật sẽ bị lộ công khai trong lịch sử commit.
   - *Cách `production/app.py` sửa:* Đọc cấu hình từ biến môi trường thông qua `config.settings` (dòng 24, 193–198) và chỉ commit `.env.example` (không chứa secret).
2. **Không có quản lý cấu hình linh hoạt / bật sẵn Debug mode** (dòng 21–22, 53): `DEBUG = True`, `MAX_TOKENS = 500`, `reload=True`. Trong production, bật `reload=True` và debug mode làm tốn tài nguyên và dễ lộ thông tin lỗi nội bộ.
   - *Cách `production/app.py` sửa:* Đọc `DEBUG` từ env (`settings.debug`), chỉ bật reload và log level `DEBUG` khi `DEBUG=true` (dòng 29, 198).
3. **Dùng `print()` thay cho structured logging và in trực tiếp secret ra log** (dòng 33–38): `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` làm lộ API key trong log và không thể parse/tìm kiếm tự động trên các hệ thống tập trung (Loki, Datadog, CloudWatch).
   - *Cách `production/app.py` sửa:* Dùng module `logging` định dạng JSON (dòng 28–32, 111–122) và chỉ log metadata (`question_length`, `client_ip`, `response_length`), tuyệt đối không log secret.
4. **Không có Health Check và Readiness endpoint** (dòng 42–43): Nền tảng cloud / load balancer không biết container còn sống hay đã sẵn sàng nhận traffic để restart hoặc định tuyến.
   - *Cách `production/app.py` sửa:* Bổ sung `GET /health` (liveness, dòng 135–149) và `GET /ready` (readiness trả `503` khi chưa sẵn sàng, dòng 152–161).
5. **Hardcode `host="localhost"` và `port=8000`** (dòng 51–52): Bind vào `localhost` khiến container không nhận được kết nối từ bên ngoài, còn cứng `port=8000` sẽ lỗi khi deploy lên Railway/Render (nền tảng cấp port động qua biến `PORT`).
   - *Cách `production/app.py` sửa:* Đọc `settings.host` (`0.0.0.0`) và `settings.port` (`PORT` env var) ở dòng 196–197.
6. **Không xử lý Graceful Shutdown** (dòng 47–54): Khi nhận tín hiệu dừng (`SIGTERM`), tiến trình tắt đột ngột có thể cắt ngang request đang xử lý.
   - *Cách `production/app.py` sửa:* Dùng FastAPI `lifespan` (dòng 39–68) để đặt `is_ready = False`, chờ hoàn thành in-flight requests và đăng ký xử lý `signal.SIGTERM` (dòng 180–189).

### Exercise 1.2: Kết quả gọi bản `develop`

Lệnh chạy:
```bash
curl -i -X POST "http://127.0.0.1:8000/ask?question=Hello"
```

Kết quả trả về:
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:43:13 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

Log stdout quan sát được ở bản `develop` (cho thấy rõ lỗi in thẳng secret ra terminal):
```text
[DEBUG] Got question: Hello
[DEBUG] Using key: sk-hardcoded-fake-key-never-do-this
[DEBUG] Response: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.
```

Kết quả gọi bản `production`:
- `GET /health` → `200 OK`: `{"status":"ok","uptime_seconds":1.2,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:43:18.340800+00:00"}`
- `GET /ready` → `200 OK`: `{"ready":true}`
- `POST /ask` (`{"question":"Hello"}`) → `200 OK`: `{"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","model":"gpt-4o-mini"}`

### Exercise 1.3: Bảng so sánh Develop vs Production

| Feature | Develop | Production | Tại sao quan trọng? |
| :--- | :--- | :--- | :--- |
| **Config & Secrets** | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `PORT` trong code | Đọc từ biến môi trường qua `config.settings` + `.env.example` | Tránh lộ bí mật khi push code lên Git; tách biệt cấu hình giữa dev/staging/prod theo nguyên tắc 12-Factor. |
| **Network Binding** | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, `port` từ `PORT` env var, `reload=settings.debug` | Container và nền tảng cloud (Render/Railway) yêu cầu bind `0.0.0.0` và nghe đúng port nền tảng cấp. |
| **Health & Readiness** | Không có | Có `GET /health` (liveness), `GET /ready` (readiness), `GET /metrics` | Orchestrator biết khi nào container chết để tự restart (`/health`) và khi nào sẵn sàng nhận traffic (`/ready`). |
| **Logging** | `print()` tự do, in cả API key ra stdout | `logging` định dạng JSON có cấu trúc, không log secret | Dễ thu thập, lọc và cảnh báo trên hệ thống log tập trung; đảm bảo an toàn dữ liệu nhạy cảm. |
| **Shutdown** | Tắt đột ngột | FastAPI `lifespan` + `SIGTERM` handler, đặt `is_ready=False` trước khi thoát | Không làm rớt request đang xử lý dở khi rolling deploy hoặc scale down (zero-downtime). |
| **CORS & Input Validation** | Không cấu hình CORS, nhận `question` qua query param | `CORSMiddleware` theo `ALLOWED_ORIGINS`, nhận JSON body và trả `422` khi thiếu `question` | Bảo vệ API khỏi truy cập cross-origin trái phép và chuẩn hóa hợp đồng REST API. |

---

## Part 4: API Security

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/`)

- **Vị trí kiểm tra:** Trong `app.py`, dependency `verify_api_key` dùng `APIKeyHeader(name="X-API-Key", auto_error=False)` và gắn vào `/ask` qua `Depends(verify_api_key)`.
- **Khi thiếu hoặc sai key:** Thiếu header `X-API-Key` trả `401 Unauthorized`; gửi sai key trả `403 Forbidden` (ở Final Project Part 6 chuẩn hóa đều trả `401`).
- **Cách rotate key an toàn:** Đọc key từ biến môi trường (`AGENT_API_KEY`) hoặc Secret Manager; hỗ trợ tạm thời cả key cũ và key mới trong thời gian chuyển đổi (dual-key window), cập nhật key mới cho client rồi mới thu hồi key cũ mà không cần sửa code.

**Output `curl -i` không có API Key (`401`):**
```http
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 07:57:36 GMT
server: uvicorn
content-length: 67
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

**Output `curl -i` có API Key hợp lệ `X-API-Key: secret-key-123` (`200`):**
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:57:38 GMT
server: uvicorn
content-length: 122
content-type: application/json

{"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

### Exercise 4.2 & 4.3: JWT Authentication & Rate Limiting (`04-api-gateway/production/`)

- **JWT flow (`auth.py`):** Client gửi `username`/`password` (`student`/`demo123`) tới `POST /auth/token` → server xác thực và ký JWT bằng `HS256` chứa `sub`, `role`, `iat`, `exp` (60 phút). Khi gọi `POST /ask`, client gửi `Authorization: Bearer <token>`, server verify chữ ký stateless không cần truy vấn DB.
- **Thuật toán Rate Limiting (`rate_limiter.py`):** **Sliding Window Counter** lưu timestamps trong `deque` theo từng `user_id`. Giới hạn: user thường (`student`) là **10 requests/phút**, admin (`teacher`) là **100 requests/phút** (phân tầng theo `role` từ JWT payload nên có thể nâng giới hạn hoặc bypass cho admin).

**Output thực nghiệm vòng lặp 12 requests với tài khoản `student` (đã che token `eyJhbGciOiJI...<MASKED>`):**

- **Request #1 (`200 OK`):**
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:59:12 GMT
server: uvicorn
content-type: application/json
x-content-type-options: nosniff
x-frame-options: DENY

{"question":"Test 1","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","usage":{"requests_remaining":9,"budget_remaining_usd":2.1e-05}}
```
- **Requests #2 → #10:** Đều trả `HTTP/1.1 200 OK` (`requests_remaining` giảm dần về `0` ở Request #10).
- **Request #11 (`429 Too Many Requests`):**
```http
HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 07:59:13 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795680014
retry-after: 58
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":58}}
```
- **Request #12:** `HTTP/1.1 429 Too Many Requests`.

### Exercise 4.4: Cost Guard

- **Cách triển khai trong production:** Lưu tổng chi phí tích lũy trên **Redis** theo key theo ngày hoặc tháng (vd `cost:daily:<YYYY-MM-DD>` hoặc `budget:<user_id>:<YYYY-MM>` kèm `EXPIRE`). Trước khi gọi LLM, gọi `check_budget()` đọc giá trị hiện tại từ Redis — nếu `>= budget` thì chặn ngay bằng HTTP **`402 Payment Required`**. Sau khi gọi LLM, tính chi phí theo `input_tokens * PRICE_INPUT + output_tokens * PRICE_OUTPUT` và cộng nguyên tử bằng `INCRBYFLOAT`.
- **Vì sao cần cả Rate Limit và Cost Guard?** Rate limit chỉ bảo vệ **tốc độ gọi (RPS/RPM)** chống spam hoặc DoS, nhưng một request có prompt cực dài hoặc dùng model đắt vẫn có thể đốt rất nhiều tiền dù dưới ngưỡng RPM. Cost guard bảo vệ trực tiếp **ngân sách tiền (USD)** theo token thực tế tiêu thụ.

---

## Part 2: Docker Containerization

### Exercise 2.1: Phân tích `02-docker/develop/Dockerfile`

1. **Base image:** `python:3.11` (bản đầy đủ Debian + Python + công cụ build, dung lượng lớn ~1 GB).
2. **Working directory:** `/app` (`WORKDIR /app`).
3. **Vì sao `COPY requirements.txt` đứng trước `COPY . .` / `COPY app.py`?** Để tận dụng **Docker layer cache**. `requirements.txt` ít thay đổi hơn mã nguồn ứng dụng; đặt trước giúp Docker tái sử dụng layer `pip install` đã cache mỗi khi sửa code, rút ngắn thời gian build từ vài phút xuống vài giây.
4. **Sự khác nhau giữa `CMD` và `ENTRYPOINT`:**
   - `ENTRYPOINT` định nghĩa tiến trình chính cố định của container (khó bị ghi đè trừ khi dùng `--entrypoint`).
   - `CMD` cung cấp lệnh chạy mặc định hoặc tham số mặc định cho `ENTRYPOINT`, và dễ dàng bị ghi đè bằng tham số truyền thêm ở cuối lệnh `docker run <image> <args>`.

### Exercise 2.2: Build và chạy `my-agent:develop`

Lệnh build từ gốc repo:
```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -d --rm -p 8000:8000 my-agent:develop
curl -i -X POST "http://127.0.0.1:8000/ask?question=What%20is%20Docker?"
```

Kết quả trả về:
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:05:05 GMT
server: uvicorn
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3: So sánh kích thước Image (đo thật bằng `docker images`)

- **Stage 1 (`builder`):** Dùng `python:3.11-slim`, cài `gcc`, `libpq-dev` và `pip install --user -r requirements.txt` vào `/root/.local`.
- **Stage 2 (`runtime`):** Dùng `python:3.11-slim` sạch, tạo non-root user `appuser`, chỉ `COPY --from=builder` các package đã cài sang `/home/appuser/.local` và copy source code. Không mang theo `gcc`, header files hay apt cache nên giảm mạnh dung lượng và bề mặt tấn công.

| Image | Tag | Kích thước đo được |
| :--- | :--- | ---: |
| `my-agent` | `develop` | **1.67 GB** (~1,670 MB) |
| `my-agent` | `advanced` | **240 MB** |
| **Chênh lệch** | | **Giảm 1,430 MB (~85.6%)** |

### Exercise 2.4: Docker Compose Stack (`02-docker/production/`)

**Sơ đồ kiến trúc các service (cùng mạng `internal`):**
```text
Client (HTTP :80)
   │
   ▼
[ nginx (nginx:alpine) :80/:443 ]  ── reverse proxy / load balancer
   │
   ▼
[ agent (k5-day14-docker-agent :8000) ]  ── phụ thuộc healthcheck của Redis & Qdrant
   ├──► [ redis (redis:7-alpine :6379) ]      ── session cache & rate limit (volume: redis_data)
   └──► [ qdrant (qdrant/qdrant:v1.9.0 :6333) ] ── vector database cho RAG (volume: qdrant_data)
```

**Kết quả test qua Nginx (`docker compose -p k5-day14-docker up -d --build`):**
```http
GET http://127.0.0.1/health
HTTP/1.1 200 OK
Server: nginx
Content-Type: application/json
X-Frame-Options: DENY
X-Content-Type-Options: nosniff

{"status":"ok","uptime_seconds":0.8,"version":"2.0.0","timestamp":"2026-11-26T08:07:28.716771"}
```

---

## Part 5: Scaling & Reliability

### Exercise 5.1 & 5.2: Health Checks (`/health` vs `/ready`) và Graceful Shutdown

- **Liveness (`/health`) vs Readiness (`/ready`):**
  - `GET /health` (Liveness probe) kiểm tra xem process của container có còn sống hay bị treo. Nếu fail, orchestrator (Kubernetes/Docker/Render) sẽ **restart container**. Endpoint này phải luôn trả `200` khi process còn chạy, không phụ thuộc Redis/DB để tránh vòng lặp restart hàng loạt khi DB tạm gián đoạn.
  - `GET /ready` (Readiness probe) kiểm tra xem instance đã sẵn sàng nhận traffic chưa (ví dụ ping Redis/DB thành công). Nếu fail (`503`), load balancer sẽ **ngừng định tuyến traffic mới** tới instance đó nhưng **không restart** container.
- **Graceful Shutdown (`SIGTERM`):** Khi orchestrator gửi tín hiệu `SIGTERM` (lúc rolling deploy hoặc scale down), ứng dụng chuyển trạng thái không nhận request mới, chờ các request đang xử lý (in-flight) hoàn thành và trả `200`, đóng kết nối Redis/DB rồi mới thoát với exit code `0`.

### Exercise 5.3–5.5: Stateless Design & Load Balancing (`05-scaling-reliability/production/`)

- **Vì sao state trong RAM hỏng khi chạy nhiều instance?** Khi chạy 3 instance sau Nginx load balancer (round-robin), request 1 vào `instance A`, request 2 vào `instance B`. Nếu lịch sử hội thoại lưu trong dict/RAM nội bộ của từng instance thì `instance B` không thấy ngữ cảnh từ `instance A`, và khi container restart toàn bộ dữ liệu sẽ mất. Đưa state ra **Redis** giúp mọi instance đều stateless và chia sẻ chung trạng thái.
- **Thực nghiệm với 3 instances (`docker compose -p k5-day14-scaling up -d --build --scale agent=3` rồi `python test_stateless.py` trên cổng `8080`, endpoint `POST /chat`):**

```text
Session ID: 362740ad-1a1e-440a-b085-62bd157e9aa4

Request 1: [instance-112a61] — Q: What is Docker?
Request 2: [instance-b03306] — Q: Why do we need containers?
Request 3: [instance-112a61] — Q: What is Kubernetes?
Request 4: [instance-a5b486] — Q: How does load balancing work?
Request 5: [instance-b03306] — Q: What is Redis used for?

Total requests: 5
Instances used: {'instance-112a61', 'instance-a5b486', 'instance-b03306'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

**Giải thích:** 5 câu hỏi trong cùng một session đã được Nginx phân tán đều cho cả 3 instance khác nhau (`instance-112a61`, `instance-b03306`, `instance-a5b486`), nhưng khi đọc `/chat/{session_id}/history` vẫn nhận đủ **10 tin nhắn** (5 user + 5 assistant) vì toàn bộ lịch sử được lưu tập trung trong Redis.

---

## Part 3: Cloud Deployment (Render — Deploy agent Part 6)

### Exercise 3.2: Deploy trên Render (nền tảng chính)

- **Public URL:** https://k5-l3b-day14-hoangducan-2a202603800.onrender.com
- **Screenshots:** `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png` (chi tiết lệnh test xem [DEPLOYMENT.md](DEPLOYMENT.md)).
- **Kết quả tự kiểm tra 4 lệnh CP6:** `GET /health -> 200`, `GET /ready -> 200`, `POST /ask (no key) -> 401`, `POST /ask (with key) -> 200`.

### So sánh `render.yaml` với `railway.toml`

| Tiêu chí | `render.yaml` (Render Blueprint) | `railway.toml` (Railway Config) |
| :--- | :--- | :--- |
| **Định dạng & phạm vi** | YAML; mô tả **toàn bộ kiến trúc multi-service** (khai báo cùng lúc cả Web Service lẫn Redis/Postgres trong một file Infrastructure-as-Code). | TOML; tập trung cấu hình **build & deploy cho từng service đơn lẻ** (`[build]`, `[deploy]`), còn database/Redis thường thêm trực tiếp trên Railway Dashboard. |
| **Quản lý biến môi trường & secret** | Khai báo ngay trong `envVars` với cơ chế bảo mật tích hợp (`generateValue: true` tự sinh key, `sync: false` yêu cầu nhập trên dashboard, `fromService` tự nối `REDIS_URL`). | Không khai báo secret trong file `railway.toml`; mọi biến môi trường được thiết lập qua Dashboard hoặc CLI (`railway variables set ...`). |
| **Healthcheck & restart** | Dùng `healthCheckPath: /health` và chọn `plan: free` trực tiếp trong file. | Dùng `builder = "DOCKERFILE"`, `healthcheckPath = "/health"`, `healthcheckTimeout`, `restartPolicyType = "ON_FAILURE"`, `restartPolicyMaxRetries`. |
| **Vì sao khác nhau?** | Render hướng tới mô hình Blueprint IaC đồng bộ từ Git (reproducible cho cả stack), còn Railway tối ưu trải nghiệm CLI/Dashboard nhanh gọn cho từng service riêng biệt. |

### Exercise 3.3: Phân tích CI/CD Pipeline trên GCP Cloud Run (`03-cloud-deployment/production-cloud-run/`)

Đọc `cloudbuild.yaml` và `service.yaml`, pipeline CI/CD tự động chạy khi push lên nhánh `main` gồm 4 bước tuần tự (`waitFor`):
1. **`test`**: Chạy container `python:3.11-slim`, cài `requirements.txt` + `pytest` và chạy toàn bộ test suite (`pytest tests/`).
2. **`build`**: Dùng `gcr.io/cloud-builders/docker` build image gắn tag theo `$COMMIT_SHA` và `latest`, tận dụng `--cache-from` để tăng tốc build.
3. **`push`**: Đẩy tất cả tag của image lên Google Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **`deploy`**: Dùng `gcloud run deploy` triển khai image `$COMMIT_SHA` lên Cloud Run (`asia-southeast1`), cấu hình tài nguyên (`512Mi` RAM, `1` CPU, `timeout=60s`), autoscale (`min-instances=1` tránh cold start, `max-instances=10`, `containerConcurrency=80`), nạp secrets an toàn từ **Secret Manager** (`--set-secrets` / `secretKeyRef`) và gắn `livenessProbe` (`/health`) + `startupProbe` (`/ready`) định nghĩa trong `service.yaml`.

---

## Part 6: Final Project — Kết quả `check_production_ready.py`

Chạy kiểm tra đầy đủ (có Docker, trên môi trường Linux/POSIX với `docker:27-cli` mount Docker socket):

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

---

## AI Log

- **Mục đích sử dụng:** Hỏi giải thích khái niệm, rà soát các yêu cầu theo `RUBRIC.md` / `SUBMISSION.md`, chẩn đoán lỗi `ModuleNotFoundError: No module named 'uvicorn'` trong `06-lab-complete/benchmark-observability/production/Dockerfile` (thiếu `ENV PYTHONUSERBASE=/home/agent/.local` khi `useradd -d /app`), và hỗ trợ tự động hóa lệnh chạy CP8 (Locust headless, kiểm tra Prometheus alerts, trích xuất `trace_id` từ log).
- **Tự kiểm tra & xác minh:** Toàn bộ số đo (kích thước Docker image, output `curl`, kết quả `check_production_ready.py` PASS 12/12, JSON load test/eval trong `reports/`, CSV Locust `scale_1`/`scale_3` trong `benchmark-results/`, thời gian alert firing và 7 ảnh chụp trong `screenshots/`) đều được chạy và đo trực tiếp trên máy thật, đối chiếu khớp 100% giữa báo cáo và file bằng chứng.
