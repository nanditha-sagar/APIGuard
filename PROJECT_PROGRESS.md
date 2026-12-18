# APIGuard – Project Progress

## Phase 1: Foundation & Configuration — COMPLETE

### Completed Tasks
- **`requirements.txt`**: Updated SQLAlchemy pin to `sqlalchemy>=2.0.36,<2.1.0` (2.0.x), added `cryptography>=42.0.0`, `numpy==2.3.1`, `joblib==1.5.1`, and `pytest>=8.4.1`; verified installation via `pip install -r requirements.txt`.
- **`app/config.py`**: Removed incorrect `env_prefix="APP_"`, aligned all field names with `.env.example` / README Section 10 (`APP_NAME`, `DATABASE_URL`, `MODEL_DIR`, `RULE_FLAG_THRESHOLD`, `AUTO_GENERATE_TEST_CASES`, etc.), enabled `case_insensitive=True`, and retained backward-compatible `app_name` / `database_url` properties.
- **`app/database.py`**: Updated engine configuration to use `settings.DATABASE_URL` with SQLAlchemy 2.x APIs (`DeclarativeBase`, `sessionmaker`, `get_session()`).
- **`app/schemas/test_case.py`**: Changed `TestCaseOut.created_at` from `str` to `datetime` and used `ConfigDict(from_attributes=True)`.
- **`app/schemas/anomaly.py`**: Added `AnomalyLogSummary` nested `log` summary on `AnomalyOut` and replaced `List[Any]` with `List[TestCaseOut]` on `AnomalyDetail`.
- **`app/schemas/log.py` & `app/schemas/__init__.py`**: Added `AnomalySummary`, `LogIngestResponse`, and `PaginatedLogsResponse`.
- **`app/main.py`**: Moved `Base.metadata.create_all(bind=engine)` into a FastAPI `lifespan` context manager, updated `/health` to probe DB connectivity, removed imports of unimplemented routers (`anomalies`, `test_cases`, `model`, `stats`), and kept only existing router `logs`.
- **`app/routers/logs.py`**: Added missing imports (`Dict`, `Optional`, `datetime`, `AnomalyScore`) so `app.main` imports cleanly.

### Verification Results
- `python -m pip install -r requirements.txt` — Passed (`sqlalchemy-2.0.59`, `cryptography-51.0.1`, etc.).
- `python -c "from app.config import settings; print(settings.DATABASE_URL)"` — Passed (`mysql+pymysql://apiguard:apiguard@mysql:3306/apiguard`).
- `python -c "from app.main import app; print(app.title)"` — Passed (`APIGuard`).
- Schema validation (`TestCaseOut` with `datetime`, `AnomalyDetail`, `LogIngestResponse`, `PaginatedLogsResponse`) — Passed.

### Known Issues Noted for Phase 2+
- `api_logs` and `generated_test_cases` both define an index named `idx_status`, which causes `sqlite3.OperationalError: index idx_status already exists` when `Base.metadata.create_all` runs against SQLite (relevant for Phase 9 test DB setup).
- `uvicorn` startup against default MySQL requires a running MySQL instance (`mysql:3306`).

---

## Phase 2: Feature Engineering — COMPLETE

### Completed Tasks
- **`app/services/features.py`**:
  - Implemented all 17 features in `FEATURE_NAMES`: `latency_ms`, `log_latency`, `payload_size_bytes`, `log_payload_size`, `status_code`, `is_error`, `is_server_error`, `method_GET`, `method_POST`, `method_PUT`, `method_PATCH`, `method_DELETE`, `hour_sin`, `hour_cos`, `endpoint_freq`, `latency_ratio_to_endpoint_avg`, `payload_size_ratio_to_endpoint_avg`.
  - Separated raw feature extraction (`build_raw_feature_frame`) from scaling (`apply_scaler`).
  - Implemented `compute_endpoint_stats(df)` (avg latency, avg payload, count, freq) and `compute_global_stats(df)` (global avg + p95 + total_count).
  - Updated `_resolve_endpoint_stats()` to fall back to global averages (`freq=0.0`) for unseen endpoints and prevent division by zero using `EPSILON = 1e-6`.
  - Handled missing values, `NaN`, `inf`, and unknown HTTP methods consistently.
  - Added `set_scaler()` and `get_scaler()`, plus `fit_scaler` / `scaler` parameters on `build_feature_frame()` and `build_feature_vector()` so Phase 3's `model_registry.py` can inject a persisted `StandardScaler` without refitting during inference.

