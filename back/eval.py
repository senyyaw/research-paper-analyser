"""
retreival accuracy test
upload papers first, then run this to check if search returns relevant stuff
"""
from embeddings import embed_query
from db import search_chunks, init_db
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# smth like that (very generic)
TEST_CASES = [
    {
        "question": "what methodology was used in the study?",
        "expected_keywords": ["method", "approach", "experiment", "study", "analysis"]
    },
    {
        "question": "what are the main findings?",
        "expected_keywords": ["result", "found", "showed", "demonstrate", "significant"]
    },
    {
        "question": "what is the conclusion?",
        "expected_keywords": ["conclude", "conclusion", "summary", "suggest", "future"]
    },
]


def run_eval():
    init_db()
    total = 0
    hits = 0

    for test in TEST_CASES:
        question = test["question"]
        keywords = test["expected_keywords"]

        query_embedding = embed_query(question)
        results = search_chunks(query_embedding, top_k=5)

        if not results:
            logger.warning(f"FAIL - no chunks for: {question}")
            total += 1
            continue

        combined = " ".join([r["content"] for r in results]).lower()
        found = any(kw in combined for kw in keywords)

        if found:
            logger.info(f"PASS - {question}")
            hits += 1
        else:
            logger.warning(f"FAIL - {question}")

        total += 1

    accuracy = (hits / total * 100) if total > 0 else 0
    logger.info(f"\nretrieval accuracy: {hits}/{total} ({accuracy:.0f}%)")


if __name__ == "__main__":
    run_eval()
