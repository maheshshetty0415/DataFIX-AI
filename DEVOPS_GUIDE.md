# DataFix AI — DevOps Implementation & Architecture Guide

> **Autonomous Data Quality & Repair Engine**
> End-to-End DevOps Integration using **Git & GitHub**, **Docker**, **Docker Compose**, **GitHub Actions CI/CD**, and **Docker Hub**.

---

## 1. Project Overview

**DataFix AI** is a full-stack data engineering platform that detects missing values, exact/near duplicates, formatting errors, inconsistencies, future-date business-rule violations, and multivariate anomalies (IQR, MAD Modified Z-score, Isolation Forest), while providing non-destructive automated and human-in-the-loop repair workflows with immutable audit trails and certified CSV/Excel/PDF exports.

This DevOps upgrade containerizes the existing Next.js 14 frontend and FastAPI/SQLite backend, automates testing and container builds via GitHub Actions, publishes versioned images to Docker Hub, and provides reproducible multi-container orchestration with persistent storage.

---

## 2. Objectives

1. Enforce reproducible **Version Control** (`main`, `development`, `feature/*` branches) and strict secret/artifact exclusions via `.gitignore`.
2. Package frontend and backend independently using **multi-stage Dockerfiles** with non-root users, layer caching, and health checks.
3. Orchestrate multi-container execution, internal bridge networking, and persistent storage via **Docker Compose** (`compose.yaml` and `compose.production.yaml`).
4. Automate TypeScript checks, Next.js builds, isolated Pytest integration tests, Docker smoke tests, image publishing, and server deployment via **GitHub Actions** (`.github/workflows/ci-cd.yml`).
5. Distribute versioned production images (`latest` + Git commit SHA) through **Docker Hub**.

---

## 3. Existing Application Architecture

| Component | Technology | Responsibility |
|---|---|---|
| **Frontend Web Client** | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, Recharts | Dashboard, Upload, Analysis, AI Repair Centre, Before & After Comparison, Audit History, Export UI |
| **Server-Side API Proxy** | Next.js `src/middleware.ts` & `next.config.js` | Forwards browser `/api/*` requests to the backend without exposing internal Docker hostnames to the client |
| **Backend API Engine** | Python 3.11, FastAPI, Uvicorn, Pandas, NumPy, Scikit-learn, ReportLab | Ingestion, 5-layer defect detection, quality scoring, non-destructive repairs, validation, PDF/CSV/Excel exports |
| **Relational Storage** | SQLite + SQLAlchemy 2.0 | Persists `Dataset`, `Issue`, and `AuditLog` metadata |
| **File Storage** | Local directories (`uploads/`, `cleaned/`, `reports/`) | Immutable original uploads, working cleaned copies, and exported artifacts |

---

## 4. DevOps Architecture

```mermaid
flowchart LR
    Dev["Developer (VS Code / PowerShell)"] -->|"git push (feature / development / main)"| GH["GitHub Repository (maheshshetty0415/DataFIX-AI)"]
    GH -->|"Triggers workflow"| GHA["GitHub Actions CI/CD"]

    subgraph CI["CI & Verification"]
        GHA --> FE_CI["Frontend CI: npm ci, tsc, next build"]
        GHA --> BE_CI["Backend CI: Pytest (Isolated Temp DB)"]
        FE_CI --> Smoke["Docker Build & Compose Smoke Test"]
        BE_CI --> Smoke
    end

    Smoke -->|"Push to main (with Secrets)"| DH["Docker Hub Registry (<username>/datafix-frontend & datafix-backend)"]
    DH -->|"docker compose -f compose.production.yaml pull & up -d"| Server["Production / Evaluation Host"]

    subgraph Runtime["Docker Compose Stack (Bridge Network: datafix-network)"]
        Browser["User Browser (http://localhost:3000)"] -->|"HTTP :3000 (/api/*)"| FE["datafix-frontend (Port 3000)"]
        FE -->|"http://datafix-backend:8000/api/*"| BE["datafix-backend (Port 8000)"]
        BE --> V1[("datafix_db:/app/data/datafix.db")]
        BE --> V2[("datafix_uploads:/app/backend/uploads")]
        BE --> V3[("datafix_cleaned:/app/backend/cleaned")]
        BE --> V4[("datafix_reports:/app/backend/reports")]
    end
```

---

## 5. Git and GitHub Implementation

### Branching Workflow

