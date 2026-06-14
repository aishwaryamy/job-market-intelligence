# Setup Guide — Job Market Intelligence Agent

Follow these steps exactly. Every command is copy-pasteable.

---

## Prerequisites

Make sure you have:
- Python 3.11+  →  `python --version`
- Node 18+      →  `node --version`
- Docker        →  `docker --version`
- Git           →  `git --version`

---

## Step 1 — Clone your repo and set up git

```bash
# After creating the repo on GitHub (empty, no README):
git clone https://github.com/YOUR_USERNAME/job-market-intelligence.git
cd job-market-intelligence
```

Or if you're starting from this folder:
```bash
cd job-market-intelligence
git init
git remote add origin https://github.com/YOUR_USERNAME/job-market-intelligence.git
```

---

## Step 2 — Environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in:
```
ANTHROPIC_API_KEY=sk-ant-your-key-here
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/jobmarket
```

Get your Anthropic API key at: https://console.anthropic.com

---

## Step 3 — Start PostgreSQL with pgvector (Docker)

```bash
docker compose up db -d
```

Verify it's running:
```bash
docker ps
# Should show: pgvector/pgvector:pg16 ... Up
```

---

## Step 4 — Backend setup

```bash
cd backend

# Create virtual environment
python -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install sentence-transformers for embeddings
pip install sentence-transformers
```

---

## Step 5 — Run the ingestion pipeline

This seeds your database with real job postings. Run it BEFORE starting the API.

```bash
# Still inside backend/ with .venv active
cd ..
python scripts/ingest.py
```

Expected output:
```
[1/4] Scraping data sources...
  HN: 120 postings
  Company boards: 340 postings
  Total: 460 postings
[2/4] Extracting skills with Claude...
[3/4] Storing in database + building knowledge graph...
[4/4] Generating embeddings for semantic search...
=== Ingestion Complete ===
  Jobs indexed:      460
  Skills extracted:  280
  Companies tracked: 18
```

Takes about 5–15 minutes depending on your internet speed and API response times.

---

## Step 6 — Start the backend API

```bash
cd backend
source .venv/bin/activate
uvicorn main:app --reload --port 8000
```

Open http://localhost:8000/docs — you should see the FastAPI Swagger UI.

Test the health endpoint:
```bash
curl http://localhost:8000/api/health
# → {"status":"ok"}

curl http://localhost:8000/api/stats
# → {"total_jobs":460,"total_skills":280,"total_companies":18}
```

---

## Step 7 — Start the frontend

Open a new terminal tab:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

You should see the upload page. Drop your resume PDF in and click "Analyze".

---

## Step 8 — Push to GitHub

```bash
# From project root
git add .
git commit -m "feat: initial project setup — scraper, LangGraph agent, FastAPI, React dashboard"
git push -u origin main
```

After this, every new piece you build:
```bash
git add .
git commit -m "feat: describe what you added"
git push
```

---

## Troubleshooting

**"Cannot connect to database"**
→ Make sure Docker is running: `docker compose up db -d`

**"No skills in DB yet"**
→ Run `python scripts/ingest.py` first

**"PDF appears to be empty"**
→ Some PDFs are image-based (scanned). Try a text-based PDF. 
  You can test with any text resume.

**Frontend shows "Analysis failed"**
→ Check backend is running on port 8000: `curl http://localhost:8000/api/health`

**Anthropic API errors**
→ Check your API key in `.env` and make sure you have credits

---

## Project structure recap

```
job-market-intelligence/
├── backend/
│   ├── app/
│   │   ├── agents/       ← LangGraph nodes (4 nodes)
│   │   ├── api/          ← FastAPI routes
│   │   ├── db/           ← Models, queries, connection
│   │   ├── scrapers/     ← HN + Greenhouse/Lever scrapers
│   │   └── utils/        ← Skill extractor (Claude), embeddings
│   ├── main.py           ← FastAPI app entry point
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── App.jsx       ← Main dashboard (upload + results)
│       └── api/client.js ← API calls
├── scripts/
│   └── ingest.py         ← One-click data ingestion
├── docker-compose.yml    ← PostgreSQL + pgvector
└── .env.example
```

---

## Next steps after it's working

1. Add more companies to `backend/app/scrapers/company_scraper.py` (the `TARGET_COMPANIES` list)
2. Add an RSS blog scraper for engineering blogs (Medium, Substack, company blogs)
3. Add a cron job to re-ingest weekly (APScheduler or Render cron)
4. Add user authentication to store analyses per user
5. Deploy to Render (see deploy instructions below)

---

## Deploy to Render

1. Push your code to GitHub
2. Go to https://render.com → New → Web Service
3. Connect your GitHub repo
4. Backend service:
   - Root dir: `backend`
   - Build command: `pip install -r requirements.txt && pip install sentence-transformers`
   - Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - Add env vars: `ANTHROPIC_API_KEY`, `DATABASE_URL` (from Render's PostgreSQL)
5. Frontend: New → Static Site
   - Root dir: `frontend`
   - Build command: `npm install && npm run build`
   - Publish dir: `dist`
   - Add env var: `VITE_API_URL=https://your-backend.onrender.com`
