import os
import shutil
import logging
from fastapi import FastAPI, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from db import init_db, insert_paper, insert_chunks, get_all_papers, delete_paper, add_tag, get_paper_tags, get_papers_by_tag
from embeddings import extract_text, chunk_text, embed_texts
from graph import run_query

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Research Paper Analyzer")

# allow react frontend to talk to backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    logger.info("initializing database...")
    init_db()
    logger.info("database ready")


class ChatMessage(BaseModel):
    question: str
    conversation_id: str
    paper_ids: list[int] = []


class TagRequest(BaseModel):
    paper_id: int
    tag: str


@app.post("/upload")
async def upload_papers(files: list[UploadFile]):
    uploaded = []

    for file in files:
        logger.info(f"processing {file.filename}")

        temp_path = f"temp_{file.filename}"
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        #extract text (with ocr fallback)
        pages = extract_text(temp_path)

        if not pages:
            os.remove(temp_path)
            logger.warning(f"no text extracted from {file.filename}")
            continue

        chunks = chunk_text(pages)
        texts = [c["content"] for c in chunks]
        embeddings = embed_texts(texts)

        # store in db
        paper_id = insert_paper(file.filename)
        chunk_records = [
            {"content": c["content"], "page": c["page"], "embedding": e}
            for c, e in zip(chunks, embeddings)
        ]
        insert_chunks(paper_id, chunk_records)

        os.remove(temp_path)
        uploaded.append({"filename": file.filename, "paper_id": paper_id, "chunks": len(chunks)})
        logger.info(f"{file.filename}: {len(chunks)} chunks indexed")

    return {"uploaded": uploaded}


@app.post("/chat")
async def chat(message: ChatMessage):
    logger.info(f"question: {message.question} | papers: {message.paper_ids}")

    try:
        result = run_query(message.question, message.conversation_id, message.paper_ids)
    except Exception as e:
        logger.error(f"error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    return {
        "answer": result["answer"],
        "sources": result["sources"],
        "route_used": result["route"],
        "conversation_id": message.conversation_id
    }


@app.get("/papers")
async def list_papers():
    papers = get_all_papers()
    # attach tags to each paper
    for paper in papers:
        paper["tags"] = get_paper_tags(paper["id"])
    return {"papers": papers}


@app.delete("/papers/{paper_id}")
async def remove_paper(paper_id: int):
    delete_paper(paper_id)
    return {"message": "paper deleted"}


@app.post("/tags")
async def tag_paper(req: TagRequest):
    add_tag(req.paper_id, req.tag)
    return {"message": f"tagged paper {req.paper_id} with '{req.tag}'"}


@app.get("/tags/{tag_name}/papers")
async def papers_by_tag(tag_name: str):
    papers = get_papers_by_tag(tag_name)
    return {"papers": papers}
