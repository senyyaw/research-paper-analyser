import os
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/research_analyzer")


def get_conn():
    return psycopg2.connect(DATABASE_URL)


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # papers table - tracks uploaded files
    cur.execute("""
        CREATE TABLE IF NOT EXISTS papers (
            id SERIAL PRIMARY KEY,
            filename TEXT NOT NULL,
            title TEXT,
            uploaded_at TIMESTAMP DEFAULT NOW()
        )
    """)

    # tags for organizing papers
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tags (
            id SERIAL PRIMARY KEY,
            name TEXT UNIQUE NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS paper_tags (
            paper_id INTEGER REFERENCES papers(id) ON DELETE CASCADE,
            tag_id INTEGER REFERENCES tags(id) ON DELETE CASCADE,
            PRIMARY KEY (paper_id, tag_id)
        )
    """)

    # chunks with embeddings
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            id SERIAL PRIMARY KEY,
            paper_id INTEGER REFERENCES papers(id) ON DELETE CASCADE,
            content TEXT NOT NULL,
            page_number INTEGER,
            embedding vector(384)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_history (
            id SERIAL PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT NOW()
        )
    """)

    conn.commit()
    cur.close()
    conn.close()


def insert_paper(filename: str, title: str = None) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO papers (filename, title) VALUES (%s, %s) RETURNING id",
        (filename, title or filename)
    )
    paper_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return paper_id


def insert_chunks(paper_id: int, chunks: list[dict]):
    """bulk insert chunks with embeddings"""
    conn = get_conn()
    cur = conn.cursor()
    values = [(paper_id, c["content"], c.get("page"), c["embedding"]) for c in chunks]
    execute_values(
        cur,
        "INSERT INTO chunks (paper_id, content, page_number, embedding) VALUES %s",
        values,
        template="(%s, %s, %s, %s::vector)"
    )
    conn.commit()
    cur.close()
    conn.close()


def search_chunks(query_embedding: list, top_k: int = 5, paper_ids: list = None) -> list[dict]:
    """find similar chunks, optionally filtered by specific papers"""
    conn = get_conn()
    cur = conn.cursor()

    if paper_ids:
        cur.execute(
            """
            SELECT c.content, c.page_number, p.filename, p.id
            FROM chunks c JOIN papers p ON c.paper_id = p.id
            WHERE c.paper_id = ANY(%s)
            ORDER BY c.embedding <=> %s::vector
            LIMIT %s
            """,
            (paper_ids, query_embedding, top_k)
        )
    else:
        cur.execute(
            """
            SELECT c.content, c.page_number, p.filename, p.id
            FROM chunks c JOIN papers p ON c.paper_id = p.id
            ORDER BY c.embedding <=> %s::vector
            LIMIT %s
            """,
            (query_embedding, top_k)
        )

    results = [
        {"content": r[0], "page": r[1], "filename": r[2], "paper_id": r[3]}
        for r in cur.fetchall()
    ]
    cur.close()
    conn.close()
    return results


def get_all_papers() -> list[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, filename, title, uploaded_at FROM papers ORDER BY uploaded_at DESC")
    papers = [
        {"id": r[0], "filename": r[1], "title": r[2], "uploaded_at": str(r[3])}
        for r in cur.fetchall()
    ]
    cur.close()
    conn.close()
    return papers


def delete_paper(paper_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM papers WHERE id = %s", (paper_id,))
    conn.commit()
    cur.close()
    conn.close()


def add_tag(paper_id: int, tag_name: str):
    conn = get_conn()
    cur = conn.cursor()
    # insert tag if it doesnt exist
    cur.execute(
        "INSERT INTO tags (name) VALUES (%s) ON CONFLICT (name) DO NOTHING RETURNING id",
        (tag_name.lower().strip(),)
    )
    result = cur.fetchone()
    if result:
        tag_id = result[0]
    else:
        cur.execute("SELECT id FROM tags WHERE name = %s", (tag_name.lower().strip(),))
        tag_id = cur.fetchone()[0]

    cur.execute(
        "INSERT INTO paper_tags (paper_id, tag_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (paper_id, tag_id)
    )
    conn.commit()
    cur.close()
    conn.close()


def get_paper_tags(paper_id: int) -> list[str]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT t.name FROM tags t
        JOIN paper_tags pt ON t.id = pt.tag_id
        WHERE pt.paper_id = %s
        """,
        (paper_id,)
    )
    tags = [r[0] for r in cur.fetchall()]
    cur.close()
    conn.close()
    return tags


def get_papers_by_tag(tag_name: str) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT p.id, p.filename, p.title, p.uploaded_at
        FROM papers p
        JOIN paper_tags pt ON p.id = pt.paper_id
        JOIN tags t ON pt.tag_id = t.id
        WHERE t.name = %s
        ORDER BY p.uploaded_at DESC
        """,
        (tag_name.lower().strip(),)
    )
    papers = [
        {"id": r[0], "filename": r[1], "title": r[2], "uploaded_at": str(r[3])}
        for r in cur.fetchall()
    ]
    cur.close()
    conn.close()
    return papers


# chat history
def save_message(conversation_id: str, role: str, content: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO chat_history (conversation_id, role, content) VALUES (%s, %s, %s)",
        (conversation_id, role, content)
    )
    conn.commit()
    cur.close()
    conn.close()


def get_history(conversation_id: str, limit: int = 10) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT role, content FROM chat_history
        WHERE conversation_id = %s
        ORDER BY created_at DESC
        LIMIT %s
        """,
        (conversation_id, limit)
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]
