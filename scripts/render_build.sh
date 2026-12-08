#!/usr/bin/env bash
# Build step for Render (see render.yaml). The free tier has no persistent disk, so the demo database
# and trained models are created here, during the build, and shipped with the deploy.
set -euo pipefail
cd "$(dirname "$0")/.."

pip install --upgrade pip
pip install -r backend/requirements.txt

python scripts/seed_demo_data.py --reset
python scripts/train_models.py
python scripts/generate_forecasts.py
