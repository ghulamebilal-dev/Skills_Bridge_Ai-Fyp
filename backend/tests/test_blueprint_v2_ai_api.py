"""Blueprint v2 AI-01..09 + canonical API tests."""
from app.modules.ai.blueprint import *
from tests.conftest import auth, register

def test_irt():
    theta,se=irt_estimate([(1.0,0.0,True)]*10); assert theta>0 and se<1
    assert irt_skill_level(-1)=="easy" and irt_score(0)==50 and irt_should_stop(20,9)
    bank=[{"id":1,"topic":"oop","a":1.2,"b":0},{"id":2,"topic":"oop","a":0.8,"b":2}]
    assert irt_next_item(0,bank,set(),{})["id"]==1
def test_recommender_hard_filters_and_explanation():
    items=[{"id":1,"price":500,"published":True,"verified":True,"levels":["bs"],"slots":["mon"],"terms":{"content":1,"budget":1,"availability":1,"level":1}},
           {"id":2,"price":99999,"published":True,"verified":True,"levels":["bs"],"slots":["mon"],"terms":{"content":1}}]
    out=recommend(items,{"budget":1000,"level":"bs","slots":["mon"]})
    assert [x["id"] for x in out]==[1] and out[0]["compatibility_pct"]>90 and "Because" in out[0]["explanation"]
def test_path_prereqs():
    topics=[p["topic"] for p in build_path({},"algorithms".split())]
    assert topics.index("programming_fundamentals")<topics.index("data_structures")<topics.index("algorithms")
def test_prediction_not_trained_honesty():
    assert predict_performance({})["status"]=="NOT_TRAINED"
    m=train_ridge([[1,0],[0,1],[1,1]],[1,2,3]); assert len(m["coefficients"])==2
def test_stress_consent_and_fallback():
    assert stress_risk(False,"moderate")["calm_mode"] is True
    assert "not evaluated" in stress_risk(True,"low")["source"]
def test_rag_cited_or_refuse():
    assert rag_retrieve("quantum",["x"] and [{"id":1,"title":"DS","text":"binary search tree"}])["found"] is False
    out=rag_retrieve("binary search",[{"id":1,"title":"DS","text":"binary search halves the array"}])
    assert out["found"] and out["citations"][0]["n"]==1
def test_orchestrator_and_gamification():
    assert orchestrate({"has_assessment":False},[],{},[])["next_action"]
    assert xp_for("certificate")==30 and xp_for("topic_done",already_today=95)==5
    assert level_for(100)["level"]==2 and len(weekly_quests(build_path({},["algorithms"]),calm_mode=True))==1
def test_screening_scorer_crisis():
    r=score_screening([0]*8+[1],[0]*7); assert r["urgent"] and r["crisis_guidance"]
    assert "not a diagnosis" in score_screening([0]*9,[0]*7)["message"]
def test_canonical_api_and_admin_403(client):
    r=client.post("/api/v1/auth/register",json={"email":"adminx@test.example","password":"Password1234","full_name":"Admin X","role":"ADMIN"})
    assert r.status_code==403
    u=register(client,"v2student@test.example"); h=auth(u["access_token"])
    assert client.get("/api/v1/crisis-contacts").status_code==200
    assert client.get("/api/v1/me",headers=h).json()["role"]=="STUDENT"
    assert client.get("/api/v1/recommendations?type=teacher",headers=h).status_code==200
    assert client.get("/api/v1/learning-path",headers=h).json()["items"]
    s=client.post("/api/v1/screening/submit",headers=h,json={"phq9":[0]*8+[2],"gad7":[0]*7,"consent":True,"adult_attestation":True})
    assert s.status_code==200 and s.json()["urgent"] and s.json()["crisis_contacts"]
    assert client.get("/api/v1/pace",headers=h).json()["calm_mode"] is True
    assert client.get("/api/v1/certificates/NOPE12345678/verify").json()["valid"] is False
    a=client.post("/api/v1/assistant/ask",headers=h,json={"question":"binary search?"})
    assert a.json()["found"] is False