### Verification Results
- Verified 17-column output shape `(4, 17)` and exact `FEATURE_NAMES` ordering.
- Verified cyclical `hour_sin`/`hour_cos` at hours 0, 6, 12, 18.
- Verified `NaN`/`inf` sanitization and unknown method (`OPTIONS`) handling.
- Verified unseen endpoints use global averages and `endpoint_freq=0.0`.
- Verified training (`build_feature_frame`) and inference (`build_feature_vector`) produce identical feature vectors and inference does not refit `StandardScaler`.

---

## Phase 3: Model Registry — COMPLETE

### Completed Tasks
- **`app/ml/__init__.py`**: Added package marker for `python -m app.ml.train`.
- **`app/services/model_registry.py`**:
  - Implemented `ModelRegistry` class and module-level helpers (`train_model`, `load_model`, `get_model_status`, shared `registry` singleton).
  - Retrieves latest `window_size` `ApiLog` rows, builds 17 features via Phase 2 (`build_feature_frame`), fits `StandardScaler`, and trains `IsolationForest(n_estimators=200, contamination=contamination, random_state=42)`.
  - Computes raw scores `-model.decision_function(X)`, 95th-percentile threshold `(1.0 - contamination) * 100`, `score_min`, `score_max`, and `anomaly_ratio`.
  - Persists `model.joblib`, `scaler.joblib`, and `metadata.joblib` atomically via `.joblib.tmp` + `os.replace` so failed training never overwrites working artifacts.
  - Supports graceful `load()` when artifacts are missing and injects loaded `StandardScaler` into `app.services.features.set_scaler`.
- **`app/ml/train.py`**: Implemented CLI (`python -m app.ml.train --window-size ... --contamination ...`) with reliable `SessionLocal` cleanup.

### Verification Results
- `python -m app.ml.train --help` — Passed.
- Tested against SQLite in-memory `api_logs` table (25 synthetic logs) + temporary artifact directory:
  - Missing artifacts return `load() == False` and `loaded == False`.
  - Invalid `window_size`, invalid `contamination`, and insufficient logs (< 10) raise `ValueError`.
  - Training persists `model.joblib`, `scaler.joblib`, `metadata.joblib` with all required metadata fields.
  - Fresh `ModelRegistry` loads artifacts and injects scaler for consistent 17-feature inference.
  - Retraining generates a new unique `model_version`; failed retraining preserves previous working artifacts and in-memory state.

---

## Phase 4: Anomaly Detection Service — COMPLETE

### Completed Tasks
- **`app/services/anomaly.py`**:
  - Implemented `compute_flags(log, endpoint_stats, global_stats)` covering all 11 rule-based flags (`high_latency`, `extreme_latency`, `5xx_status`, `4xx_status`, `unusual_hour`, `large_payload`, `rare_endpoint`, `method_mismatch`, `high_error_rate_endpoint`, `latency_spike`, `payload_spike`).
  - Implemented `compute_db_global_stats(session)` for global latency/payload averages and p95 percentiles.
  - Implemented `score_log(session, log, ...)` integrating `ModelRegistry`, Phase 2's 17-feature `build_feature_vector()`, `-decision_function(X)` scoring, `score_min`/`score_max` normalization, threshold comparison, cold-start fallback `min(1.0, len(flags) / 5.0)`, combined `is_anomaly = model_is_anomaly or len(flags) >= RULE_FLAG_THRESHOLD`, and duplicate-safe `AnomalyScore` persistence.
- **`tests/test_anomaly.py`**:
  - Added 4 focused tests covering normal requests, all 11 rule triggers, cold-start fallback & unseen endpoints, trained Isolation Forest scoring, score normalization, no scaler refitting, and duplicate-safe DB persistence.

### Verification Results
- `python -m pytest tests/test_anomaly.py -v` — 4 passed in 4.45s.

---

## Phase 5: Test Case Generation Service — COMPLETE

