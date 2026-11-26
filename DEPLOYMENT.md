# Deployment Information

## Public URL
https://k5-l3b-day14-hoangducan-2a202603800.onrender.com

## Platform
Render (Web Service Docker từ thư mục `06-lab-complete/` + Render Key Value / Redis)

## Test Commands

Đặt biến môi trường trước khi chạy:
```bash
BASE="https://k5-l3b-day14-hoangducan-2a202603800.onrender.com"
# AGENT_API_KEY=<key-đã-đặt-trên-Render-Dashboard>
```

Kiểm tra 4 endpoint chuẩn CP6:
```bash
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
# Expected: 200

curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
# Expected: 200

curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Hello"}'
# Expected: 401

curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -H "X-API-Key: $AGENT_API_KEY" \
  -d '{"question":"Hello"}'
# Expected: 200
```

## Environment Variables Set (trên Render Dashboard — không lưu giá trị thật trong repo)
- `PORT` (Render tự inject)
- `ENVIRONMENT` (`production`)
- `AGENT_API_KEY` (secret đặt trên Render Dashboard)
- `REDIS_URL` (Internal Redis URL từ Render Key Value)
- `RATE_LIMIT_PER_MINUTE` (`10`)
- `DAILY_BUDGET_USD` (`1.0`)

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
