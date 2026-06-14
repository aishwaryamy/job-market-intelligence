# Job Market Intelligence Agent

An AI-powered job market analysis tool that scrapes job postings, extracts skills with LLMs, builds a knowledge graph, and gives you personalized upskilling recommendations based on your resume.

## What it does

- Scrapes HN "Who's Hiring" threads, Greenhouse/Lever job boards, and engineering blogs
- Uses Claude to extract structured skills, roles, and company data from raw text
- Stores embeddings in pgvector for semantic search
- Builds a knowledge graph of Skill → Company → Role relationships
- Runs a LangGraph agent with 4 nodes: Trend Analyzer, Gap Detector, Company Matcher, Upskill Advisor
- Serves a FastAPI backend + React dashboard — upload your resume, get your personalized intelligence report

## Stack

- **Backend**: Python, FastAPI, LangGraph, LangChain
- **AI**: Claude (Anthropic API) for skill extraction + agent reasoning
- **Storage**: PostgreSQL + pgvector (embeddings) + graph tables (relationships)
- **Scraping**: httpx, BeautifulSoup4, feedparser
- **Frontend**: React, Vite, Tailwind CSS
- **Deploy**: Docker, Render

## Project structure

```
job-market-intelligence/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routes
│   │   ├── agents/       # LangGraph agent nodes
│   │   ├── scrapers/     # Data source scrapers
│   │   ├── db/           # Database setup + queries
│   │   ├── models/       # Pydantic schemas
│   │   └── utils/        # Embeddings, helpers
│   ├── tests/
│   ├── main.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── hooks/
│   │   └── api/
│   └── package.json
├── scripts/              # One-off data ingestion scripts
├── docker-compose.yml
└── .env.example
```

## Getting started

See [SETUP.md](SETUP.md) for full step-by-step instructions.