### Completed Tasks
- **`app/services/test_generator.py`**:
  - Implemented deterministic flag-to-template mapping (`FLAG_TEST_SPEC`, `FLAG_PRIORITY_ORDER`) for all supported flags (`high_latency`, `extreme_latency`, `5xx_status`, `4xx_status`, `large_payload`, `unusual_hour`, `rare_endpoint`, `method_mismatch`, `high_error_rate_endpoint`, plus `latency_spike`, `payload_spike`, and ML-only fallback).
  - Implemented `select_primary_flag()`, `generate_test_case()`, `generate_test_cases_for_anomaly(..., include_secondary=...)` (with deduplication), and DB persistence helpers `create_test_cases_for_anomaly()` / `create_test_case_for_anomaly()` using `GeneratedTestCase`.
  - Strips sensitive credential/cookie headers (`Authorization`, `Cookie`, `X-API-Key`, etc.), parses JSON `payload_preview` safely, and handles missing/incomplete log fields gracefully.
  - Prevents duplicate test case generation by returning existing persisted rows for the same `anomaly_id`.
- **`tests/test_test_generator.py`**:
  - Added 12 tests covering all 9 parametrized flag mappings, primary flag selection & multi-case generation, missing log fields & sensitive header stripping, DB persistence, `anomaly.test_cases` relationship, and duplicate prevention.

### Verification Results
- `python -m pytest tests/test_test_generator.py tests/test_anomaly.py -v` — 16 passed in 9.88s.

---

## Phase 6: API Routers and Endpoint Integration — COMPLETE

### Completed Tasks
- **`app/services/ingestion.py`**: Integrated `score_log()` and `AUTO_GENERATE_TEST_CASES` auto-generation (`create_test_case_for_anomaly()`), returned `LogIngestResponse`, and fixed `ingest_logs_batch()` `BatchLogResponse` import and per-batch `anomaly_count`.
- **`app/routers/logs.py`**: Completed `POST /api/v1/logs` (201), `POST /api/v1/logs/batch` (201), and `GET /api/v1/logs` with filtering, `from`/`to` aliases, and `PaginatedLogsResponse`.
- **`app/routers/anomalies.py`**: Implemented `GET /api/v1/anomalies` (ordered by score desc, with `flag`, `endpoint`, `min_score`, `from`/`to`, pagination), `GET /api/v1/anomalies/{id}` (404 on missing), and `POST /api/v1/anomalies/{id}/generate-test-case` (201).
- **`app/routers/test_cases.py`**: Implemented `GET /api/v1/test-cases` with `status`, `priority`, `test_type`, and pagination.
- **`app/routers/model.py`**: Implemented `POST /api/v1/model/train` (422 on invalid/insufficient data) and `GET /api/v1/model/status`.
- **`app/routers/stats.py`**: Implemented `GET /api/v1/stats` (`total_logs`, `total_anomalies`, `anomaly_rate`, `top_flagged_endpoints`, `flag_distribution`, `anomalies_by_hour`).
- **`app/main.py`**: Added `load_model()` in `lifespan`, dynamic `model_loaded` in `/health`, and registered all 5 routers under `/api/v1`.
- **`tests/test_logs.py`**: Added end-to-end API integration tests covering all routers, validation errors (422), and missing resources (404).

### Verification Results
- `python -m pytest -v` — 18 passed in 4.32s (`test_anomaly.py`: 4, `test_logs.py`: 2, `test_test_generator.py`: 12).

---

## Phase 7: Testing and Quality Assurance — COMPLETE

### Completed Tasks
- **`app/services/anomaly.py`**: Fixed `score_log()` to look up `model_registry.registry` dynamically instead of holding a stale import-time reference.
- **`tests/conftest.py`**: Added shared `db_session`, `client`, and `seed_logs` fixtures with isolated SQLite in-memory DB and temporary model directory.
- **`tests/test_features.py`**: Added 4 unit tests covering 17-feature output/ordering, cyclical hour encoding, unknown HTTP methods, `NaN`/`inf` handling, unseen endpoint fallback, and empty DataFrames.
- **`tests/test_model_registry.py`**: Added 2 unit tests covering missing artifacts, parameter/data validation, training, persistence, loading, retraining version uniqueness, and rollback safety on failure.
- **`tests/test_logs.py`**: Expanded to 3 integration tests covering empty DB responses, batch > 1000 limit (422), minimal/null optional fields, and the full end-to-end flow (ingest → train → ML score → generate test case → query/stats).

