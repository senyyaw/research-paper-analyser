# Research Paper Analyzer

Upload academic papers, ask questions across all of them, compare findings between papers, and generate literature reviews. Built with LangGraph for intelligent query routing.

## How it works

1. Upload PDFs — text is extracted (with OCR fallback for scanned docs), chunked, embedded, and stored in PostgreSQL with pgvector
2. Ask a question — LangGraph routes it through the right path:
   - **Search** — finds relevant chunks and answers
   - **Compare** — pulls context from multiple papers side by side
   - **Review** — gathers broad context and synthesizes a mini literature review
   - **Chat** — answers from conversation history
3. Conversations and sources are saved in the database

## Tech stack

- **React** (Vite) — frontend
- **FastAPI** — backend API
- **LangGraph** — agent routing with 5 nodes (router → retriever/comparer/reviewer → generator)
- **PostgreSQL + pgvector** — document storage + vector similarity search
- **sentence-transformers** — text embeddings (all-MiniLM-L6-v2)
- **Tesseract** — OCR fallback for scanned PDFs
- **OpenRouter** — LLM access
- **Docker** — containerized deployment

## Run locally

### Option 1: Docker Compose (recommended)

```bash
# set your api key
echo "OPENROUTER_API_KEY=your_key" > .env

docker-compose up --build
```

Backend at http://localhost:8000, frontend at http://localhost:3000

### Option 2: Manual setup

Start the database:
```bash
docker run -d --name research-analyzer-db \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=research_analyzer \
  -p 5432:5432 pgvector/pgvector:pg16
```

Backend:
```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # add your OpenRouter key
python -m uvicorn main:app --reload
```

Frontend:
```bash
cd frontend
npm install
npm run dev
```

## API endpoints

- `POST /upload` — upload PDF files
- `POST /chat` — ask a question (supports paper_ids filter)
- `GET /papers` — list all papers with tags
- `DELETE /papers/{id}` — delete a paper
- `POST /tags` — tag a paper
- `GET /tags/{name}/papers` — get papers by tag

## Eval

Upload some papers, then test retrieval accuracy:
```bash
cd backend
python eval.py
```
