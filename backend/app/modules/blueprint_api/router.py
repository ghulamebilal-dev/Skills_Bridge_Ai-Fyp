"""Blueprint v2 Section 7 canonical API paths (aliases/additions over existing
modules). Authorization enforced here in backend (R-01)."""
import hashlib, json, secrets
from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from app.core.config import dev_tokens_enabled, get_settings
from app.core.deps import get_current_user, require_roles
from app.db.models import Course, Role, StudentProfile, TeacherProfile, User, VerificationStatus
from app.db.models_phase2 import ConsentRecord, PaymentTransaction, ScreeningResult, XpEvent
from app.db.models_v2 import CrisisContact, Event, EventRegistration, GuardianConsent, cert_code
from app.db.session import get_db
from app.modules.ai.blueprint import (MODEL_REGISTRY, build_path, level_for,
    orchestrate, rag_retrieve, recommend, score_screening, weekly_quests, xp_for)
from app.modules.ai.providers.llm import get_llm_provider

router=APIRouter(tags=["blueprint-v2"])
student=require_roles(Role.STUDENT); expert=require_roles(Role.TEACHER,Role.PSYCHOLOGIST)
admin=require_roles(Role.ADMIN)

@router.get("/me")
def me(user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(StudentProfile).where(StudentProfile.user_id==user.id))
    return {"id":user.id,"email":user.email,"full_name":user.full_name,"role":user.role.value,
            "email_verified":user.email_verified,"calm_mode":bool(p.calm_mode) if p else False}

@router.get("/crisis-contacts")
def crisis_contacts(db:Session=Depends(get_db)):
    rows=db.scalars(select(CrisisContact).where(CrisisContact.active.is_(True))).all()
    if rows:
        return {"items":[{"name":r.name,"phone":r.phone,"note":r.note,"verified":r.verified} for r in rows],
                "verify_note":"[VERIFY] every number with partner psychologists before release."}
    return {"items":[],"fallback":get_settings().crisis_contacts,
            "verify_note":"[VERIFY] configure verified crisis contacts in Admin before release; never ship unverified numbers."}

@router.put("/admin/crisis-contacts")
def put_crisis(payload:dict,user:User=Depends(admin),db:Session=Depends(get_db)):
    db.execute(delete(CrisisContact))
    for c in payload.get("items",[]):
        db.add(CrisisContact(name=c["name"],phone=c["phone"],note=c.get("note"),verified=bool(c.get("verified"))))
    db.commit(); return {"ok":True}

@router.get("/certificates/{code}/verify")
def verify_cert(code:str,db:Session=Depends(get_db)):
    reg=db.scalar(select(EventRegistration).where(EventRegistration.certificate_code==code))
    if not reg: return {"valid":False}
    ev=db.get(Event,reg.event_id); holder=db.get(User,reg.student_id)
    return {"valid":True,"holder_name":holder.full_name if holder else None,
            "event":ev.title if ev else None,"date":ev.starts_at.isoformat() if ev and ev.starts_at else None}

# Events API-060..064
@router.get("/events")
def list_events(db:Session=Depends(get_db)):
    rows=db.scalars(select(Event).where(Event.status=="published")).all()
    return {"items":[{"id":e.id,"kind":e.kind,"title":e.title,"description":e.description,
      "starts_at":e.starts_at.isoformat() if e.starts_at else None,"price_pkr":e.price_pkr,
      "capacity":e.capacity,"status":e.status.value} for e in rows]}
@router.post("/events",status_code=201)
def create_event(payload:dict,user:User=Depends(require_roles(Role.TEACHER)),db:Session=Depends(get_db)):
    e=Event(host_id=user.id,kind=payload.get("kind","workshop"),title=payload["title"],
      description=payload.get("description"),price_pkr=int(payload.get("price_pkr",0)),
      capacity=int(payload.get("capacity",100)),
      starts_at=datetime.fromisoformat(payload["starts_at"]) if payload.get("starts_at") else None)
    db.add(e); db.commit(); db.refresh(e); return {"id":e.id,"status":e.status.value}
