# APIGuard — AI-Powered API Log Anomaly Detection & Test Assistant

APIGuard is a multi-tenant backend and React dashboard for ingesting API request logs, detecting behavioral anomalies with **Isolation Forest** + **explainable rule-based flags**, streaming **real-time SSE anomaly notifications**, computing **endpoint performance analytics**, and automatically generating **regression/load/security test cases**.

---

## Key Features

- **Multi-User Isolation & Security**: Cookie-backed JWT authentication (`app_users`), Argon2/bcrypt password hashing, strict `user_id` scoping across all tables and queries, and scoped `X-API-Key` credentials (SHA-256 hashed, prefix-indexed, rotatable, revocable, rate-limited).
- **Automated ML + Explainable Anomaly Detection**:
  - **17-feature engineering pipeline** (`app/services/features.py`) with cyclical hour encoding, `log1p` scaling, one-hot HTTP methods, endpoint frequency, and endpoint-relative ratios.
  - **Per-user Isolation Forest** (`app/services/model_registry.py`) with automatic background training (`AUTO_TRAIN_MIN_LOGS`, `AUTO_RETRAIN_INTERVAL`) and safe artifact persistence (`model.joblib`, `scaler.joblib`, `metadata.joblib`).
  - **11 deterministic rule-based flags** (`5xx_status`, `4xx_status`, `high_latency`, `extreme_latency`, `unusual_hour`, `large_payload`, `rare_endpoint`, `method_mismatch`, `high_error_rate_endpoint`, `latency_spike`, `payload_spike`) that provide cold-start scoring and human-readable explanations.
- **Real-Time Anomaly Notifications (SSE)**: Authenticated Server-Sent Events (`/api/v1/notifications/stream`) with persisted notifications, unread counts, category preferences, and duplicate suppression.
- **API Performance Analytics**: Endpoint-level P50/P95/P99 latencies, HTTP status distributions, time-series request/anomaly/latency trends, and time-range filters (`1h`, `24h`, `7d`, `30d`).
- **Deterministic Test Case Generator**: Maps detected anomaly flags to prioritized `load`, `negative`, `boundary`, `security`, and `smoke` test cases with suggested requests and assertions.

---

## System Architecture

```mermaid
flowchart LR
    Client["External Services / SDKs"] -->|X-API-Key| Ingest["/api/v1/ingest/logs"]
    Browser["React 19 + Vite Dashboard"] -->|HttpOnly JWT Cookie| API["FastAPI App (/api/v1)"]

    Ingest --> Pipeline["Ingestion & Endpoint Upsert"]
    API --> Pipeline
    Pipeline --> Features["17-Feature Extractor (Pandas/NumPy)"]
    Features --> Scorer["Anomaly Scorer (IsolationForest + 11 Rules)"]
    Scorer --> DB[("MySQL 8 / SQLite")]
    Scorer -->|is_anomaly = true| TestGen["Test Case Generator"]
    Scorer -->|is_anomaly = true| Notify["Notification Service + SSE Stream"]
    TestGen --> DB
    Notify --> Browser
    DB -->|Per-user window| Trainer["Background Auto-Trainer"]
    Trainer -->|model/scaler/metadata.joblib| Artifacts[("app/ml/artifacts/user_id/")]
```

---

## Database ER Diagram

```mermaid
erDiagram
    app_users ||--o| user_preferences : has
    app_users ||--o{ api_keys : owns
    app_users ||--o{ api_logs : ingests
    app_users ||--o{ endpoints : tracks
    app_users ||--o{ anomaly_scores : owns
    app_users ||--o{ generated_test_cases : owns
    app_users ||--o{ notifications : receives

    api_logs ||--o| anomaly_scores : scored_by
    anomaly_scores ||--o{ generated_test_cases : triggers
    anomaly_scores ||--o{ notifications : notifies

    app_users {
        bigint id PK
        varchar full_name
        varchar email UK
        varchar password_hash
        boolean is_active
        datetime created_at
        datetime updated_at
    }
    user_preferences {
        bigint id PK
        bigint user_id UK,FK
        json preferences
    }
    api_keys {
        bigint id PK
        bigint user_id FK
        varchar name
        varchar key_prefix
        varchar key_hash UK
        boolean is_active
        datetime last_used_at
        datetime revoked_at
    }
    api_logs {
        bigint id PK
        bigint user_id FK
        varchar method
        varchar endpoint
        smallint status_code
        float latency_ms
        int payload_size_bytes
        tinyint request_hour
        datetime request_timestamp
    }
    endpoints {
        bigint id PK
        bigint user_id FK
        varchar path
        varchar method
        bigint request_count
        float avg_latency_ms
        float error_rate
    }
    anomaly_scores {
        bigint id PK
        bigint user_id FK
        bigint log_id FK
        float score
        boolean is_anomaly
        json flags
        varchar model_version
    }
    generated_test_cases {
        bigint id PK
        bigint user_id FK
        bigint anomaly_id FK
        varchar title
        varchar test_type
        json suggested_request
        varchar priority
        varchar status
    }
    notifications {
        bigint id PK
        bigint user_id FK
        bigint anomaly_id FK
        varchar category
        varchar title
        boolean is_read
    }
```

