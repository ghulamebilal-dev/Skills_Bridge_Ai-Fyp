"""RAG pipeline: extract (PDF via pypdf / TXT / MD) -> chunk with overlap ->
embed -> hybrid retrieval (own BM25 + embedding cosine, fused with
reciprocal-rank fusion) with permission filtering and citations.

Document text is untrusted data: it is only ever quoted as cited snippets,
never treated as instructions (see orchestration prompt-injection guard).
"""
import hashlib
import io
import json
import math
from collections import Counter

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Role, User
from app.db.models_phase3 import AiDocument, AiDocumentChunk
from app.modules.ai.embeddings.providers import (cosine, get_embedding_provider,
                                                 tokenize)

ALLOWED_TYPES = {
    "application/pdf": ".pdf", "text/plain": ".txt",
    "text/markdown": ".md", "text/x-markdown": ".md",
}
MAX_CHUNKS_PER_DOC = 2000
MAX_SEARCH_CHUNKS = 5000


def extract_pages(data: bytes, filename: str, content_type: str):
    """Returns [(page_number|None, text)]. Raises ValueError on bad input."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if content_type == "application/pdf" or ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ValueError("file content is not a PDF")
        from pypdf import PdfReader  # local import: only needed for PDFs
        try:
            reader = PdfReader(io.BytesIO(data))
            pages = [(i + 1, (page.extract_text() or "").strip())
                     for i, page in enumerate(reader.pages)]
        except Exception as exc:
            raise ValueError(f"could not read PDF: {type(exc).__name__}") from exc
        pages = [(p, t) for p, t in pages if t]
        if not pages:
            raise ValueError("no extractable text in PDF (scanned images need OCR, not supported)")
        return pages
    if ext in (".txt", ".md", ".markdown"):
        if b"\x00" in data:
            raise ValueError("file content is binary, not text")
        try:
            text = data.decode("utf-8").strip()
        except UnicodeDecodeError as exc:
            raise ValueError("text document is not valid UTF-8") from exc
        if not text:
            raise ValueError("document is empty")
        return [(None, text)]
    raise ValueError("unsupported document type; upload PDF, TXT or MD")


def chunk_pages(pages, size: int = 900, overlap: int = 150):
    """Character-window chunking on whitespace boundaries with overlap."""
    chunks = []
    for page_number, text in pages:
        text = " ".join(text.split())
        start = 0
        while start < len(text) and len(chunks) < MAX_CHUNKS_PER_DOC:
            end = min(len(text), start + size)
            if end < len(text):
                boundary = text.rfind(" ", start + size // 2, end)
                if boundary > start:
                    end = boundary
            piece = text[start:end].strip()
            if piece:
                chunks.append({"text": piece, "page_number": page_number,
                               "token_count": len(tokenize(piece))})
            if end >= len(text):
                break
            start = max(start + 1, end - overlap)
    return chunks


class BM25:
    """Okapi BM25 over an in-memory chunk set (own implementation)."""

    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.docs = documents
        self.k1, self.b = k1, b
        self.n = len(documents)
        self.avg_len = (sum(len(d) for d in documents) / self.n) if self.n else 0.0
        df = Counter()
        for doc in documents:
            df.update(set(doc))
        self.idf = {term: math.log(1 + (self.n - count + 0.5) / (count + 0.5))
                    for term, count in df.items()}

    def scores(self, query: str) -> list[float]:
        terms = tokenize(query)
        out = []
        for doc in self.docs:
            if not doc:
                out.append(0.0)
                continue
            tf = Counter(doc)
            score = 0.0
            for term in terms:
                if term not in tf:
                    continue
                denom = tf[term] + self.k1 * (1 - self.b + self.b * len(doc) / (self.avg_len or 1))
                score += self.idf.get(term, 0.0) * tf[term] * (self.k1 + 1) / denom
            out.append(score)
        return out


def ingest_document(db: Session, document: AiDocument, data: bytes) -> AiDocument:
    """Extract/chunk/embed synchronously; failures land on document.error
    with status FAILED instead of raising into the request."""
    document.checksum = hashlib.sha256(data).hexdigest()
    document.size_bytes = len(data)
    try:
        pages = extract_pages(data, document.filename, document.content_type)
        pieces = chunk_pages(pages)
        if not pieces:
            raise ValueError("no text chunks could be extracted")
        provider = get_embedding_provider()
        for chunk in list(document.chunks):
            db.delete(chunk)
        db.flush()
        for i, piece in enumerate(pieces):
            try:
                vector = provider.embed(piece["text"])
                model_name, dim = provider.model, len(vector)
            except Exception:
                # Embedding unavailable (optional extra missing): keep the
                # chunk for BM25 and label the missing embedding honestly.
                vector, model_name, dim = None, None, None
            db.add(AiDocumentChunk(
                document_id=document.id, chunk_index=i, text=piece["text"],
                page_number=piece["page_number"], token_count=piece["token_count"],
                embedding_json=json.dumps(vector) if vector else None,
                embedding_model=model_name, embedding_dim=dim))
        document.status, document.error = "READY", None
    except ValueError as exc:
        document.status, document.error = "FAILED", str(exc)
    db.flush()
    return document


def visible_documents_query(user: User):
    """Own + SHARED + PUBLIC_SAMPLE. Private docs of others never match."""
    return select(AiDocument).where(or_(
        AiDocument.owner_id == user.id,
        AiDocument.visibility.in_(("SHARED", "PUBLIC_SAMPLE"))))


def document_out(db: Session, doc: AiDocument, viewer: User | None = None) -> dict:
    from sqlalchemy import func
    count = int(db.scalar(select(func.count()).select_from(AiDocumentChunk)
                          .where(AiDocumentChunk.document_id == doc.id)) or 0)
    return {"id": doc.id, "title": doc.title, "filename": doc.filename,
            "content_type": doc.content_type, "size_bytes": doc.size_bytes,
            "visibility": doc.visibility, "status": doc.status,
            "chunk_count": count, "is_sample": doc.is_sample,
            # Owner identity only for the owner/admin; shared/sample viewers
            # do not need (and do not get) another user's id.
            "owner_id": doc.owner_id if (viewer is not None and (
                viewer.id == doc.owner_id or viewer.role == Role.ADMIN)) else None,
            "error": doc.error,
            "created_at": doc.created_at.isoformat() if doc.created_at else None}


def search_documents(db: Session, user: User, query: str,
                     top_k: int | None = None) -> dict:
    """Hybrid BM25 + embedding-cosine retrieval, RRF-fused, permission
    filtered before scoring. Returns citations with snippets."""
    settings = get_settings()
    top_k = max(1, min(int(top_k or settings.ai_rag_top_k), 20))
    docs = {d.id: d for d in db.scalars(visible_documents_query(user).where(
        AiDocument.status == "READY")).all()}
    if not docs:
        provider = get_embedding_provider()
        return {"results": [], "mode": "bm25_only", "truncated": False,
                "embedding_status": provider.status()}
    chunks = db.scalars(select(AiDocumentChunk).where(
        AiDocumentChunk.document_id.in_(list(docs)))
        .order_by(AiDocumentChunk.document_id, AiDocumentChunk.chunk_index)
        .limit(MAX_SEARCH_CHUNKS + 1)).all()
    truncated = len(chunks) > MAX_SEARCH_CHUNKS
    chunks = chunks[:MAX_SEARCH_CHUNKS]
    provider = get_embedding_provider()
    try:
        query_vector = provider.embed(query)
        embedding_status = provider.status()
    except Exception as exc:  # optional embedder absent: BM25-only, labelled
        query_vector = None
        embedding_status = {**provider.status(), "error": str(exc)}
    bm25_scores = BM25([tokenize(c.text) for c in chunks]).scores(query)
    cosine_scores = []
    embedded = 0
    for chunk in chunks:
        score = 0.0
        # Only compare vectors from the same embedding space; chunks embedded
        # by another provider/dimension are BM25-only, never silently mixed.
        if (query_vector and chunk.embedding_json
                and chunk.embedding_model == provider.model
                and chunk.embedding_dim == len(query_vector)):
            embedded += 1
            try:
                score = cosine(query_vector, json.loads(chunk.embedding_json))
            except (ValueError, TypeError):
                score = 0.0
        cosine_scores.append(score)

    def ranks(scores):
        order = sorted(range(len(scores)), key=lambda i: -scores[i])
        return {idx: rank + 1 for rank, idx in enumerate(order) if scores[idx] > 0}

    # Relevance floor: a citation must actually be about the query. BM25>0
    # means a query term occurs in the chunk; cosine alone needs a real
    # similarity threshold because signed-hashing collisions routinely give
    # small positive cosines for unrelated text.
    COSINE_FLOOR = 0.25
    bm25_ranks = ranks(bm25_scores)
    cos_ranks = ranks([s if s >= COSINE_FLOOR else 0.0 for s in cosine_scores])
    fused = []
    for i, chunk in enumerate(chunks):
        if bm25_scores[i] <= 0 and cosine_scores[i] < COSINE_FLOOR:
            continue
        score = 0.0
        if i in bm25_ranks:
            score += 1.0 / (60 + bm25_ranks[i])
        if i in cos_ranks:
            score += 1.0 / (60 + cos_ranks[i])
        if score > 0:
            fused.append((score, chunk))
    fused.sort(key=lambda x: -x[0])
    terms = [t for t in tokenize(query) if len(t) > 2]
    results = []
    for score, chunk in fused[:top_k]:
        doc = docs[chunk.document_id]
        # Centre the snippet on the first matched term so the citation
        # visibly supports the answer instead of quoting the chunk prefix.
        lowered = chunk.text.lower()
        pos = min((lowered.find(t) for t in terms if lowered.find(t) >= 0),
                  default=0)
        start = max(0, pos - 100)
        snippet = ("…" if start else "") + chunk.text[start:start + 300]
        results.append({
            "document_id": doc.id, "title": doc.title, "chunk_id": chunk.id,
            "page": chunk.page_number, "snippet": snippet,
            "score": round(score, 6), "is_sample": doc.is_sample,
            "visibility": doc.visibility})
    return {"results": results,
            "mode": "hybrid_bm25_embedding" if (query_vector and embedded)
                    else "bm25_only",
            "truncated": truncated,
            "embedding_status": embedding_status}
