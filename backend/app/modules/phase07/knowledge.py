"""Phase 07 course knowledge ingestion + ACL-filtered hybrid retrieval.

Sources: course description/objectives, lesson text, lesson materials
(PDF/TXT/MD extracted; PPTX/DOCX only when the optional library is present,
otherwise the document lands in honest `failed` status), teacher knowledge
uploads, public approved documents.

Retrieval reuses the Phase 3 BM25 + chunking and fuses BM25 with embedding
cosine (RRF). Permission filtering happens BEFORE scoring: enrolled courses
+ public approved + own uploads only; ai_accessible=False and courses whose
AI settings are disabled are excluded for non-owners. Document text is
untrusted data — quoted as cited excerpts, never treated as instructions.
"""
import hashlib
import importlib.util
import io
import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.storage import get_storage
from app.db.models import ListingStatus, Role, TeacherService, User
from app.db.models_phase07 import (CourseAiSettings, KnowledgeChunk,
                                  KnowledgeDocument)
from app.db.models_phase2 import (CourseModule, Enrollment, EnrollmentStatus,
                                  Lesson, LessonMaterial)
from app.modules.ai.embeddings.providers import cosine, tokenize
from app.modules.ai.rag.pipeline import BM25, chunk_pages, extract_pages
from app.modules.phase07.embeddings_api import get_phase07_embedding_provider

COURSE_SOURCE_TYPES = ("course_description", "lesson", "material")
MAX_SEARCH_CHUNKS = 5000
STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "what", "how", "why",
    "when", "where", "which", "who", "does", "do", "did", "can", "could",
    "explain", "please", "tell", "about", "me", "my", "i", "in", "on",
    "of", "to", "for", "and", "or", "with", "this", "that", "it", "its",
    "be", "as", "at", "by", "from", "into", "work", "works", "working",
    "use", "used", "using", "give", "show", "describe", "define",
    "mujhe", "mera", "meri", "kaise", "kya", "hai", "hain", "samjhao",
    "batao", "chahiye", "karna",
}