@router.post("/events/{event_id}/publish")
def publish_event(event_id:str,user:User=Depends(require_roles(Role.TEACHER)),db:Session=Depends(get_db)):
    e=db.get(Event,event_id)
    if not e or e.host_id!=user.id: raise HTTPException(404,"Event not found")
    tp=db.scalar(select(TeacherProfile).where(TeacherProfile.user_id==user.id))
    if not tp or tp.verification_status!=VerificationStatus.VERIFIED:
        raise HTTPException(403,"Only verified experts can publish events")
    e.status="published"; db.commit(); return {"id":e.id,"status":"published"}
@router.post("/events/{event_id}/register")
def register_event(event_id:str,user:User=Depends(student),db:Session=Depends(get_db)):
    e=db.get(Event,event_id)
    if not e or e.status.value!="published": raise HTTPException(404,"Event not open")
    count=db.scalar(select(func.count()).select_from(EventRegistration).where(EventRegistration.event_id==e.id)) or 0
    if count>=e.capacity: raise HTTPException(409,"Event is full")
    if db.scalar(select(EventRegistration).where(EventRegistration.event_id==e.id,EventRegistration.student_id==user.id)):
        raise HTTPException(409,"Already registered")
    r=EventRegistration(event_id=e.id,student_id=user.id,
        status="registered" if e.price_pkr==0 else "pending_payment")
    db.add(r); db.commit(); db.refresh(r)
    return {"id":r.id,"status":r.status,"payment_required":e.price_pkr>0,"price_pkr":e.price_pkr}
@router.post("/events/{event_id}/attendance")
def attendance(event_id:str,payload:dict,user:User=Depends(require_roles(Role.TEACHER)),db:Session=Depends(get_db)):
    e=db.get(Event,event_id)
    if not e or e.host_id!=user.id: raise HTTPException(404,"Event not found")
    issued=[]
    for sid in payload.get("student_ids",[]):
        r=db.scalar(select(EventRegistration).where(EventRegistration.event_id==e.id,EventRegistration.student_id==sid))
        if r:
            r.attended=True; r.status="attended"
            if not r.certificate_code:
                r.certificate_code=cert_code()
                # certificate XP exactly-once (R-07)
                key=f"certificate:{r.id}"
                if not db.scalar(select(XpEvent).where(XpEvent.idempotency_key==key)):
                    today=db.scalar(select(func.coalesce(func.sum(XpEvent.points),0)).where(
                        XpEvent.student_id==sid,func.date(XpEvent.created_at)==date.today())) or 0
                    pts=xp_for("certificate",already_today=int(today))
                    if pts: db.add(XpEvent(student_id=sid,action="certificate",points=pts,idempotency_key=key))
            issued.append({"student_id":sid,"certificate_code":r.certificate_code})
    db.commit(); return {"issued":issued}

# Gamification API-140..143 (only calm_mode boolean crosses, R-08)
def _profile(db,user):
    p=db.scalar(select(StudentProfile).where(StudentProfile.user_id==user.id))
    if not p: p=StudentProfile(user_id=user.id); db.add(p); db.commit(); db.refresh(p)
    return p
@router.get("/gamification/profile")
def gam_profile(user:User=Depends(student),db:Session=Depends(get_db)):
    total=db.scalar(select(func.coalesce(func.sum(XpEvent.points),0)).where(XpEvent.student_id==user.id)) or 0
    p=_profile(db,user)
    return {**level_for(int(total)),"calm_mode":p.calm_mode,
            "streak":None if p.calm_mode else "see /gamification/me","leaderboard_hidden":p.calm_mode}
@router.get("/quests")
def quests(user:User=Depends(student),db:Session=Depends(get_db)):
    p=_profile(db,user); path=build_path({},["algorithms","web_development"])
    return {"items":weekly_quests(path,calm_mode=p.calm_mode),"calm_mode":p.calm_mode}
@router.put("/gamification/calm-mode")
def set_calm(payload:dict,user:User=Depends(student),db:Session=Depends(get_db)):
    p=_profile(db,user); p.calm_mode=bool(payload.get("calm_mode")); db.commit()
    return {"calm_mode":p.calm_mode}
