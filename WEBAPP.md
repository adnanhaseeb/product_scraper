# Web App Setup

This project now includes:

- `backend/app/main.py`: FastAPI API server
- `frontend/`: Node.js UI server

## 1) Start FastAPI backend

From the project root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

API health check:

- `GET http://127.0.0.1:8000/api/health`

Scrape endpoint:

- `POST http://127.0.0.1:8000/api/scrape`

## 2) Start Node.js frontend

In a second terminal:

```powershell
cd frontend
npm install
$env:API_BASE="http://127.0.0.1:8000"
npm run dev
```

Open:

- `http://localhost:3000`

## Defaults used by the web UI

- Auto mode scraping
- Fast listing enabled
- Max products: 50
- Browser mode disabled