| Branch | Purpose | CI/CD Behavior |
|---|---|---|
| `main` | Stable, production-ready codebase | Runs full CI + Docker smoke test + Docker Hub publish + CD deploy (if configured) |
| `development` | Integration branch for tested features | Runs Frontend CI + Backend Pytest + Docker build/smoke test |
| `feature/<name>` | Individual feature or bug-fix branches | Merged via Pull Request into `development` (PRs trigger CI without publishing images) |

### Excluded Files (`.gitignore`)
- Dependencies & build caches: `node_modules/`, `.next/`, `out/`, `__pycache__/`, `.pytest_cache/`, `venv/`, `.venv/`
- Secrets & local env files: `.env`, `.env.*`, `backend/.env`, `frontend/.env`, `*.pem`, `*.key`, `*credentials*` (while preserving `.env.example` and `backend/.env.example`)
- Runtime data: `*.db`, `*.sqlite`, `backend/uploads/*`, `backend/cleaned/*`, `backend/reports/*` (while preserving `backend/sample_data/sample_customers.csv` and `tests/fixtures/`)

### Essential Git Commands Reference (PowerShell)

```powershell
# 1. Initialize a repository (already initialized for this project)
git init -b main

# 2. Check repository status and branches
git status
git branch -a

# 3. Create and switch to the development branch
git branch development
git checkout development

# 4. Create a feature branch from development
git checkout -b feature/devops-enhancements

# 5. Stage and commit changes
git add .
git commit -m "Describe your change clearly"

# 6. Pull latest updates from remote before merging
git pull origin development

# 7. Merge a feature branch back into development (or development into main)
git checkout development
git merge feature/devops-enhancements

# 8. Push branch changes to GitHub
git push -u origin development
```

---

## 6. Docker Architecture

DataFix AI separates the web tier and API tier into two independent containers:
- **`datafix-frontend`** (`frontend/Dockerfile`): Multi-stage Node.js 20 Alpine image running Next.js standalone production server on port `3000`.
- **`datafix-backend`** (`backend/Dockerfile`): Multi-stage Python 3.11 Slim image running FastAPI + Uvicorn on `0.0.0.0:8000`.

---

## 7. Dockerfile Instructions Explained

### `frontend/Dockerfile`
1. `FROM node:20-alpine AS deps`: Installs `npm ci` dependencies from `package-lock.json` for deterministic builds.
2. `FROM node:20-alpine AS builder`: Copies `node_modules` and source, sets `NEXT_OUTPUT_STANDALONE=true`, and compiles Next.js production artifacts (`npm run build`).
3. `FROM node:20-alpine AS runner`: Creates non-root user `nextjs` (UID 1001), copies only `.next/standalone` and `.next/static`, exposes port `3000`, configures `HEALTHCHECK`, and runs `node server.js`.

### `backend/Dockerfile`
1. `FROM python:3.11-slim AS builder`: Creates an isolated `/opt/venv` virtual environment and installs `requirements.txt`.
2. `FROM python:3.11-slim AS runtime`: Copies `/opt/venv`, creates non-root user `appuser` (UID 1000), pre-creates writable storage directories (`/app/data`, `/app/backend/uploads`, `/app/backend/cleaned`, `/app/backend/reports`), copies application code into `/app/backend` (preserving `backend.*` package imports), exposes port `8000`, adds a Python `HEALTHCHECK` against `/api/health`, and launches `uvicorn backend.main:app --host 0.0.0.0 --port 8000`.

---

## 8. Docker Image Layers & Caching

- Both Dockerfiles copy **dependency manifests first** (`package.json`/`package-lock.json` and `requirements.txt`) before copying application source code.
- When you modify a `.tsx` or `.py` file without changing dependencies, Docker reuses the cached dependency layers, reducing rebuild time from minutes to seconds.
- `.dockerignore` files exclude `node_modules/`, `.next/`, `__pycache__/`, `.env`, local SQLite `.db` files, and user uploads so sensitive or bloated files never enter image layers.

---

## 9. Docker Containers (Standalone Build & Run)

```powershell
# Build backend image
docker build -t datafix-backend:local ./backend

# Build frontend image
docker build -t datafix-frontend:local --build-arg BACKEND_URL=http://datafix-backend:8000 ./frontend

# List built images
docker images
```

---

## 10. Docker Compose (`compose.yaml` & `compose.production.yaml`)

`compose.yaml` builds and orchestrates both services locally; `compose.production.yaml` pulls pre-built images from Docker Hub.

