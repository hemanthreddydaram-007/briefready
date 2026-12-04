# BriefReady

From vague client requests to clear, evidence-backed project briefs.

> **Current Stage:** Milestone M1 — Project Foundation (frozen M0 v2.0 contract, local FastAPI + Next.js foundation, `/health` integration, and deterministic configuration/error guards). No Gemini API calls or `/api/analyze` routes are implemented in M1.

## Repository Structure

```text
briefready/
├── docs/                   # Frozen M0 v2.0 architecture, API contract, workplan, QA & acceptance docs
├── backend/                # Python + FastAPI + Pydantic v2 backend
├── frontend/               # Next.js + TypeScript + Tailwind CSS + shadcn/ui workspace
└── tests/                  # Pytest foundation & verification suites
```

## Local Development Setup

### 1. Backend (`http://localhost:8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` and set a random 32+ byte `RETRY_SNAPSHOT_HMAC_SECRET` (required for fail-closed startup validation; Gemini keys are optional in M1). Example generator:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Start the FastAPI server:

```powershell
uvicorn app.main:app --reload --port 8000
```

Health check: `GET http://localhost:8000/health` returns `{"status":"ok"}`.

### 2. Frontend (`http://localhost:3000`)

```powershell
cd frontend
npm install
Copy-Item .env.local.example .env.local
npm run dev
```

Open `http://localhost:3000`.

### 3. M1 Verification Commands

```powershell
# Backend tests (from repo root with backend venv active)
pytest tests/backend/test_m1_foundation.py

# Frontend typecheck & production build
cd frontend
npx tsc --noEmit
npm run build
```
