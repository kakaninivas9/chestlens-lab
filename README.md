# ChestLens Lab

**ChestLens Lab** is an educational research application for uploading chest X-ray images, running a trained PyTorch pneumonia classification model, and reviewing saved results.

> **Important Disclaimer:** ChestLens Lab is built strictly for **educational and research exploration**. It is **not** a medical device and must **not** be used for clinical diagnosis or patient care. Model scores reflect statistical patterns in training data, not diagnostic certainty.

---

## Architecture

- **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS (navy-and-teal workspace, role-aware UI, drag-and-drop batch upload up to 20 JPG/PNG images, zoom/invert preview, adjustable threshold, searchable history, CSV export, and admin inbox).
- **Backend (`backend/`)**: FastAPI + SQLAlchemy 2.0 + Alembic migrations + JWT authentication + rate limiting + Pillow server-side image validation + PyTorch inference.
- **Database**: PostgreSQL (metadata, users, consent timestamps, model versions, prediction results).
- **Object Storage**: Private S3-compatible storage (MinIO in local Docker Compose, or AWS S3 / Cloudflare R2 in production). Images are streamed through authenticated FastAPI endpoints—never via public bucket URLs.
- **Machine Learning (`ml/`)**: Standalone PyTorch training and evaluation scripts (`train.py`, `evaluate.py`) with patient-level splitting and shared preprocessing (`backend/app/ml/preprocess.py`).

---

## Quick Start with Docker Compose

1. **Copy the environment template and set your own secrets:**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and fill in `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `S3_ACCESS_KEY_ID`, and `S3_SECRET_ACCESS_KEY` (and optionally `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD`).

2. **Start all services (PostgreSQL, MinIO, FastAPI backend, React frontend):**
   ```bash
   docker compose up --build
   ```

3. **Open the application:**
   - Web UI: `http://localhost:3000`
   - API Docs (FastAPI): `http://localhost:8000/docs`
   - MinIO Console: `http://localhost:9001`

---

## Local Development (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm test
npm run dev
```
Open `http://localhost:5173`.

---

## Training & Evaluating a PyTorch Model

Training is intentionally separated from the public web server in `ml/`. See [ml/DATASET.md](ml/DATASET.md) for dataset licensing, manifest format, class mapping, and limitations.

1. Prepare a CSV manifest with `image_path,label,patient_id` columns (see `ml/DATASET.md`).
2. Train with patient-level splitting (prevents data leakage):
   ```bash
   python ml/train.py --manifest path/to/manifest.csv --data-dir path/to/images --output-dir ml/artifacts --pretrained --epochs 10
   ```
3. Evaluate on the held-out patient test split (reports Precision, Recall, F1, ROC-AUC, and Confusion Matrix):
   ```bash
   python ml/evaluate.py --checkpoint ml/artifacts/chestlens-resnet18-v1.pt --test-split ml/artifacts/test_split.json --data-dir path/to/images
   ```
4. Mount the checkpoint in `.env`:
   ```env
   MODEL_CHECKPOINT_PATH=/app/models/chestlens-resnet18-v1.pt
   MODEL_VERSION=chestlens-resnet18-v1
   ```
   If `MODEL_CHECKPOINT_PATH` is unset or missing, the app clearly displays **"Model not configured"** and disables prediction rather than generating fake scores.

---

## Production Deployment Checklist

- Use managed PostgreSQL and a private S3-compatible bucket (block all public access).
- Set a strong random `JWT_SECRET_KEY` and HTTPS-only `CORS_ORIGINS`.
- Place TLS/HTTPS termination (e.g., Nginx, Caddy, or cloud load balancer) in front of the frontend and backend.
- Run `alembic upgrade head` on deployment (included in `backend/Dockerfile` entrypoint).

---

## Implemented vs. External Requirements

- **Implemented in this repository**: Full React/TypeScript/Tailwind UI, FastAPI backend, JWT auth & user/admin RBAC, 20-image batch upload with server-side validation, consent tracking, S3-compatible private storage client, PostgreSQL schema & Alembic migrations, batch inference with cancellation/timeouts, `"Model not configured"` safeguard, deletion workflow, ML training/evaluation scripts with patient-level splits, and automated backend + frontend tests.
- **Requires your external setup**: A licensed chest X-ray dataset for training, a trained `.pt` checkpoint file (no weights are bundled), real PostgreSQL/S3 credentials in `.env`, and Docker/cloud hosting infrastructure.