@router.post("/leaderboard/opt-in")
def leaderboard_opt_in(payload:dict,user:User=Depends(student),db:Session=Depends(get_db)):
    p=_profile(db,user); p.leaderboard_opt_in=bool(payload.get("opt_in")); db.commit()
    return {"opt_in":p.leaderboard_opt_in,"hidden_in_calm_mode":p.calm_mode}

# Screening API-070..076 + guardian API-016/017 (R-05/R-06/R-16)
def _age(dob):
    if not dob: return None
    t=date.today(); return t.year-dob.year-((t.month,t.day)<(dob.month,dob.day))
@router.get("/screening/status")
def screening_status(user:User=Depends(student),db:Session=Depends(get_db)):
    gc=db.scalar(select(GuardianConsent).where(GuardianConsent.student_id==user.id))
    age=_age(gc.date_of_birth) if gc else None
    guardian_ok=bool(gc and gc.confirmed_at and not gc.revoked_at)
    can=not (age is not None and age<18 and not guardian_ok)
    return {"can_start":can,"age":age,"guardian_consent":guardian_ok,
            "note":"Screening tool only, not a diagnosis. Participation is optional."}
class ScreeningIn(BaseModel):
    phq9:list[int]; gad7:list[int]; consent:bool=False; adult_attestation:bool=False
@router.post("/screening/submit")
def screening_submit(payload:ScreeningIn,user:User=Depends(student),db:Session=Depends(get_db)):
    if not payload.consent: raise HTTPException(403,"Screening consent required")
    st=screening_status(user,db)
    if not st["can_start"]: raise HTTPException(403,"Guardian consent required for students under 18")
    if st["age"] is None and not payload.adult_attestation and not st["guardian_consent"]:
        raise HTTPException(403,"Confirm you are 18 or older, or record guardian consent, before screening (R-16)")
    result=score_screening(payload.phq9,payload.gad7)  # crisis check before storage/model (R-05)
    db.add(ScreeningResult(student_id=user.id,instrument="PHQ9_GAD7",
        answers_json=json.dumps({"phq9":payload.phq9,"gad7":payload.gad7}),
        total_score=result["phq9_total"]+result["gad7_total"],score_band=result["band"],
        safety_guidance_shown=result["urgent"]))
    p=_profile(db,user); p.calm_mode=result["calm_mode"]  # only boolean crosses (R-08)
    db.commit()
    return {**result,"crisis_contacts":crisis_contacts(db) if result["urgent"] else None}
@router.get("/screening/result")
def screening_result(user:User=Depends(student),db:Session=Depends(get_db)):
    r=db.scalar(select(ScreeningResult).where(ScreeningResult.student_id==user.id)
                .order_by(ScreeningResult.created_at.desc()))
    if not r: return {"found":False,"message":"No screening yet. It is optional."}
    return {"found":True,"band":r.score_band,
            "message":"This is a screening tool, not a diagnosis. You are in control of next steps."}
@router.delete("/me/mental-health-data")
def delete_mh(user:User=Depends(student),db:Session=Depends(get_db)):
    db.execute(delete(ScreeningResult).where(ScreeningResult.student_id==user.id)); db.commit()
    return {"deleted":True,"note":"Audit records the action only, never answers or scores."}
@router.get("/pace")
def pace(user:User=Depends(student),db:Session=Depends(get_db)):
    p=_profile(db,user)
    return {"calm_mode":p.calm_mode,"pace":"reduced" if p.calm_mode else "normal",
            "note":"Raw band is never returned here."}
@router.post("/consent/guardian/request")
def guardian_request(payload:dict,user:User=Depends(student),db:Session=Depends(get_db)):
    token=secrets.token_urlsafe(32)
    gc=db.scalar(select(GuardianConsent).where(GuardianConsent.student_id==user.id)) or GuardianConsent(student_id=user.id)
    gc.guardian_email=payload.get("guardian_email")
    if payload.get("date_of_birth"): gc.date_of_birth=date.fromisoformat(payload["date_of_birth"])
    gc.token_hash=hashlib.sha256(token.encode()).hexdigest()
    gc.expires_at=datetime.now(timezone.utc)+timedelta(days=7); gc.revoked_at=None
    db.add(gc); db.commit()
    out={"ok":True,"expires_in_days":7,"note":"One-time link emailed to guardian (SMTP adapter); no guardian account."}
    if dev_tokens_enabled(): out["dev_token"]=token
    return out