```powershell
# Copy environment template if customizing ports or credentials
Copy-Item .env.example .env

# Build and start all services in foreground
docker compose up --build

# Start in detached background mode
docker compose up -d --build

# Inspect container status and health checks
docker compose ps

# Stream live logs
docker compose logs -f

# Stop containers cleanly WITHOUT deleting persistent data
docker compose down
```

> **IMPORTANT:** Never run `docker compose down -v` during normal restarts or upgrades — `-v` permanently deletes named Docker volumes (`datafix_db`, `datafix_uploads`, `datafix_cleaned`, `datafix_reports`).

---

## 11. Docker Networking

- Both services attach to a dedicated Docker bridge network named **`datafix-network`**.
- **Container-to-Container Communication**: `datafix-frontend` reaches `datafix-backend` via Docker internal DNS: `http://datafix-backend:8000`.
- **Browser Requests**: Your browser **never** calls `datafix-backend:8000` directly. The Next.js UI makes relative `/api/...` calls to `http://localhost:3000/api/...`, and `frontend/src/middleware.ts` rewrites them server-side to `http://datafix-backend:8000/api/...`.
- **Startup Dependency**: `datafix-frontend` uses `depends_on: datafix-backend: condition: service_healthy` so the UI only starts after FastAPI and SQLite pass `/api/health`.

---

## 12. Docker Volumes & Safe Local Data Migration

### Persistent Named Volumes

| Volume Name | Container Mount Path | Purpose |
|---|---|---|
| `datafix_db` | `/app/data` | SQLite database (`datafix.db`) containing `datasets`, `issues`, and `audit_log` |
| `datafix_uploads` | `/app/backend/uploads` | Immutable original CSV/Excel files uploaded by users |
| `datafix_cleaned` | `/app/backend/cleaned` | Non-destructive cleaned working CSV datasets |
| `datafix_reports` | `/app/backend/reports` | Generated reports and exported artifacts |

### Safe Backup & Migration Procedure (Existing Local Data -> Docker Volumes)

Before migrating existing local data into Docker volumes, always create a timestamped backup:

```powershell
# Step 1: Backup existing local database and files
$backupDir = "C:\Users\MaheshNew\datafix_backup_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
New-Item -ItemType Directory -Path $backupDir -Force
Copy-Item ".\backend\datafix.db" "$backupDir\backend_datafix.db" -ErrorAction SilentlyContinue
Copy-Item ".\datafix.db" "$backupDir\root_datafix.db" -ErrorAction SilentlyContinue
Copy-Item ".\backend\uploads" "$backupDir\uploads" -Recurse -ErrorAction SilentlyContinue
Copy-Item ".\backend\cleaned" "$backupDir\cleaned" -Recurse -ErrorAction SilentlyContinue

# Step 2: Initialize volumes once (stop right after creation)
docker compose up -d
docker compose stop

# Step 3: Copy backed-up SQLite DB and uploads into Docker named volumes using a helper Alpine container
docker run --rm -v datafix_db:/target -v "${backupDir}:/backup" alpine sh -c "cp /backup/root_datafix.db /target/datafix.db && chown 1000:1000 /target/datafix.db"
docker run --rm -v datafix_uploads:/target -v "${backupDir}\uploads:/backup" alpine sh -c "cp -r /backup/. /target/ && chown -R 1000:1000 /target"
docker run --rm -v datafix_cleaned:/target -v "${backupDir}\cleaned:/backup" alpine sh -c "cp -r /backup/. /target/ && chown -R 1000:1000 /target"

# Step 4: Start the stack again
docker compose up -d
```

*(Existing local `datafix.db`, `backend/uploads/`, and `backend/cleaned/` remain untouched on disk as your original local environment.)*

---

## 13. Docker Hub Registry

