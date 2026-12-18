"""Isolated backend runner for Playwright E2E tests (supports SQLite or E2E_DATABASE_URL MySQL 8)."""

import os
from pathlib import Path
import shutil
import sys

E2E_DB_URL = os.environ.get("E2E_DATABASE_URL", "").strip()
E2E_MODEL_DIR = Path("e2e_artifacts").resolve()
if E2E_MODEL_DIR.exists():
    shutil.rmtree(E2E_MODEL_DIR)

if E2E_DB_URL:
    os.environ["DATABASE_URL"] = E2E_DB_URL
else:
    e2e_db_path = Path("e2e_test.db").resolve()
    if e2e_db_path.exists():
        e2e_db_path.unlink()
    os.environ["DATABASE_URL"] = f"sqlite:///{e2e_db_path.as_posix()}"

os.environ["MODEL_DIR"] = str(E2E_MODEL_DIR)
os.environ["JWT_SECRET_KEY"] = "e2e-test-only-jwt-secret-key-at-least-32-chars"
os.environ["AUTO_TRAIN_ENABLED"] = "true"
os.environ["AUTO_TRAIN_MIN_LOGS"] = "15"
os.environ["AUTO_RETRAIN_INTERVAL"] = "10"
os.environ["CORS_ALLOWED_ORIGINS"] = "http://127.0.0.1:5174,http://localhost:5174,http://localhost:5173"

from sqlalchemy import Integer, text
import uvicorn

from app.database import Base, engine
import app.main as main_mod
from app.models.test_case import GeneratedTestCase

if E2E_DB_URL.startswith("mysql"):
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for tbl in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f"DROP TABLE IF EXISTS `{tbl.name}`"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
else:
    tc_idx = next(idx for idx in GeneratedTestCase.__table__.indexes if idx.name == "idx_status")
    tc_idx.name = "idx_tc_status"
    for tbl in Base.metadata.sorted_tables:
        if "id" in tbl.c:
            tbl.c.id.type = Integer()


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    uvicorn.run(main_mod.app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