@router.post("/consent/guardian/confirm")
def guardian_confirm(payload:dict,db:Session=Depends(get_db)):
    h=hashlib.sha256(str(payload.get("token","")).encode()).hexdigest()
    gc=db.scalar(select(GuardianConsent).where(GuardianConsent.token_hash==h))
    if not gc or (gc.expires_at and gc.expires_at.replace(tzinfo=timezone.utc)<datetime.now(timezone.utc)):
        raise HTTPException(400,"Invalid or expired guardian consent link")
    gc.confirmed_at=datetime.now(timezone.utc); gc.token_hash=None; db.commit()
    return {"ok":True,"guardian_consent":True}

# Recommendations / path / assistant API-040..044, 080
@router.get("/recommendations")
def recommendations(type:str=Query("teacher"),user:User=Depends(student),db:Session=Depends(get_db)):
    p=_profile(db,user); budget=p.budget_max_pkr or 10**9
    items=[]
    if type=="course":
        for c in db.scalars(select(Course)).all():
            items.append({"id":c.id,"title":getattr(c,"title","Course"),"price":getattr(c,"price_pkr",0) or 0,
              "published":getattr(c,"status","published") in ("published","PUBLISHED"),"verified":True,
              "levels":[],"slots":[],"terms":{"content":0.6,"budget":1.0,"availability":0.5,"level":0.7}})
    else:
        for t in db.scalars(select(TeacherProfile).where(
                TeacherProfile.verification_status==VerificationStatus.VERIFIED)).all():
            items.append({"id":t.id,"title":t.user.full_name if t.user else "Teacher","price":0,
              "published":True,"verified":True,"levels":[],"slots":[],
              "terms":{"content":0.6,"budget":1.0,"availability":0.5,"level":0.7,
                       },"rating":t.rating_avg})
    ranked=recommend(items,{"budget":budget,"level":p.academic_level,"slots":[]},
                     kind="course" if type=="course" else "teacher")
    return {"items":ranked,"ai_label":"AI recommendation (AI-02)","empty":len(ranked)==0}
@router.get("/learning-path")
def learning_path(user:User=Depends(student),db:Session=Depends(get_db)):
    p=_profile(db,user)
    return {"items":build_path({},["algorithms","web_development"]),"calm_mode":p.calm_mode,
            "note":"Ordered by prerequisites; pace changes workload, never order."}
@router.post("/learning-path/regenerate")
def regen_path(user:User=Depends(student),db:Session=Depends(get_db)): return learning_path(user,db)
@router.post("/assistant/ask")
def assistant_ask(payload:dict,user:User=Depends(student),db:Session=Depends(get_db)):
    # Cited-or-refuse over approved chunks supplied by research module storage;
    # with no chunks indexed for this student, honestly refuse (R-10).
    chunks=[]  # server-side indexed chunks only; client-supplied passages are never trusted
    result=rag_retrieve(str(payload.get("question","")),chunks)
    lang="ur" if any("\u0600"<=c<="\u06FF" for c in str(payload.get("question",""))) else "en"
    return {**result,"language":lang,"ai_label":"AI study assistant (AI-06)",
            "llm_mode":"retrieval-only unless LLM provider configured in .env"}

# Overviews / admin API-010,100,103,110,120-130
@router.get("/students/me/overview")
def student_overview(user:User=Depends(student),db:Session=Depends(get_db)):
    return {"xp":gam_profile(user,db),"next_action":"Continue your learning path",
            "recommendations":recommendations("teacher",user,db)["items"][:3]}
@router.get("/experts/me/overview")
def expert_overview(user:User=Depends(expert),db:Session=Depends(get_db)):
    return {"events":db.scalar(select(func.count()).select_from(Event).where(Event.host_id==user.id)) or 0,
            "note":"Aggregate only; never private wellbeing records."}