---

## Screenshots

See [docs/screenshots/README.md](docs/screenshots/README.md) for a detailed index of each view.

### Overview Dashboard
![Overview Dashboard](docs/screenshots/dashboard.png)

### API Performance Analytics
![API Performance Analytics](docs/screenshots/analytics.png)

### Detected Anomalies & Explainable Insights
![Detected Anomalies](docs/screenshots/anomalies.png)

### Real-Time Notification Center
![Notification Center](docs/screenshots/notifications.png)

### API Key Management & External Ingestion
![API Key Management](docs/screenshots/api-keys.png)

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.x, Pydantic v2, PyMySQL |
| **Database** | MySQL 8.0 (production & integration tests), SQLite (fast unit tests & E2E) |
| **Machine Learning** | scikit-learn (`IsolationForest`, `StandardScaler`), Pandas, NumPy, Joblib |
| **Security** | JWT (HttpOnly cookies), Argon2/bcrypt password hashing, SHA-256 API keys |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React |
| **Testing & CI** | pytest, httpx, Vitest, Testing Library, Playwright, GitHub Actions |
| **Containers** | Docker, Docker Compose |

---

## Repository Structure

```text
apiguard/
├── app/
│   ├── main.py                  # FastAPI app, lifespan, CORS, router registration
│   ├── config.py                # pydantic-settings configuration
│   ├── database.py              # SQLAlchemy 2.x engine, SessionLocal, Base
│   ├── dependencies.py          # Auth, DB, and API-key dependencies
│   ├── models/                  # SQLAlchemy ORM models (8 tables)
│   ├── schemas/                 # Pydantic v2 request/response schemas
│   ├── routers/                 # auth, logs, ingest, anomalies, test_cases, model, stats, analytics, notifications, api_keys, preferences
│   ├── services/                # ingestion, features, anomaly, model_registry, test_generator, analytics, notification, api_key, auth, rate_limiter
│   └── ml/                      # Offline training CLI & per-user artifacts (gitignored)
├── frontend/
│   ├── src/                     # React 19 dashboard, pages, components, API client
│   ├── e2e/                     # Playwright end-to-end tests
│   └── playwright.config.ts     # Isolated E2E runner
├── scripts/
│   ├── init_db.sql              # MySQL 8 schema initialization
│   ├── seed_logs.py             # Synthetic API log seeder
│   └── run_e2e_backend.py       # Isolated E2E FastAPI server
├── tests/                       # Backend unit & integration tests (SQLite + MySQL 8)
├── docker/Dockerfile            # Backend container image (Python 3.11-slim)
├── docker-compose.yml           # Production stack (mysql + app)
├── docker-compose.test.yml      # Isolated MySQL 8 test DB (port 3307)
├── postman/                     # Postman collection
└── .github/workflows/ci.yml     # CI pipeline (SQLite, MySQL 8, Vitest, Build, Playwright)
```

---

## Local Installation & Setup

### 1. Clone and Configure Environment
```bash
git clone https://github.com/nanditha-sagar/APIGuard.git
cd APIGuard
cp .env.example .env
cp frontend/.env.example frontend/.env
```
Update `JWT_SECRET_KEY` and `DATABASE_URL` in `.env` with strong local values (never commit `.env`).

### 2. Backend Setup (Python 3.11+)
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Swagger UI is available at `http://localhost:8000/docs` and health check at `http://localhost:8000/health`.

### 3. Frontend Setup (Node.js 22.22+ / 24+)
```bash
cd frontend
npm ci
npm run dev
```
The dashboard runs at `http://localhost:5173`.

### 4. Optional: Seed Synthetic Traffic
To populate a local workspace with 2,000 reproducible synthetic logs (90% normal, 10% anomalous):
```bash
python -m scripts.seed_logs --count 2000 --anomaly-rate 0.1 --seed 42
```

---

## Docker Compose Setup & Troubleshooting

### Start the Stack (`mysql` + `app`)
```bash
cp .env.example .env
docker compose up -d --build
```
Verify container health and backend readiness:
```bash
docker compose ps
curl http://localhost:8000/health
```
Expected response:
```json
{"status": "ok", "model_loaded": false, "db": "ok"}
```

