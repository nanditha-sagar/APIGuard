# Contributing to APIGuard

Thank you for your interest in contributing to **APIGuard**! Whether you are fixing a bug, improving documentation, or proposing a new feature, this guide will help you get started.

## Development Setup

### Prerequisites
- Python 3.11+ (tested on 3.11 in Docker and 3.13 locally)
- Node.js 20+ and npm
- Docker & Docker Compose (optional, recommended for MySQL 8 integration)

### Local Backend Setup
```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

### Local Frontend Setup
```bash
cd frontend
npm ci
cp .env.example .env
npm run dev
```

## Running Tests

Before opening a pull request, please ensure all checks pass:

```bash
# Backend unit & integration tests (SQLite)
python -m pytest -v

# Backend tests against MySQL 8 (requires MySQL 8 test container on port 3307)
docker compose -f docker-compose.test.yml up -d --wait
$env:TEST_DATABASE_URL="mysql+pymysql://apiguard_test:apiguard_test@127.0.0.1:3307/apiguard_test"
python -m pytest -v

# Frontend unit tests, TypeScript check, and production build
cd frontend
npm test
npx tsc -b
npm run build

# Playwright end-to-end tests
npm run test:e2e
```

## Coding Standards

- **Backend**: Follow PEP 8, use type annotations, keep Pydantic v2 schemas and SQLAlchemy 2.x patterns consistent, and enforce per-user (`user_id`) isolation on all user-owned resources.
- **Frontend**: Use TypeScript strict mode, keep API calls centralized in `frontend/src/api/`, and ensure loading/empty/error states are handled cleanly.
- **Security**: Never commit `.env` files, real API keys, JWT secrets, or model artifacts containing user data.

## Pull Request Process

1. Fork the repository and create a feature branch from `main` (e.g. `feat/export-anomalies` or `fix/rate-limit-header`).
2. Add or update unit/integration tests for your changes.
3. Update `README.md` or `.env.example` if you add configuration or endpoints.
4. Ensure CI passes and keep your diff focused and well-described.