### Verification Results
- `python -m pytest -v` — **25 passed in 1.28s** (`test_anomaly.py`: 4, `test_features.py`: 4, `test_logs.py`: 3, `test_model_registry.py`: 2, `test_test_generator.py`: 12).
- `python -c "from app.main import app; print('APP_OK:', app.title, 'ROUTES:', len(app.routes))"` — Passed (`APP_OK: APIGuard ROUTES: 15`).

---

## Phase 8: Synthetic Data Generation and Demo Preparation — COMPLETE

### Completed Tasks
- **`scripts/__init__.py` & `scripts/seed_logs.py`**:
  - Implemented `generate_synthetic_logs(count=2000, anomaly_rate=0.1, seed=42)` producing reproducible 90% normal / 10% anomalous traffic covering all rule categories without real credentials or PII.
  - Implemented `seed_database_direct()` (using `ingest_logs_batch` + `train_model`) and `seed_via_http()` (using `POST /api/v1/logs/batch` + `POST /api/v1/model/train`).
  - Added duplicate-seeding protection (skips if logs already exist unless `--force` is passed).
- **`README.md`**: Documented local setup, synthetic seeding, model training, anomaly/test-case inspection, and demo database reset instructions.

### Verification Results
- `python -m scripts.seed_logs --help` — Passed.
- Reproducibility & distribution check (`count=2000`, `anomaly_rate=0.1`, `seed=42`) — Passed.
- Isolated SQLite test DB seeding (`count=200`) — Passed (`accepted=200`, `rejected=0`, `anomaly_count >= 15`, `GeneratedTestCase` rows created, `model.joblib`/`scaler.joblib`/`metadata.joblib` persisted, repeated run without `--force` skipped safely).

---

## Phase 9: Dockerization and Deployment Preparation — PARTIALLY VERIFIED

### Completed Tasks
- **`docker/Dockerfile`**: Python 3.11-slim image, installs `gcc`, `default-libmysqlclient-dev`, `pkg-config`, `curl`, installs `requirements.txt`, creates non-root `appuser`, exposes port 8000, runs Uvicorn.
- **`docker-compose.yml`**: Defines `mysql:8.0` (named volume `mysql_data`, healthcheck, env-configured credentials) and `app` (`depends_on: mysql: service_healthy`, `./app/ml/artifacts` volume mount, `restart: unless-stopped`).
- **`.env.example`**: Synchronized with `MYSQL_ROOT_PASSWORD`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD` alongside `DATABASE_URL`.
- **`scripts/init_db.sql`**: Added MySQL 8 DDL reference for all 4 tables.
- **`app/main.py`**: Added `init_db_with_retry()` in `lifespan` for transient MySQL startup delays.

### Verification Results
- `docker compose config -q` — Passed (exit code 0).
- `mysql:8.0` image pulled successfully.
- `docker compose up -d --build` started building `app`, but `pip install` inside the Docker Linux VM repeatedly timed out/stalled downloading wheels from `files.pythonhosted.org` in this network environment; live container startup and MySQL volume persistence were **not** completed.

---

## Phase 10: Final Documentation and Release Readiness — COMPLETE

### Completed Tasks
- **`postman/APIGuard.postman_collection.json`**: Created Postman v2.1 collection covering all 6 folders (Health, Ingest, Query, Model, Test Cases, Stats) with `pm.test` assertions.
- **`README.md`**: Updated with architecture, tech stack, repository structure, environment config, local & Docker commands, seeding & training workflow, API endpoint reference, testing instructions, known limitations, and troubleshooting.
- **`.gitignore`**: Added `.venv/`, `venv/`, `env/` exclusions alongside `.env` and `app/ml/artifacts/*.joblib`.

### Final Validation Results
- `python -m pytest -v` — **25 passed in 1.30s** (`test_anomaly.py`: 4, `test_features.py`: 4, `test_logs.py`: 3, `test_model_registry.py`: 2, `test_test_generator.py`: 12).
- `python -c "from app.main import app; spec = app.openapi(); print('OPENAPI_PATHS:', sorted(spec['paths'].keys()))"` — All 10 OpenAPI routes registered cleanly.
- Placeholder scan (`TODO|FIXME` across `app/`, `tests/`, `scripts/`) — 0 matches.
