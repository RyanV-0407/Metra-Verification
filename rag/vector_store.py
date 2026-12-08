
import os
import re
import logging
from pathlib import Path
from typing import List, Dict

logger = logging.getLogger(__name__)

STANDARDS_DIR = Path(__file__).resolve().parent.parent / "docs" / "standards"
CHROMA_DIR = Path(__file__).resolve().parent.parent / "chroma_db"
COLLECTION_NAME = "weighing_standards"

# Automatically enable lightweight retrieval on Render.
LIGHTWEIGHT_MODE = (
    os.getenv("RENDER", "").lower() == "true"
    or os.getenv("RAG_LIGHTWEIGHT", "").lower() == "true"
)


def _get_collection():
    """Load ChromaDB only when semantic retrieval is enabled."""

    if LIGHTWEIGHT_MODE:
        raise RuntimeError("Semantic retrieval disabled in lightweight mode")

    # Lazy imports prevent heavy dependencies from loading on Render.
    import chromadb
    from chromadb.utils import embedding_functions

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


def _chunk_text(
    text: str,
    chunk_size: int = 800,
    overlap: int = 100
) -> List[str]:

    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap

    return chunks


def _iter_standard_chunks():
    """Read standards incrementally to reduce memory consumption."""

    if not STANDARDS_DIR.exists():
        logger.warning("Standards directory does not exist")
        return

    for file_path in sorted(STANDARDS_DIR.iterdir()):

        if not file_path.is_file():
            continue

        try:
            if file_path.suffix.lower() == ".txt":

                text = file_path.read_text(
                    encoding="utf-8",
                    errors="replace"
                )

                for idx, chunk in enumerate(_chunk_text(text)):
                    yield file_path.name, idx, chunk

            elif file_path.suffix.lower() == ".pdf":

                from pypdf import PdfReader

                reader = PdfReader(str(file_path))
                idx = 0

                # Process every page individually instead of
                # loading the complete PDF text into memory.
                for page in reader.pages:

                    text = page.extract_text() or ""

                    for chunk in _chunk_text(text):
                        yield file_path.name, idx, chunk
                        idx += 1

        except Exception as exc:
            logger.warning(
                "Unable to read %s: %s",
                file_path.name,
                exc
            )


def index_standards() -> int:
    """Index standards using the configured retrieval mode."""

    if LIGHTWEIGHT_MODE:

        logger.info(
            "Lightweight RAG enabled. Skipping ChromaDB indexing."
        )

        return sum(1 for _ in _iter_standard_chunks())

    if not STANDARDS_DIR.exists():
        return 0

    collection = _get_collection()

    docs = []
    ids = []
    metadatas = []

    for source, idx, chunk in _iter_standard_chunks():

        docs.append(chunk)
        ids.append(f"{source}_{idx}")
        metadatas.append({
            "source": source,
            "chunk": idx
        })

    if docs:
        collection.upsert(
            documents=docs,
            ids=ids,
            metadatas=metadatas
        )

    return len(docs)


def _fallback_search(
    query: str,
    k: int = 3
) -> List[Dict[str, str]]:
    """Memory-efficient keyword retrieval over regulatory standards."""

    if not STANDARDS_DIR.exists() or k <= 0:
        return []

    stop_words = {
        "the", "and", "for", "with", "from",
        "that", "this", "are", "was", "were",
        "what", "which", "how", "can", "should",
        "would", "could", "about", "into",
        "have", "has", "been", "does"
    }

    terms = {
        term
        for term in re.findall(r"\b\w+\b", query.lower())
        if term not in stop_words and len(term) > 1
    }

    if not terms:
        return []

    scored = []

    for source, idx, chunk in _iter_standard_chunks():

        low = chunk.lower()

        words = re.findall(r"\b\w+\b", low)

        matched_terms = sum(
            1 for term in terms if term in words
        )

        frequency = sum(
            min(words.count(term), 5)
            for term in terms
        )

        score = (matched_terms * 3) + frequency

        if score <= 0:
            continue

        scored.append((
            score,
            {
                "source": source,
                "content": chunk
            }
        ))

        # Retain only the best k results to limit memory usage.
        scored.sort(
            key=lambda item: item[0],
            reverse=True
        )

        if len(scored) > k:
            scored.pop()

    return [item for _, item in scored]


def query_standards(
    query: str,
    k: int = 3
) -> List[Dict[str, str]]:
    """Retrieve relevant regulatory clauses."""

    if not query.strip() or k <= 0:
        return []

    # Render: never initialize the local embedding model.
    if LIGHTWEIGHT_MODE:

        logger.info("Using lightweight regulatory retrieval")

        return _fallback_search(query, k=k)

    # Local development: retain original semantic retrieval.
    try:

        collection = _get_collection()

        if collection.count() == 0:
            index_standards()

        count = collection.count()

        if count == 0:
            return []

        results = collection.query(
            query_texts=[query],
            n_results=min(k, count)
        )

        output = []

        for doc, meta in zip(
            results["documents"][0],
            results["metadatas"][0]
        ):
            output.append({
                "source": (meta or {}).get("source", "unknown"),
                "content": doc
            })

        return output

    except Exception as exc:

        logger.warning(
            "Semantic retrieval failed: %s. Using fallback.",
            exc
        )

        return _fallback_search(query, k=k)