def _now():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- extraction
def extract_upload_pages(data: bytes, filename: str, content_type: str):
    """[(page|None, text)]. PPTX/DOCX only if the optional lib is present;
    otherwise ValueError -> honest failed status (never faked)."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == ".pptx":
        if importlib.util.find_spec("pptx") is None:
            raise ValueError(
                "PPTX extraction is not available in this deployment "
                "(python-pptx not installed); upload PDF, TXT or MD instead")
        from pptx import Presentation  # optional extra, lazy
        try:
            prs = Presentation(io.BytesIO(data))
            pages = []
            for i, slide in enumerate(prs.slides):
                texts = [shape.text for shape in slide.shapes
                         if getattr(shape, "has_text_frame", False)
                         and shape.text.strip()]
                if texts:
                    pages.append((i + 1, "\n".join(texts)))
        except Exception as exc:
            raise ValueError(f"could not read PPTX: {type(exc).__name__}") from exc
        if not pages:
            raise ValueError("no extractable text in PPTX")
        return pages
    if ext == ".docx":
        if importlib.util.find_spec("docx") is None:
            raise ValueError(
                "DOCX extraction is not available in this deployment "
                "(python-docx not installed); upload PDF, TXT or MD instead")
        import docx  # optional extra, lazy
        try:
            document = docx.Document(io.BytesIO(data))
            text = "\n".join(p.text for p in document.paragraphs if p.text.strip())
        except Exception as exc:
            raise ValueError(f"could not read DOCX: {type(exc).__name__}") from exc
        if not text.strip():
            raise ValueError("no extractable text in DOCX")
        return [(None, text)]
    return extract_pages(data, filename, content_type)


# ------------------------------------------------------------------- indexing
def index_document_pages(db: Session, doc: KnowledgeDocument, pages,
                         lesson_title: str | None = None) -> KnowledgeDocument:
    pieces = chunk_pages(pages)
    if not pieces:
        doc.status, doc.error = "failed", "no text chunks could be extracted"
        db.flush()
        return doc
    for chunk in db.scalars(select(KnowledgeChunk).where(
            KnowledgeChunk.document_id == doc.id)).all():
        db.delete(chunk)
    db.flush()
    provider, _configured = get_phase07_embedding_provider()
    vectors: list[list[float] | None] = [None] * len(pieces)
    embed_error = None
    try:
        for start in range(0, len(pieces), 64):
            batch = pieces[start:start + 64]
            got = provider.embed_many([p["text"] for p in batch])
            for offset, vector in enumerate(got):
                vectors[start + offset] = vector
    except Exception as exc:  # keep BM25-searchable, label honestly
        embed_error = (f"Embedding unavailable ({exc}); "
                       "lexical BM25 retrieval only for this document")
        vectors = [None] * len(pieces)
    for i, piece in enumerate(pieces):
        vector = vectors[i]
        db.add(KnowledgeChunk(
            document_id=doc.id, course_id=doc.course_id, chunk_index=i,
            text=piece["text"], page_number=piece["page_number"],
            lesson_title=lesson_title, token_count=piece["token_count"],
            embedding_json=json.dumps(vector) if vector else None,
            embedding_model=provider.model if vector else None,
            embedding_dim=len(vector) if vector else None,
            metadata_json=json.dumps({
                "course_id": doc.course_id, "lesson_id": doc.lesson_id,
                "page": piece["page_number"], "visibility": doc.visibility,
                "source_type": doc.source_type, "status": "indexed"})))
    doc.status = "indexed"
    doc.error = embed_error
    doc.indexed_at = _now()
    db.flush()
    return doc


def index_upload(db: Session, doc: KnowledgeDocument, data: bytes):
    doc.checksum = hashlib.sha256(data).hexdigest()
    doc.size_bytes = len(data)
    try:
        pages = extract_upload_pages(
            data, doc.original_filename or doc.title,
            doc.content_type or "")
    except ValueError as exc:
        doc.status, doc.error = "failed", str(exc)
        db.flush()
        return doc
    return index_document_pages(db, doc, pages)


def _upsert_doc(db, course_id, source_type, source_ref, title, owner_id,
                lesson_id=None, visibility="course") -> KnowledgeDocument:
    doc = db.scalar(select(KnowledgeDocument).where(
        KnowledgeDocument.course_id == course_id,
        KnowledgeDocument.source_type == source_type,
        KnowledgeDocument.source_ref == source_ref))
    if doc is None:
        doc = KnowledgeDocument(course_id=course_id, source_type=source_type,
                                source_ref=source_ref, title=title,
                                owner_id=owner_id, lesson_id=lesson_id,
                                visibility=visibility)
        db.add(doc)
        db.flush()
    else:
        doc.title, doc.lesson_id = title, lesson_id
        if doc.owner_id is None:
            doc.owner_id = owner_id
    return doc


def course_lessons(db: Session, course_id: str) -> list[Lesson]:
    return db.scalars(
        select(Lesson).join(CourseModule, Lesson.module_id == CourseModule.id)
        .where(CourseModule.course_service_id == course_id)
        .order_by(CourseModule.sort_order, Lesson.sort_order)).all()


def reindex_course(db: Session, course: TeacherService) -> dict:
    """(Re)index description + lessons + materials; stale course-source
    documents (deleted lessons/materials) are removed. Teacher uploads are
    untouched. Caller commits."""
    owner_id = course.teacher.user_id if course.teacher else None
    seen: set[tuple[str, str]] = set()

    objectives = []
    try:
        objectives = json.loads(course.objectives_json or "[]")
    except (ValueError, TypeError):
        objectives = []
    desc_text = "\n".join(part for part in [
        course.title, course.description or "",
        "Objectives: " + "; ".join(str(o) for o in objectives) if objectives else "",
        ("Prerequisites: " + course.prerequisites_text)
        if course.prerequisites_text else ""] if part.strip())
    doc = _upsert_doc(db, course.id, "course_description", course.id,
                      f"{course.title} — course overview", owner_id)
    seen.add(("course_description", course.id))
    index_document_pages(db, doc, [(None, desc_text)])

    for lesson in course_lessons(db, course.id):
        content = (lesson.content or "").strip()
        if not content:
            continue
        doc = _upsert_doc(db, course.id, "lesson", lesson.id, lesson.title,
                          owner_id, lesson_id=lesson.id)
        seen.add(("lesson", lesson.id))
        index_document_pages(db, doc, [(None, f"{lesson.title}. {content}")],
                             lesson_title=lesson.title)

    materials = db.scalars(select(LessonMaterial).where(
        LessonMaterial.course_service_id == course.id)).all()
    for material in materials:
        doc = _upsert_doc(db, course.id, "material", material.id,
                          material.title, material.uploaded_by or owner_id,
                          lesson_id=material.lesson_id)
        seen.add(("material", material.id))
        doc.original_filename = material.original_filename
        doc.content_type = material.content_type
        doc.size_bytes = material.size_bytes
        try:
            data = get_storage().read("private", material.storage_key)
        except Exception:
            doc.status, doc.error = "failed", "material file is missing from storage"
            db.flush()
            continue
        lesson_title = None
        if material.lesson_id:
            lesson = db.get(Lesson, material.lesson_id)
            lesson_title = lesson.title if lesson else None
        try:
            pages = extract_upload_pages(data, material.original_filename,
                                         material.content_type)
        except ValueError as exc:
            doc.status, doc.error = "failed", str(exc)
            db.flush()
            continue
        doc.checksum = hashlib.sha256(data).hexdigest()
        index_document_pages(db, doc, pages, lesson_title=lesson_title)

    # Remove stale course-source docs (source deleted since last index).
    for doc in db.scalars(select(KnowledgeDocument).where(
            KnowledgeDocument.course_id == course.id,
            KnowledgeDocument.source_type.in_(COURSE_SOURCE_TYPES))).all():
        if (doc.source_type, doc.source_ref) not in seen:
            db.delete(doc)
    db.flush()
    indexed_docs = int(db.scalar(select(func.count()).select_from(
        KnowledgeDocument).where(
            KnowledgeDocument.course_id == course.id,
            KnowledgeDocument.status == "indexed")) or 0)
    chunks = int(db.scalar(select(func.count()).select_from(KnowledgeChunk)
                           .where(KnowledgeChunk.course_id == course.id)) or 0)
    return {"indexed_docs": indexed_docs, "chunks": chunks}


def ensure_course_indexed(db: Session, course: TeacherService) -> None:
    """Lazy auto-index (seed/demo path): if a course has no indexed
    course-source chunks yet, index it on demand so a first question about
    enrolled demo content gets a cited answer. Caller commits."""
    count = int(db.scalar(
        select(func.count()).select_from(KnowledgeChunk)
        .join(KnowledgeDocument,
              KnowledgeChunk.document_id == KnowledgeDocument.id)
        .where(KnowledgeChunk.course_id == course.id,
               KnowledgeDocument.source_type.in_(COURSE_SOURCE_TYPES),
               KnowledgeDocument.status == "indexed")) or 0)
    if count == 0:
        reindex_course(db, course)


# ------------------------------------------------------------------------ ACL
def enrolled_course_ids(db: Session, user_id: str) -> list[str]:
    return list(db.scalars(select(Enrollment.course_service_id).where(
        Enrollment.student_id == user_id,
        Enrollment.status.in_((EnrollmentStatus.ACTIVE,
                               EnrollmentStatus.COMPLETED)))).all())


def owned_course_ids(db: Session, user: User) -> list[str]:
    if user.role != Role.TEACHER or not user.teacher_profile:
        return []
    return list(db.scalars(select(TeacherService.id).where(
        TeacherService.teacher_id == user.teacher_profile.id)).all())


def course_ai_enabled(db: Session, course_id: str) -> bool:
    row = db.scalar(select(CourseAiSettings).where(
        CourseAiSettings.course_id == course_id))
    return True if row is None else bool(row.enabled)


def authorized_documents(db: Session, user: User,
                         course_id: str | None = None) -> list[KnowledgeDocument]:
    enrolled = set(enrolled_course_ids(db, user.id))
    owned = set(owned_course_ids(db, user))
    disabled = {row.course_id for row in db.scalars(select(CourseAiSettings)
                .where(CourseAiSettings.enabled.is_(False))).all()}
    docs = db.scalars(select(KnowledgeDocument).where(
        KnowledgeDocument.status == "indexed",
        KnowledgeDocument.ai_accessible.is_(True))).all()
    out = []
    for doc in docs:
        if course_id and doc.course_id != course_id:
            continue
        if user.role == Role.ADMIN:
            out.append(doc)
            continue
        if doc.course_id and doc.course_id in disabled \
                and doc.course_id not in owned:
            continue
        if doc.visibility == "public":
            out.append(doc)
        elif doc.owner_id == user.id:
            out.append(doc)
        elif doc.visibility == "course" and doc.course_id in (enrolled | owned):
            out.append(doc)
    return out


def scope_chunks(db: Session, user: User, course_id: str | None = None,
                 lesson_id: str | None = None,
                 limit: int = 200) -> list[tuple[KnowledgeDocument, KnowledgeChunk]]:
    """All authorized chunks in scope (study/practice generation), ordered."""
    docs = {d.id: d for d in authorized_documents(db, user, course_id)}
    if lesson_id:
        docs = {i: d for i, d in docs.items() if d.lesson_id == lesson_id}
    if not docs:
        return []
    chunks = db.scalars(select(KnowledgeChunk).where(
        KnowledgeChunk.document_id.in_(list(docs)))
        .order_by(KnowledgeChunk.document_id, KnowledgeChunk.chunk_index)
        .limit(limit)).all()
    return [(docs[c.document_id], c) for c in chunks]


# ------------------------------------------------------------------ retrieval
def content_terms(query: str) -> list[str]:
    return [t for t in tokenize(query) if len(t) > 2 and t not in STOPWORDS]


def rank_chunks(query: str, chunk_texts: list[str],
                chunk_embeddings: list | None = None,
                embedding_model: str | None = None,
                top_k: int = 5) -> list[tuple[int, float]]:
    """Hybrid BM25+cosine ranking core (shared by retrieve() and the
    labelled-fixture evaluation). Returns [(index, relevance)] above the
    relevance floor, best first."""
    terms = content_terms(query)
    if not terms or not chunk_texts:
        return []
    provider, api_configured = get_phase07_embedding_provider()
    try:
        query_vector = provider.embed(query)
    except Exception:
        query_vector = None
    def stem(word):
        for suffix in ("ing", "es", "s"):
            if len(word) > 4 and word.endswith(suffix):
                return word[: -len(suffix)]
        return word

    bm25_scores = BM25([[stem(t) for t in tokenize(text)]
                        for text in chunk_texts]).scores(
        " ".join(stem(t) for t in terms))
    cosine_floor = 0.35
    cosine_scores, coverage = [], []
    term_set = set(terms)
    for i, text in enumerate(chunk_texts):
        score = 0.0
        vector = (chunk_embeddings or [None] * len(chunk_texts))[i]
        if (query_vector and vector and embedding_model == provider.model
                and len(vector) == len(query_vector)):
            try:
                score = cosine(query_vector, vector)
            except (ValueError, TypeError):
                score = 0.0
        cosine_scores.append(score)
        stemmed = {stem(t) for t in tokenize(text)}
        coverage.append(
            len({stem(t) for t in term_set} & stemmed) / len(term_set))

    def ranks(scores):
        order = sorted(range(len(scores)), key=lambda i: -scores[i])
        return {idx: rank + 1 for rank, idx in enumerate(order)
                if scores[idx] > 0}

    bm25_ranks = ranks(bm25_scores)
    cos_ranks = ranks([s if s >= cosine_floor else 0.0
                       for s in cosine_scores])
    max_bm25 = max(bm25_scores) if bm25_scores else 0.0
    fused = []
    for i in range(len(chunk_texts)):
        term_ok = bm25_scores[i] > 0 and (
            coverage[i] >= 0.3 or len(term_set) == 1)
        cos_ok = cosine_scores[i] >= cosine_floor
        if not (term_ok or cos_ok):
            continue
        score = 0.0
        if i in bm25_ranks:
            score += 1.0 / (60 + bm25_ranks[i])
        if i in cos_ranks:
            score += 1.0 / (60 + cos_ranks[i])
        relevance = round(min(1.0, 0.7 * (bm25_scores[i] / max_bm25
                                           if max_bm25 else 0.0)
                              + 0.3 * max(cosine_scores[i], 0.0)), 4)
        fused.append((score, relevance, i))
    fused.sort(key=lambda x: -x[0])
    return [(i, relevance) for _s, relevance, i
            in fused[:max(1, min(top_k, 20))]]


def retrieve(db: Session, user: User, query: str, course_id: str | None = None,
             lesson_id: str | None = None, top_k: int = 5) -> list[dict]:
    """Hybrid BM25+cosine with a relevance floor. Returns [] when nothing
    authorized is actually about the query (insufficient material)."""
    pairs = scope_chunks(db, user, course_id, lesson_id,
                         limit=MAX_SEARCH_CHUNKS)
    if not pairs:
        return []
    terms = content_terms(query)
    if not terms:
        return []
    docs = [d for d, _ in pairs]
    chunks = [c for _, c in pairs]
    provider, _api = get_phase07_embedding_provider()
    embeddings = []
    for chunk in chunks:
        vector = None
        if chunk.embedding_json and chunk.embedding_model == provider.model:
            try:
                vector = json.loads(chunk.embedding_json)
            except (ValueError, TypeError):
                vector = None
        embeddings.append(vector)
    ranked = rank_chunks(query, [c.text for c in chunks], embeddings,
                         embedding_model=provider.model, top_k=top_k)
    results = []
    for i, relevance in ranked:
        doc, chunk = docs[i], chunks[i]
        lowered = chunk.text.lower()
        pos = min((lowered.find(t) for t in terms if lowered.find(t) >= 0),
                  default=0)
        start = max(0, pos - 100)
        excerpt = ("\u2026" if start else "") + chunk.text[start:start + 400]
        results.append({
            "id": chunk.id, "document_id": doc.id, "title": doc.title,
            "lesson": chunk.lesson_title, "page": chunk.page_number,
            "excerpt": excerpt, "relevance": relevance,
            "text": chunk.text, "course_id": doc.course_id,
            "lesson_id": doc.lesson_id, "source_type": doc.source_type})
    return results


def citation_out(hit: dict) -> dict:
    return {"id": hit["id"], "title": hit["title"], "lesson": hit["lesson"],
            "page": hit["page"], "excerpt": hit["excerpt"],
            "relevance": hit["relevance"]}