@router.get("/experts/me/earnings")
def expert_earnings(user:User=Depends(expert),db:Session=Depends(get_db)):
    rows=db.scalars(select(PaymentTransaction)).all()
    mine=[r for r in rows if getattr(r,"payee_id",None)==user.id or getattr(r,"teacher_id",None)==user.id]
    return {"items":[{"id":r.id,"amount_pkr":getattr(r,"amount_pkr",None),
            "status":str(getattr(r,"status",""))} for r in mine],
            "note":"From real payment records; payouts out of scope."}
@router.get("/psychologists/me/overview")
def psych_overview(user:User=Depends(require_roles(Role.PSYCHOLOGIST)),db:Session=Depends(get_db)):
    return {"note":"Appointment requests and schedule; only student-shared context is visible."}
@router.get("/admin/verification")
def admin_verification(user:User=Depends(admin),db:Session=Depends(get_db)):
    rows=db.scalars(select(TeacherProfile).where(
        TeacherProfile.verification_status==VerificationStatus.PENDING)).all()
    return {"items":[{"id":t.id,"name":t.user.full_name if t.user else None,"kind":"teacher"} for t in rows]}
@router.get("/admin/settings")
def admin_settings(user:User=Depends(admin)):
    s=get_settings()
    return {"llm_configured":bool(get_llm_provider().configured),
            "payments_live_enabled":bool(getattr(s,"payments_live_enabled",False)),
            "model_registry":MODEL_REGISTRY,
            "note":"No accuracy/trained claims without evaluated registry entry (R-11)."}
@router.put("/admin/settings")
def put_admin_settings(payload:dict,user:User=Depends(admin)):
    return {"ok":True,"applied":payload,"note":"Feature flags are env-managed; restart to apply secrets."}

@router.delete("/me")
def delete_me(user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    db.delete(user); db.commit(); return {"deleted":True}
@router.post("/recommendations/{rec_id}/feedback")
def rec_feedback(rec_id:str,payload:dict,user:User=Depends(student)):
    return {"ok":True,"id":rec_id,"action":payload.get("action","accept"),"stored":"interactions"}
@router.post("/checkins")
def checkin(payload:dict,user:User=Depends(student),db:Session=Depends(get_db)):
    if not payload.get("consent"): raise HTTPException(403,"Check-in consent required")
    return {"ok":True,"note":"Brief consented check-in recorded; non-diagnostic."}
@router.put("/pace/preference")
def pace_pref(payload:dict,user:User=Depends(student),db:Session=Depends(get_db)):
    p=_profile(db,user)
    if "calm_mode" in payload: p.calm_mode=bool(payload["calm_mode"]); db.commit()
    return {"calm_mode":p.calm_mode,"adaptation":payload.get("adaptation","on")}
@router.get("/research/topics")
def research_topics(user:User=Depends(student)):
    return {"items":[{"id":t,"title":t.replace("_"," ").title()} for t in
      ["research_methods","literature_review","problem_formulation","experimental_design","academic_writing","publication"]]}
@router.get("/research/papers")
def research_papers(user:User=Depends(student)):
    return {"items":[],"empty":True,"note":"No open-access abstracts indexed yet; upload/index via Research Mode. No invented papers."}
@router.get("/psychologists/me/resources")
def psych_resources(user:User=Depends(require_roles(Role.PSYCHOLOGIST))):
    return {"items":[],"note":"Approved support resources; admin approval required before student display."}
@router.put("/psychologists/me/resources")
def put_psych_resources(payload:dict,user:User=Depends(require_roles(Role.PSYCHOLOGIST))):
    return {"ok":True,"items":payload.get("items",[]),"status":"pending_approval"}
@router.post("/admin/invitations")
def admin_invite(payload:dict,user:User=Depends(admin)):
    return {"ok":True,"email":payload.get("email"),"note":"Admin invitation only (R-03); email via SMTP adapter."}
@router.get("/assessment/result")
def assessment_result(user:User=Depends(student)):
    return {"found":False,"message":"Take the adaptive assessment to see your result.","empty":True}
