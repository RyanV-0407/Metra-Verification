import os
from pathlib import Path
from typing import List, Dict
import chromadb
from chromadb.utils import embedding_functions

STANDARDS_DIR = Path(__file__).resolve().parent.parent / "docs" / "standards"
CHROMA_DIR = Path(__file__).resolve().parent.parent / "chroma_db"
COLLECTION_NAME = "weighing_standards"


def _get_collection():
    try:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    except Exception:
        client = chromadb.EphemeralClient()
    ef = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    )
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=ef,
    )


def _chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> List[str]:
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks


def index_standards() -> int:
    """Read all .txt / .pdf files in docs/standards and index them into ChromaDB."""
    collection = _get_collection()
    if not STANDARDS_DIR.exists():
        return 0

    docs, ids, metadatas = [], [], []
    for file_path in STANDARDS_DIR.iterdir():
        if file_path.suffix.lower() == ".txt":
            text = file_path.read_text(encoding="utf-8")
        elif file_path.suffix.lower() == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(file_path))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            continue

        for idx, chunk in enumerate(_chunk_text(text)):
            docs.append(chunk)
            ids.append(f"{file_path.name}_{idx}")
            metadatas.append({"source": file_path.name, "chunk": idx})

    if docs:
        collection.upsert(documents=docs, ids=ids, metadatas=metadatas)
    return len(docs)


def _fallback_search(query: str, k: int = 3) -> List[Dict[str, str]]:
    """Lightweight keyword search over docs/standards if ChromaDB is unavailable."""
    if not STANDARDS_DIR.exists():
        return []
    terms = [t.lower() for t in query.split() if len(t) > 2]
    scored = []
    for file_path in STANDARDS_DIR.iterdir():
        if file_path.suffix.lower() == ".txt":
            text = file_path.read_text(encoding="utf-8")
        elif file_path.suffix.lower() == ".pdf":
            try:
                from pypdf import PdfReader
                reader = PdfReader(str(file_path))
                text = "\n".join(page.extract_text() or "" for page in reader.pages[:15])
            except Exception:
                continue
        else:
            continue
        for chunk in _chunk_text(text):
            low = chunk.lower()
            score = sum(low.count(t) for t in terms)
            if score > 0:
                scored.append((score, {"source": file_path.name, "content": chunk}))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:k]]


def query_standards(query: str, k: int = 3) -> List[Dict[str, str]]:
    """Retrieve top-k relevant standard clauses for a given query."""
    try:
        collection = _get_collection()
        if collection.count() == 0:
            index_standards()
        if collection.count() == 0:
            return []

        results = collection.query(query_texts=[query], n_results=k)
        output = []
        for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
            output.append({"source": meta.get("source", "unknown"), "content": doc})
        return output
    except Exception:
        return _fallback_search(query, k=k)
