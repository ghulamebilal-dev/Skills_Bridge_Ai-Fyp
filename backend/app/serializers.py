from app.db.models import (Availability, Booking, Notification, TeacherProfile,
                           TeacherService, TrialRequest, User)


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role.value,
            "status": u.status.value, "email_verified": u.email_verified, "phone": u.phone,
            "avatar_url": f"/api/v1/files/public/{u.avatar_key}" if u.avatar_key else None,
            "timezone": u.timezone, "created_at": u.created_at.isoformat()}


def service_out(s: TeacherService, include_moderation: bool = False) -> dict:
    return {"id": s.id, "teacher_id": s.teacher_id, "kind": s.kind.value, "title": s.title,
            "description": s.description, "subject": s.subject.name if s.subject else None,
            "level_code": s.level_code, "price_pkr": s.price_pkr,
            "duration_minutes": s.duration_minutes, "mode": s.mode.value,
            "status": s.status.value,
            "moderation_note": s.moderation_note if include_moderation else None,
            "created_at": s.created_at.isoformat()}


def availability_out(a: Availability) -> dict:
    return {"id": a.id, "weekday": a.weekday, "start_time": a.start_time.isoformat(),
            "end_time": a.end_time.isoformat(), "timezone": a.timezone}


def teacher_card(t: TeacherProfile, favourite: bool = False) -> dict:
    approved = [s for s in t.services if s.status.value == "APPROVED"]
    prices = [s.price_pkr for s in approved]
    return {
        "id": t.id, "user_id": t.user_id, "full_name": t.user.full_name,
        "avatar_url": f"/api/v1/files/public/{t.user.avatar_key}" if t.user.avatar_key else None,
        "headline": t.headline, "bio": t.bio, "qualifications": t.qualifications,
        "experience_years": t.experience_years, "languages": t.languages,
        "expertise": t.expertise, "hourly_price_pkr": t.hourly_price_pkr,
        "teaching_mode": t.teaching_mode.value, "city": t.city,
        "trial_available": t.trial_available, "trial_duration_minutes": t.trial_duration_minutes,
        "verification_status": t.verification_status.value,
        "rating_avg": round(t.rating_avg, 2), "rating_count": t.rating_count,
        "subjects": [ts.subject.name for ts in t.subjects],
        "skills": [ts.skill.name for ts in t.skills],
        "levels": [tl.level.code for tl in t.levels],
        "min_price_pkr": min(prices) if prices else None,
        "services_count": len(approved), "is_favourite": favourite,
    }


def teacher_detail(t: TeacherProfile, favourite: bool = False) -> dict:
    data = teacher_card(t, favourite)
    data["services"] = [service_out(s) for s in t.services if s.status.value == "APPROVED"]
    data["availability"] = [availability_out(a) for a in t.availability]
    return data


def booking_out(b: Booking) -> dict:
    return {"id": b.id, "student_id": b.student_id, "teacher_id": b.teacher_id,
            "teacher_name": b.service.teacher.user.full_name if b.service else None,
            "service_id": b.service_id,
            "service_title": b.service.title if b.service else None,
            "starts_at": b.starts_at.isoformat(), "ends_at": b.ends_at.isoformat(),
            "status": b.status.value, "price_pkr": b.price_pkr_snapshot,
            "message": b.message, "created_at": b.created_at.isoformat()}


def trial_out(t: TrialRequest, teacher_name: str | None = None, student_name: str | None = None) -> dict:
    return {"id": t.id, "student_id": t.student_id, "teacher_id": t.teacher_id,
            "teacher_name": teacher_name, "student_name": student_name,
            "starts_at": t.starts_at.isoformat(), "ends_at": t.ends_at.isoformat(),
            "status": t.status.value, "message": t.message, "created_at": t.created_at.isoformat()}


def notification_out(n: Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
            "is_read": n.is_read, "created_at": n.created_at.isoformat()}