### Repository Setup & Token Creation
1. Create a free account at [hub.docker.com](https://hub.docker.com/).
2. Create two repositories under your username (`<dockerhub-username>`):
   - `<dockerhub-username>/datafix-frontend`
   - `<dockerhub-username>/datafix-backend`
3. Generate an Access Token:
   - Go to **Account Settings** -> **Personal access tokens** -> **Generate new token**.
   - Grant **Read & Write** permissions and copy the token safely.

### Manual Build, Tag, Push & Pull Commands (PowerShell)

```powershell
# Log in using your Docker Hub username and access token
docker login -u <dockerhub-username>

# Build & tag images
docker build -t <dockerhub-username>/datafix-backend:latest -t <dockerhub-username>/datafix-backend:v1.0.0 ./backend
docker build -t <dockerhub-username>/datafix-frontend:latest -t <dockerhub-username>/datafix-frontend:v1.0.0 --build-arg BACKEND_URL=http://datafix-backend:8000 ./frontend

# Push to Docker Hub
docker push <dockerhub-username>/datafix-backend:latest
docker push <dockerhub-username>/datafix-backend:v1.0.0
docker push <dockerhub-username>/datafix-frontend:latest
docker push <dockerhub-username>/datafix-frontend:v1.0.0

# Pull and run published images on any machine using compose.production.yaml
$env:DOCKERHUB_USERNAME="<dockerhub-username>"
$env:IMAGE_TAG="latest"
docker compose -f compose.production.yaml pull
docker compose -f compose.production.yaml up -d
```

---

## 14. GitHub Actions

Workflow file: `.github/workflows/ci-cd.yml`

### Pipeline Architecture Diagram

```mermaid
flowchart TD
    Trigger["Trigger: PR / Push (development, main) / workflow_dispatch"] --> Stage1["Stage 1: Checkout, Node 20 & Python 3.11 Setup"]
    Stage1 --> FE["Stage 2A: Frontend CI (npm ci, tsc, next build)"]
    Stage1 --> BE["Stage 2B: Backend CI (Pytest Isolated Suite)"]
    FE --> Gate1{"All CI Checks Pass?"}
    BE --> Gate1
    Gate1 -- "No" --> Stop["Pipeline Fails & Stops"]
    Gate1 -- "Yes" --> Stage3["Stage 3: Docker Build, Compose Config & Smoke Tests"]
    Stage3 --> CleanCI["Cleanup Temporary CI Containers & Test Volumes"]
    CleanCI --> Gate2{"Branch == main AND Secrets Configured?"}
    Gate2 -- "Pull Request / development" --> DoneCI["CI Complete (No Publish)"]
    Gate2 -- "Yes" --> Stage4["Stage 4: Login & Push to Docker Hub (SHA + latest)"]
    Stage4 --> Gate3{"Deploy Server Secrets Configured?"}
    Gate3 -- "No" --> DonePub["Images Published (Deploy Skipped)"]
    Gate3 -- "Yes" --> Stage5["Stage 5: SSH Deploy + Health Check"]
    Stage5 --> Health{"Health Check Passes?"}
    Health -- "Yes" --> Success["Deployment Live & Tag Recorded"]
    Health -- "No" --> Rollback["Automatic Rollback to Previous Image Tag"]
```

### Required GitHub Secrets
Go to **GitHub Repository -> Settings -> Secrets and variables -> Actions -> New repository secret**:

| Secret Name | Required For | Value |
|---|---|---|
| `DOCKERHUB_USERNAME` | Stage 4 (Docker Hub Push) | Your Docker Hub username |
| `DOCKERHUB_TOKEN` | Stage 4 (Docker Hub Push) | Docker Hub Personal Access Token |
| `DEPLOY_HOST` | Stage 5 (CD Server) | Public IP or hostname of target VM |
| `DEPLOY_USER` | Stage 5 (CD Server) | SSH username (e.g. `ubuntu`) |
| `DEPLOY_SSH_KEY` | Stage 5 (CD Server) | Private SSH key matching server `authorized_keys` |
| `DEPLOY_PORT` | Stage 5 (Optional) | SSH port (defaults to `22`) |

---

## 15. Continuous Integration (CI)

- **Frontend CI (`ci-frontend`)**: Runs `npm ci`, `npm run typecheck` (`tsc --noEmit`), lint checks (if ESLint config exists), and `NEXT_OUTPUT_STANDALONE=true npm run build`.
- **Backend CI (`ci-backend`)**: Installs `backend/requirements.txt` + `tests/requirements.txt` and executes `pytest tests/test_api_integration.py -v` against temporary isolated storage (`tempfile.mkdtemp`).

---

## 16. Continuous Deployment (CD)

- Executes **only** after `ci-frontend`, `ci-backend`, `docker-build-and-smoke`, and `publish-docker-images` succeed on `main`.
- Uploads `compose.production.yaml` to `~/datafix-ai/`, sets `IMAGE_TAG=${{ github.sha }}`, pulls the newly built images, restarts containers (`up -d` — preserving all named volumes), and verifies `http://127.0.0.1:8000/api/health` and `http://127.0.0.1:3000`.

---

## 17. Automated Testing

All automated tests live in `tests/` and use `tests/conftest.py` to spin up an isolated temporary directory and temporary SQLite database:

```powershell
# Run full Pytest integration suite locally (never modifies real datafix.db or uploads)
python -m pytest
```

Verified scenarios:
- Backend `/api/health` & `/` readiness
- CSV upload & zero-false-positive clean baseline check
- Excel (`.xlsx`) upload & profiling
- Detection pipeline (missing values, strict non-fabrication enforcement returning HTTP 400 on missing email, exact duplicates, near duplicates, future dates, statistical anomalies)
- Safe auto-repair & idempotency verification
- Manual repair rejection
- Dataset validation & Before/After comparison
- Audit log retrieval
- Exports: CSV, Excel (`.xlsx`), PDF (`%PDF`), Audit CSV
- Dashboard aggregate `/api/stats`
- Isolated dataset deletion & physical file cleanup

---

## 18. Deployment Procedure (Production Server)

1. Provision a Linux VM (e.g., Ubuntu 22.04) with Docker & Docker Compose plugin installed (`docker compose version`).
2. Open TCP ports `3000` (Frontend) and `8000` (Backend, optional if proxied).
3. Add `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, `DOCKERHUB_USERNAME`, and `DOCKERHUB_TOKEN` in GitHub Repository Secrets.
4. Merge `development` into `main` and push:
   ```powershell
   git checkout main
   git merge development
   git push origin main
   ```
5. GitHub Actions automatically runs CI, publishes `<username>/datafix-frontend:<sha>` and `<username>/datafix-backend:<sha>`, deploys to the VM, and verifies container health.

---

## 19. Rollback Procedure

### Automatic Rollback (in CI/CD)
If post-deployment health checks fail within 60 seconds, Stage 5 reads `.current_image_tag` on the server and automatically runs `IMAGE_TAG=$PREVIOUS_TAG docker compose -f compose.production.yaml up -d`.

### Manual Rollback (PowerShell / SSH)
```bash
cd ~/datafix-ai
export DOCKERHUB_USERNAME="<dockerhub-username>"
export IMAGE_TAG="<previous-working-git-sha>"
docker compose -f compose.production.yaml pull
docker compose -f compose.production.yaml up -d
```
Because SQLite and uploaded datasets live in named volumes (`datafix_db`, `datafix_uploads`, `datafix_cleaned`), rolling back application containers preserves all user data.

---

## 20. Troubleshooting

| Issue | Likely Cause | Fix |
|---|---|---|
| `docker` command not found in PowerShell | Docker Desktop is not installed or not in `PATH` | Install [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/), enable WSL 2 backend, and restart terminal |
| Frontend container cannot reach backend | Running browser directly to `datafix-backend:8000` or missing `BACKEND_URL` | Ensure `BACKEND_URL=http://datafix-backend:8000` is set in `compose.yaml` and UI calls `/api/*` |
| SQLite `attempt to write a readonly database` | Volume directory permission mismatch | Run `docker compose build --no-cache datafix-backend` so `chown 1000:1000 /app/data` initializes cleanly |
| Local `npm run dev` points to wrong backend | `BACKEND_URL` not set | Middleware defaults to `http://localhost:8000` in `development`; verify FastAPI is running on port `8000` |
| Missing datasets after container restart | Used `docker compose down -v` | Use `docker compose down` (without `-v`) to retain named volumes |

---

## Academic Evaluation — How to Demonstrate All 5 DevOps Concepts

1. **Git & GitHub**: Run `git log --oneline --graph --all`, `git branch -a`, and show `.gitignore` plus `main` vs `development` branch structure on GitHub.
2. **Docker**: Walk through multi-stage `frontend/Dockerfile` and `backend/Dockerfile`, non-root users (`nextjs`, `appuser`), `.dockerignore`, and run `docker build` / `docker images`.
3. **Docker Compose**: Run `docker compose up -d --build`, inspect `docker compose ps` (healthy status), demonstrate `/api/*` bridge communication in the live UI, then run `docker compose down` and `docker compose up -d` to prove uploaded datasets persist across restarts via named volumes.
4. **GitHub Actions CI/CD**: Show `.github/workflows/ci-cd.yml` and GitHub Actions logs displaying Stage 1 (Checkout), Stage 2 (`tsc`, `next build`, `pytest`), Stage 3 (Compose smoke tests), Stage 4 (Docker Hub push), and Stage 5 (CD with rollback).
5. **Docker Hub**: Show `<dockerhub-username>/datafix-frontend` and `<dockerhub-username>/datafix-backend` repositories on Docker Hub with `latest` and commit SHA tags, and demonstrate `compose.production.yaml`.
