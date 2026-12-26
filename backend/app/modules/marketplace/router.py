"""Marketplace & Discovery module: real backend search/filter/sort."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import optional_user, require_roles
from app.db.models import (AcademicLevel, AccountStatus, Availability, Favourite, ListingStatus,
                           Review, Role, Skill, Subject, TeacherLevel,
                           TeacherProfile, TeacherService, TeacherSkill,
                           TeacherSubject, TeachingMode, User, VerificationStatus)
from app.db.session import get_db
from app.serializers import service_out, teacher_card, teacher_detail

router = APIRouter(prefix="/marketplace", tags=["marketplace"])


def _eager(query):
    return query.options(joinedload(TeacherProfile.user),
                         joinedload(TeacherProfile.subjects).joinedload(TeacherSubject.subject),
                         joinedload(TeacherProfile.skills).joinedload(TeacherSkill.skill),
                         joinedload(TeacherProfile.levels).joinedload(TeacherLevel.level),
                         joinedload(TeacherProfile.services))


@router.get("/teachers")
def search_teachers(
    q: str | None = None, subject: str | None = None, level: str | None = None,
    min_price: int | None = Query(default=None, ge=0), max_price: int | None = Query(default=None, ge=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    min_experience: int | None = Query(default=None, ge=0),
    mode: TeachingMode | None = None, trial_available: bool | None = None,
    has_availability: bool | None = None, sort: str = "rating",
    page: int = Query(default=1, ge=1), page_size: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db), user: User | None = Depends(optional_user),
):
    # Only verified teachers with an active account are publicly visible/bookable.
    query = (select(TeacherProfile).join(User, TeacherProfile.user_id == User.id)
             .where(TeacherProfile.verification_status == VerificationStatus.VERIFIED,
                    User.status == AccountStatus.ACTIVE))
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(
            User.full_name.ilike(like), TeacherProfile.headline.ilike(like),
            TeacherProfile.bio.ilike(like),
            TeacherProfile.id.in_(select(TeacherSubject.teacher_id).join(
                Subject, TeacherSubject.subject_id == Subject.id).where(Subject.name.ilike(like))),
            TeacherProfile.id.in_(select(TeacherSkill.teacher_id).join(
                Skill, TeacherSkill.skill_id == Skill.id).where(Skill.name.ilike(like))),
        ))
    if subject:
        query = query.where(TeacherProfile.id.in_(
            select(TeacherSubject.teacher_id).join(Subject, TeacherSubject.subject_id == Subject.id)
            .where(Subject.name.ilike(subject.strip()))))
    if level:
        query = query.where(TeacherProfile.id.in_(
            select(TeacherLevel.teacher_id).join(AcademicLevel, TeacherLevel.level_id == AcademicLevel.id)
            .where(AcademicLevel.code == level)))
    if min_price is not None or max_price is not None:
        price_q = select(TeacherService.teacher_id).where(
            TeacherService.status == ListingStatus.APPROVED)
        if min_price is not None:
            price_q = price_q.where(TeacherService.price_pkr >= min_price)
        if max_price is not None:
            price_q = price_q.where(TeacherService.price_pkr <= max_price)
        query = query.where(TeacherProfile.id.in_(price_q))
    if min_rating is not None:
        query = query.where(TeacherProfile.rating_avg >= min_rating)
    if min_experience is not None:
        query = query.where(TeacherProfile.experience_years >= min_experience)
    if mode is not None:
        query = query.where(TeacherProfile.teaching_mode == mode)
    if trial_available is not None:
        query = query.where(TeacherProfile.trial_available == trial_available)
    if has_availability:
        query = query.where(TeacherProfile.id.in_(select(Availability.teacher_id)))

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0

    min_price_subq = (select(func.min(TeacherService.price_pkr))
                      .where(TeacherService.teacher_id == TeacherProfile.id,
                             TeacherService.status == ListingStatus.APPROVED)
                      .correlate(TeacherProfile).scalar_subquery())
    orderings = {
        "rating": TeacherProfile.rating_avg.desc(),
        "experience": TeacherProfile.experience_years.desc(),
        "price_asc": min_price_subq.asc().nulls_last(),
        "price_desc": min_price_subq.desc().nulls_last(),
        "newest": TeacherProfile.created_at.desc(),
    }
    if sort not in orderings:
        raise HTTPException(400, f"Unknown sort: {sort}")
    rows = db.scalars(_eager(query).order_by(orderings[sort])
                      .offset((page - 1) * page_size).limit(page_size)).unique().all()
    fav_ids = set()
    if user:
        fav_ids = set(db.scalars(select(Favourite.teacher_id).where(Favourite.student_id == user.id)))
    return {"items": [teacher_card(t, t.id in fav_ids) for t in rows],
            "total": total, "page": page, "page_size": page_size}


@router.get("/teachers/{teacher_id}")
def teacher_public_detail(teacher_id: str, db: Session = Depends(get_db),
                          user: User | None = Depends(optional_user)):
    teacher = db.scalar(_eager(select(TeacherProfile).where(TeacherProfile.id == teacher_id))
                        .options(joinedload(TeacherProfile.availability)))
    if (teacher is None or teacher.verification_status != VerificationStatus.VERIFIED
            or teacher.user.status != AccountStatus.ACTIVE):
        raise HTTPException(404, "Teacher not found or not yet verified")
    is_fav = bool(user and db.scalar(select(Favourite).where(
        Favourite.student_id == user.id, Favourite.teacher_id == teacher.id)))
    data = teacher_detail(teacher, is_fav)
    reviews = db.scalars(select(Review).where(Review.teacher_id == teacher.id)
                         .order_by(Review.created_at.desc()).limit(20)).all()
    data["reviews"] = [{"id": r.id, "rating": r.rating, "comment": r.comment,
                        "created_at": r.created_at.isoformat()} for r in reviews]
    return data


@router.get("/services")
def search_services(q: str | None = None, kind: str | None = None, level: str | None = None,
                    max_price: int | None = Query(default=None, ge=0),
                    page: int = Query(default=1, ge=1), page_size: int = Query(default=12, ge=1, le=50),
                    db: Session = Depends(get_db)):
    query = (select(TeacherService).join(TeacherProfile, TeacherService.teacher_id == TeacherProfile.id)
             .join(User, TeacherProfile.user_id == User.id)
             .where(TeacherService.status == ListingStatus.APPROVED,
                    TeacherProfile.verification_status == VerificationStatus.VERIFIED,
                    User.status == AccountStatus.ACTIVE))
    if q:
        query = query.where(or_(TeacherService.title.ilike(f"%{q}%"),
                                TeacherService.description.ilike(f"%{q}%")))
    if kind:
        from app.db.models import ServiceKind
        try:
            kind_enum = ServiceKind(kind)
        except ValueError:
            raise HTTPException(400, f"Unknown listing kind: {kind}")
        query = query.where(TeacherService.kind == kind_enum)
    if level:
        query = query.where(TeacherService.level_code == level)
    if max_price is not None:
        query = query.where(TeacherService.price_pkr <= max_price)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.options(joinedload(TeacherService.subject),
                                    joinedload(TeacherService.teacher).joinedload(TeacherProfile.user))
                      .order_by(TeacherService.price_pkr.asc())
                      .offset((page - 1) * page_size).limit(page_size)).unique().all()
    items = []
    for s in rows:
        item = service_out(s)
        item["teacher_name"] = s.teacher.user.full_name
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/meta")
def marketplace_meta(db: Session = Depends(get_db)):
    return {
        "subjects": [s.name for s in db.scalars(select(Subject).order_by(Subject.name))],
        "levels": [{"code": l.code, "label": l.label}
                   for l in db.scalars(select(AcademicLevel).order_by(AcademicLevel.sort_order))],
        "skills": [s.name for s in db.scalars(select(Skill).order_by(Skill.name))],
    }


@router.post("/favourites/{teacher_id}", status_code=201)
def add_favourite(teacher_id: str, db: Session = Depends(get_db),
                  user: User = Depends(require_roles(Role.STUDENT))):
    teacher = db.get(TeacherProfile, teacher_id)
    if (teacher is None or teacher.verification_status != VerificationStatus.VERIFIED
            or teacher.user.status != AccountStatus.ACTIVE):
        raise HTTPException(404, "Teacher not found")
    existing = db.scalar(select(Favourite).where(Favourite.student_id == user.id,
                                                 Favourite.teacher_id == teacher_id))
    if existing:
        return {"detail": "Already in favourites"}
    db.add(Favourite(student_id=user.id, teacher_id=teacher_id)); db.commit()
    return {"detail": "Added to favourites"}


@router.delete("/favourites/{teacher_id}")
def remove_favourite(teacher_id: str, db: Session = Depends(get_db),
                     user: User = Depends(require_roles(Role.STUDENT))):
    row = db.scalar(select(Favourite).where(Favourite.student_id == user.id,
                                            Favourite.teacher_id == teacher_id))
    if row:
        db.delete(row); db.commit()
    return {"detail": "Removed from favourites"}


@router.get("/favourites")
def list_favourites(db: Session = Depends(get_db),
                    user: User = Depends(require_roles(Role.STUDENT))):
    rows = db.scalars(_eager(select(TeacherProfile).join(
        Favourite, Favourite.teacher_id == TeacherProfile.id)
        .join(User, TeacherProfile.user_id == User.id)
        .where(Favourite.student_id == user.id,
               TeacherProfile.verification_status == VerificationStatus.VERIFIED,
               User.status == AccountStatus.ACTIVE))).unique().all()
    return {"items": [teacher_card(t, True) for t in rows]}
