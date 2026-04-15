from typing import TypedDict, Literal
from langgraph.graph import StateGraph, END
from openai import OpenAI
from db import search_chunks, save_message, get_history, get_all_papers
from embeddings import embed_query
import os
import re
import logging

logger = logging.getLogger(__name__)

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.getenv("OPENROUTER_API_KEY")
)

MODEL = "nvidia/nemotron-3-super-120b-a12b:free"


class GraphState(TypedDict):
    question: str
    conversation_id: str
    paper_ids: list  # if user wants to query specific papers
    route: str
    context: str
    sources: list
    history: list[dict]
    answer: str


def router(state: GraphState) -> GraphState:
    """figure out what the user wants"""
    question = state["question"].lower()
    history = get_history(state["conversation_id"])
    state["history"] = history

    # check for comparison keywords
    compare_words = ["compare", "difference", "differ", "versus", "vs", "contrast", "between"]
    review_words = ["review", "literature", "overview", "survey", "summarize all", "across papers"]
    chat_words = ["earlier", "before", "previous", "you said", "we discussed"]

    if any(w in question for w in compare_words):
        state["route"] = "compare"
    elif any(w in question for w in review_words):
        state["route"] = "review"
    elif history and any(w in question for w in chat_words):
        state["route"] = "chat"
    else:
        state["route"] = "search"

    logger.info(f"routed to: {state['route']}")
    return state


def retrieve(state: GraphState) -> GraphState:
    """search across all or specific papers"""
    query_embedding = embed_query(state["question"])
    paper_ids = state.get("paper_ids") or None
    results = search_chunks(query_embedding, top_k=5, paper_ids=paper_ids)

    state["context"] = "\n\n".join([r["content"] for r in results])
    state["sources"] = [
        {"filename": r["filename"], "page": r["page"], "paper_id": r["paper_id"]}
        for r in results
    ]
    logger.info(f"retreived {len(results)} chunks")
    return state


def compare(state: GraphState) -> GraphState:
    """pull chunks from multiple papers for comparison"""
    query_embedding = embed_query(state["question"])

    # try to figure out which papers to compare
    paper_ids = state.get("paper_ids") or None

    if paper_ids and len(paper_ids) >= 2:
        # get chunks from each paper seperately
        all_chunks = []
        for pid in paper_ids:
            chunks = search_chunks(query_embedding, top_k=4, paper_ids=[pid])
            all_chunks.extend(chunks)
    else:
        # just get more chunks and hope they come from different papers
        all_chunks = search_chunks(query_embedding, top_k=10)

    state["context"] = "\n\n".join([
        f"[{c['filename']}]: {c['content']}" for c in all_chunks
    ])
    state["sources"] = [
        {"filename": c["filename"], "page": c["page"], "paper_id": c["paper_id"]}
        for c in all_chunks
    ]
    logger.info(f"comparison: retreived {len(all_chunks)} chunks")
    return state


def review(state: GraphState) -> GraphState:
    """gather broad context for literature review"""
    query_embedding = embed_query(state["question"])
    paper_ids = state.get("paper_ids") or None
    results = search_chunks(query_embedding, top_k=15, paper_ids=paper_ids)

    # group by paper for better structure
    by_paper = {}
    for r in results:
        fname = r["filename"]
        if fname not in by_paper:
            by_paper[fname] = []
        by_paper[fname].append(r["content"])

    context_parts = []
    for fname, contents in by_paper.items():
        context_parts.append(f"=== {fname} ===\n" + "\n".join(contents))

    state["context"] = "\n\n".join(context_parts)
    state["sources"] = [
        {"filename": r["filename"], "page": r["page"], "paper_id": r["paper_id"]}
        for r in results
    ]
    logger.info(f"review: retreived {len(results)} chunks from {len(by_paper)} papers")
    return state


def generate(state: GraphState) -> GraphState:
    history_text = ""
    for msg in state.get("history", []):
        history_text += f"{msg['role']}: {msg['content']}\n"

    if state["route"] == "compare":
        prompt = f"""compare the findings from different papers based on the context below. highlight similarities and differences. keep it conversational, no markdown tables or bullet points.

context (labeled by paper):
{state.get('context', '')}

conversation so far:
{history_text}

question: {state['question']}"""

    elif state["route"] == "review":
        prompt = f"""generate a mini literature review based on the following content from multiple papers. synthesize the findings, don't just summarize each paper individually. write it naturally, no bullet points or markdown.

content from papers:
{state.get('context', '')}

conversation so far:
{history_text}

question: {state['question']}"""

    elif state["route"] == "chat":
        prompt = f"""answer based on the conversation history.

conversation so far:
{history_text}

question: {state['question']}"""

    else:
        prompt = f"""use the context below to help answer the question. you can use your own knowledge to supplement, but prioritize the context. keep it conversational, no markdown formatting.

context:
{state.get('context', '')}

conversation so far:
{history_text}

question: {state['question']}"""

    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}]
    )

    answer = response.choices[0].message.content
    state["answer"] = answer

    save_message(state["conversation_id"], "user", state["question"])
    save_message(state["conversation_id"], "assistant", answer)

    logger.info("answer generated")
    return state


def decide_next(state: GraphState) -> Literal["retrieve", "compare", "review", "generate"]:
    route_map = {
        "search": "retrieve",
        "compare": "compare",
        "review": "review",
        "chat": "generate"
    }
    return route_map.get(state["route"], "retrieve")


# build the graph
workflow = StateGraph(GraphState)

workflow.add_node("router", router)
workflow.add_node("retrieve", retrieve)
workflow.add_node("compare", compare)
workflow.add_node("review", review)
workflow.add_node("generate", generate)

workflow.set_entry_point("router")
workflow.add_conditional_edges("router", decide_next, {
    "retrieve": "retrieve",
    "compare": "compare",
    "review": "review",
    "generate": "generate"
})
workflow.add_edge("retrieve", "generate")
workflow.add_edge("compare", "generate")
workflow.add_edge("review", "generate")
workflow.add_edge("generate", END)

graph = workflow.compile()


def run_query(question: str, conversation_id: str, paper_ids: list = None) -> dict:
    result = graph.invoke({
        "question": question,
        "conversation_id": conversation_id,
        "paper_ids": paper_ids or [],
        "route": "",
        "context": "",
        "sources": [],
        "history": [],
        "answer": ""
    })
    return {
        "answer": result["answer"],
        "sources": result["sources"],
        "route": result["route"]
    }