### Troubleshooting
- **Port 3306 already in use on Windows/host**: `docker-compose.yml` intentionally omits a host port mapping for `mysql` so an existing local MySQL server on port `3306` does not conflict. The `app` container connects internally via `mysql:3306`.
- **`Access denied for user 'apiguard'` on startup**: Ensure `DATABASE_URL` and `MYSQL_PASSWORD` in `.env` match the password stored when the `mysql_data` volume was first initialized.
- **Docker MySQL Test Database (Port 3307)**: `docker-compose.test.yml` exposes an isolated MySQL 8 test database on `127.0.0.1:3307` so integration tests never touch development data.
- **Persistent Data**: Database state is persisted in the `mysql_data` Docker volume and per-user ML artifacts are mounted at `./app/ml/artifacts:/app/app/ml/artifacts`.
- **Slow PyPI downloads during `docker compose build`**: The Dockerfile uses extended pip timeouts/retries (`--default-timeout=300 --retries 10`).

---

## Machine Learning & Explainability

1. **17-Feature Vector (`app/services/features.py`)**:
   - Scaled numeric features: `latency_ms`, `payload_size_bytes`, `status_code`
   - Log-transformed: `log_latency` (`log1p`), `log_payload_size` (`log1p`)
   - Binary flags: `is_error` (`status_code >= 400`), `is_server_error` (`status_code >= 500`)
   - One-hot HTTP methods: `method_GET`, `method_POST`, `method_PUT`, `method_PATCH`, `method_DELETE`
   - Cyclical time encoding: `hour_sin`, `hour_cos`
   - Contextual ratios: `endpoint_freq`, `latency_ratio_to_endpoint_avg`, `payload_size_ratio_to_endpoint_avg`
2. **Isolation Forest (`app/services/model_registry.py`)**:
   - Trained per user (`n_estimators=200`, `contamination=0.05`, `random_state=42`) on the user's own recent log window.
   - Raw anomaly scores (`-model.decision_function(X)`) are min-max normalized to `[0, 1]` using training bounds; threshold is the 95th percentile.
   - Inference always reuses the persisted `StandardScaler` (never refitted at inference time).
3. **Cold Start & Hybrid Decision**:
   - Before a user's model is trained, scoring falls back gracefully to `min(1.0, len(flags) / 5)`.
   - Final decision: `is_anomaly = model_is_anomaly OR len(flags) >= RULE_FLAG_THRESHOLD`.

---

## API Reference Summary

All API routes are prefixed with `/api/v1` (except `GET /health`):

| Area | Endpoints |
|---|---|
| **Health** | `GET /health` |
| **Auth** | `POST /api/v1/auth/signup`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me` |
| **Logs** | `POST /api/v1/logs`, `POST /api/v1/logs/batch`, `GET /api/v1/logs` |
| **External Ingest (`X-API-Key`)** | `POST /api/v1/ingest/logs`, `POST /api/v1/ingest/logs/batch` |
| **Anomalies** | `GET /api/v1/anomalies`, `GET /api/v1/anomalies/{id}`, `POST /api/v1/anomalies/{id}/generate-test-case` |
| **Test Cases** | `GET /api/v1/test-cases`, `PATCH /api/v1/test-cases/{id}` |
| **ML Model** | `POST /api/v1/model/train`, `GET /api/v1/model/status` |
| **Analytics & Stats** | `GET /api/v1/stats`, `GET /api/v1/analytics` |
| **Notifications & SSE** | `GET /api/v1/notifications`, `GET /api/v1/notifications/stream`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all` |
| **API Keys & Preferences** | `GET/POST /api/v1/api-keys`, `POST /api/v1/api-keys/{id}/revoke`, `POST /api/v1/api-keys/{id}/rotate`, `GET/PUT /api/v1/preferences` |

---

## Testing

### Backend Unit & Integration Tests (SQLite)
```bash
python -m pytest -v
```

### Backend Tests Against MySQL 8
```bash
docker compose -f docker-compose.test.yml up -d --wait
# Windows PowerShell:
$env:TEST_DATABASE_URL="mysql+pymysql://apiguard_test:apiguard_test@127.0.0.1:3307/apiguard_test"
python -m pytest -v
```

### Frontend Unit Tests, Type Check & Production Build
```bash
cd frontend
npm test
npx tsc -b
npm run build
```

### End-to-End Tests (Playwright)
```bash
cd frontend
npx playwright install chromium
npm run test:e2e
```

---

## Contributing & License

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

This project is licensed under the [MIT License](LICENSE).
