# OpenStack VM Deployment — Completed Successfully ✅

**Deployed at:** `http://138.26.48.154/cora`
**Date:** 2026-03-26

---

## What Was Done

### 1. VM Inspection
Connected to the VM via SSH and discovered that another app (`cohor-definition-agent`) was already running on the root domain (`/`):
- **Frontend** on port `3000`
- **Backend** on port `5000`

To avoid conflicts, we deployed our new app on the `/cora` subpath.

### 2. Frontend Configuration Updated (Local)
Two files were modified to support the new `/cora` subpath:
- **`Frontend/vite.config.js`**: Added `base: '/cora/'` so Vite builds all static asset paths relative to `/cora/`.
- **`Frontend/src/config.js`**: Updated all API endpoint URLs to dynamically prefix with the Vite base path, so `/api/refine-cohort` becomes `/cora/api/refine-cohort` automatically.

### 3. Code Transfer via rsync
The full project codebase (including the 1.2 GB SQLite database and vector store) was transferred directly from the Mac to the VM using `rsync`, excluding `.venv`, `node_modules`, `.DS_Store`, and `.git`:

```bash
rsync -avz \
  --exclude 'node_modules' --exclude '.git' \
  --exclude '.venv' --exclude '__pycache__' \
  -e "ssh -i /Users/rahulsharma/Dropbox/UAB/openStack/rahul.pem" \
  /Users/rahulsharma/Dropbox/UBRITE/Projects/cohortdefinitionassistant/ \
  ubuntu@138.26.48.154:~/cora-deployment/
```

**Total transferred:** ~2.15 GB

### 4. Docker Image Built on the VM
The Docker image was built natively on the Ubuntu 24.04 LTS VM (Linux/amd64) — no cross-platform emulation required:

```bash
cd ~/cora-deployment
docker build -t cora-datalens:latest .
```

All 29 Dockerfile steps completed successfully.

### 5. Container Started
The container was started with API keys injected directly as environment variables, bound to `127.0.0.1:8081`:

```bash
docker run -d \
  --name cora-app \
  --restart unless-stopped \
  -e OPENAI_API_KEY='...' \
  -e GOOGLE_API_KEY='...' \
  -p 127.0.0.1:8081:8080 \
  cora-datalens:latest
```

### 6. Nginx Configured for `/cora`
A new Nginx site config was created at `/etc/nginx/sites-available/cora` that:
- Keeps the existing app running on `/` (port 3000)
- Proxies `/cora/api/*` to the Flask backend (with SSE streaming support)
- Proxies `/cora/*` static assets to the gunicorn container on port 8081

Nginx was tested (`nginx -t`) and restarted successfully.

---

## Verification
```
HTTP Status: 200  ←  from http://127.0.0.1:8081/api/health
Container: cora-app  Up 3 minutes  127.0.0.1:8081->8080/tcp
```

## To Update the App in the Future
```bash
# 1. Re-sync files from your Mac
rsync -avz --exclude 'node_modules' --exclude '.git' --exclude '.venv' \
  -e "ssh -i /Users/rahulsharma/Dropbox/UAB/openStack/rahul.pem" \
  /Users/rahulsharma/Dropbox/UBRITE/Projects/cohortdefinitionassistant/ \
  ubuntu@138.26.48.154:~/cora-deployment/

# 2. Rebuild the image on the VM
ssh -i /Users/rahulsharma/Dropbox/UAB/openStack/rahul.pem ubuntu@138.26.48.154 \
  "cd ~/cora-deployment && docker build -t cora-datalens:latest . && docker restart cora-app"
```
