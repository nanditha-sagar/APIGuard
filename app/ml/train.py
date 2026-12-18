"""Offline training script for APIGuard Isolation Forest model.

Usage:
    python -m app.ml.train
    python -m app.ml.train --window-size 5000 --contamination 0.05
"""

import argparse
import json

from app.config import settings
from app.database import SessionLocal
from app.services.model_registry import train_model


def main() -> None:
    parser = argparse.ArgumentParser(description="Train APIGuard Isolation Forest model.")
    parser.add_argument(
        "--window-size",
        type=int,
        default=settings.MODEL_TRAIN_WINDOW,
        help="Number of latest logs to train on.",
    )
    parser.add_argument(
        "--contamination",
        type=float,
        default=settings.MODEL_CONTAMINATION,
        help="Expected anomaly contamination ratio in (0.0, 0.5].",
    )
    args = parser.parse_args()

    session = SessionLocal()
    try:
        result = train_model(
            session=session,
            window_size=args.window_size,
            contamination=args.contamination,
        )
        print("Training completed successfully:")
        print(json.dumps(result, indent=2))
    finally:
        session.close()


if __name__ == "__main__":
    main()
