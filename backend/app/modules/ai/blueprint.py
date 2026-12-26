"""AI-01..AI-09 exactly per Blueprint v2 Section 8. Pure functions, no DB/HTTP.
Classical interpretable ML only, CPU only (DEC-05). Optional sklearn/NetworkX
used when installed; honest NOT_TRAINED / fallback otherwise (R-09/R-11).
No accuracy claims are made here; registry status stays baseline/not_started
until evaluated on held-out data."""
import math, re
from collections import Counter

# AI-01 IRT 2PL
GRID=[t/10 for t in range(-40,41)]
def _p(theta,a,b): return 1/(1+math.exp(-a*(theta-b)))
def irt_info(theta,a,b):
    q=_p(theta,a,b); return a*a*q*(1-q)
def irt_estimate(responses):
    ws=[]
    for t in GRID:
        w=math.exp(-t*t/2)
        for a,b,ok in responses:
            q=_p(t,a,b); w*=q if ok else (1-q)
        ws.append(w)
    z=sum(ws) or 1.0; post=[w/z for w in ws]
    mean=sum(t*w for t,w in zip(GRID,post))
    se=math.sqrt(sum((t-mean)**2*w for t,w in zip(GRID,post)))
    return mean,se
def irt_next_item(theta,bank,asked,topic_counts,cap=4):
    pool=[i for i in bank if i["id"] not in asked and topic_counts.get(i["topic"],0)<cap]
    return max(pool,key=lambda i:irt_info(theta,i["a"],i["b"])) if pool else None
def irt_should_stop(n,se): return n>=20 or (n>=15 and se<0.35)
def irt_score(theta): return round(100/(1+math.exp(-1.7*theta)))
def irt_skill_level(theta): return "easy" if theta<-0.5 else ("medium" if theta<0.5 else "hard")
def topic_mastery(responses_by_topic):
    out={}
    for topic,resps in responses_by_topic.items():
        if len(resps)<2: out[topic]={"mastery":None,"label":"not enough evidence"}; continue
        theta,_=irt_estimate(resps); m=1/(1+math.exp(-1.7*theta))
        out[topic]={"mastery":round(m,3),"label":"strong" if m>=0.70 else ("weak" if m<0.40 else "developing")}
    return out

# AI-02 Hybrid recommender
W_ITEM=dict(content=.40,budget=.20,availability=.20,level=.20)
W_COURSE=dict(content=.30,budget=.15,availability=.10,level=.15,success=.30)
def _renorm(w):
    s=sum(w.values()) or 1.0; return {k:v/s for k,v in w.items()}
def recommend(items,learner,kind="teacher",n_interactions=0,k=5,predictor_integrated=False):
    ok=[i for i in items if i.get("published",True) and i.get("verified",True)
        and i.get("price",0)<=learner.get("budget",10**9)
        and (not learner.get("slots") or bool(set(i.get("slots",[]))&set(learner["slots"])))
        and (not i.get("levels") or learner.get("level") in i["levels"])]
    w=dict(W_COURSE if kind=="course" else W_ITEM)
    if kind=="course" and not predictor_integrated: w.pop("success",None); w=_renorm(w)
    wc=0.30*min(1,n_interactions/500)
    w={t:v*(1-wc) for t,v in w.items()}; w["collab"]=wc
    ranked=[]
    for i in ok:
        terms=i.get("terms",{}); score=sum(w[t]*terms.get(t,0.0) for t in w)
        top=sorted(((w[t]*terms.get(t,0.0),t) for t in w),reverse=True)[:2]
        labels={"content":"matches your goals and interests","budget":"fits your budget",
                "availability":"matches your available time","level":"fits your academic level",
                "success":"is challenging but achievable","collab":"students like you chose it"}
        ranked.append({**i,"compatibility_pct":round(100*score),"score":round(score,4),
            "explanation":"Because it "+" and ".join(labels[t] for _,t in top if _>0) if any(s>0 for s,_ in top) else "Because it meets your filters",
            "ai_label":"AI recommendation (hybrid recommender AI-02)","fallback":"Rules-only ranking available"})
    return sorted(ranked,key=lambda x:x["score"],reverse=True)[:k]

# AI-03 Learning path (NetworkX if available, else Kahn topological sort)
TOPIC_GRAPH={  # seed/demo prerequisite DAG, Appendix B format
 "programming_fundamentals":[],"oop":["programming_fundamentals"],
 "data_structures":["programming_fundamentals"],"algorithms":["data_structures"],
 "databases":["programming_fundamentals"],"web_development":["programming_fundamentals","databases"],
 "ai_fundamentals":["algorithms","databases"],"security":["web_development","databases"],
 "research_methods":[],"literature_review":["research_methods"],
 "problem_formulation":["literature_review"],"experimental_design":["problem_formulation"],
 "academic_writing":["literature_review"],"publication":["academic_writing","experimental_design"]}
def build_path(mastery,targets,graph=None,thresh=0.70):
    graph=graph or TOPIC_GRAPH
    need=set(targets)
    frontier=list(targets)
    while frontier:
        t=frontier.pop()
        for pre in graph.get(t,[]):
            if pre not in need: need.add(pre); frontier.append(pre)
    need={t for t in need if mastery.get(t,0.0)<thresh}
    try:
        import networkx as nx
        G=nx.DiGraph()
        for t in need:
            G.add_node(t,b=0.0)
            for pre in graph.get(t,[]):
                if pre in need: G.add_edge(pre,t)
        order=list(nx.lexicographical_topological_sort(G,key=lambda t:(mastery.get(t,0.0),t)))
    except Exception:
        order=[]; remaining=set(need)
        while remaining:
            ready=sorted([t for t in remaining if not (set(graph.get(t,[]))&remaining)],
                         key=lambda t:(mastery.get(t,0.0),t))
            if not ready: break  # cycle guard
            order.append(ready[0]); remaining.remove(ready[0])
    return [{"topic":t,"reason":("Needed before "+next((x for x in need if t in graph.get(x,[])),"your goal"))
             if any(t in graph.get(x,[]) for x in need) else "Tied to your goal or a gap from your assessment"}
            for t in order]

# AI-04 Performance prediction (Ridge; NOT_TRAINED honesty)
def predict_performance(features,model=None):
    if not model or model.get("status")!="evaluated":
        return {"status":"NOT_TRAINED","prediction":None,
                "note":"No evaluated model in registry; success term omitted and weights renormalized (R-11)."}
    x=[features.get(k,0.0) for k in model["feature_names"]]
    pred=model["intercept"]+sum(c*v for c,v in zip(model["coefficients"],x))
    return {"status":"evaluated","prediction":max(0.0,min(1.0,pred)),"model_version":model.get("version")}
def train_ridge(X,y,alpha=1.0):
    """Real Ridge via sklearn when available; else closed-form normal equations."""
    try:
        from sklearn.linear_model import Ridge
        m=Ridge(alpha=alpha).fit(X,y)
        return {"coefficients":list(map(float,m.coef_)),"intercept":float(m.intercept_),"engine":"sklearn Ridge"}
    except Exception:
        n=len(X[0]); A=[[sum(row[i]*row[j] for row in X)+(alpha if i==j else 0) for j in range(n)] for i in range(n)]
        b=[sum(row[i]*yy for row,yy in zip(X,y)) for i in range(n)]
        # Gaussian elimination
        M=[row[:]+[b[i]] for i,row in enumerate(A)]
        for c in range(n):
            piv=max(range(c,n),key=lambda r:abs(M[r][c])); M[c],M[piv]=M[piv],M[c]
            d=M[c][c] or 1e-12; M[c]=[v/d for v in M[c]]
            for r in range(n):
                if r!=c and M[r][c]:
                    f=M[r][c]; M[r]=[v-f*w for v,w in zip(M[r],M[c])]
        return {"coefficients":[M[i][n] for i in range(n)],"intercept":0.0,"engine":"closed-form ridge (sklearn unavailable)"}

# AI-05 Stress risk (consent-gated; deterministic fallback)
BAND_ORDER={"low":0,"moderate":1,"high":2}
def stress_risk(consent,screening_band,features=None,model=None):
    if not consent:
        return {"band":screening_band,"source":"deterministic screening band only (no risk_model consent)",
                "calm_mode":screening_band in ("moderate","high")}
    if not model or model.get("status")!="evaluated":
        return {"band":screening_band,"source":"deterministic screening band (RF not evaluated; baseline only)",
                "calm_mode":screening_band in ("moderate","high")}
    # Evaluated sklearn model path (RandomForest vs LogisticRegression chosen at training)
    pred=model["estimator"].predict([features])[0]
    fused=max([screening_band,pred],key=lambda b:BAND_ORDER.get(b,0))
    return {"band":fused,"source":"fusion: max(screening, model)","calm_mode":fused in ("moderate","high")}

# AI-06 RAG retrieval: BM25 + dense cosine + RRF k=60, cited-or-refuse (R-10)
def _tokens(s): return re.findall(r"[\w\u0600-\u06FF]+",s.lower())
def bm25_rank(query,chunks):
    q=_tokens(query); docs=[_tokens(c["text"]) for c in chunks]
    N=len(docs) or 1; avg=sum(len(d) for d in docs)/N or 1
    df=Counter(t for d in docs for t in set(d)); scores=[]
    for d in docs:
        tf=Counter(d); s=0.0
        for t in q:
            if t not in tf: continue
            idf=math.log(1+(N-df[t]+0.5)/(df[t]+0.5))
            s+=idf*tf[t]*2.2/(tf[t]+1.2*(0.25+0.75*len(d)/avg))
        scores.append(s)
    return sorted(range(len(chunks)),key=lambda i:-scores[i]),scores
def cosine(a,b):
    d=sum(x*y for x,y in zip(a,b)); na=math.sqrt(sum(x*x for x in a)); nb=math.sqrt(sum(y*y for y in b))
    return d/(na*nb) if na and nb else 0.0
def rag_retrieve(query,chunks,query_embedding=None,top_k=5):
    if not chunks: return {"found":False,"answer":"Nothing relevant was found in the approved materials.","citations":[]}
    bm_order,bm_scores=bm25_rank(query,chunks)
    dense_order=[]
    if query_embedding and all(c.get("embedding") for c in chunks):
        dense_order=sorted(range(len(chunks)),key=lambda i:-cosine(query_embedding,chunks[i]["embedding"]))
    rrf={}
    for rank,i in enumerate(bm_order):
        if bm_scores[i]>0: rrf[i]=rrf.get(i,0)+1/(60+rank+1)
    for rank,i in enumerate(dense_order):
        rrf[i]=rrf.get(i,0)+1/(60+rank+1)
    if not rrf: return {"found":False,"answer":"Nothing relevant was found in the approved materials.","citations":[]}
    top=sorted(rrf,key=lambda i:-rrf[i])[:top_k]
    return {"found":True,"citations":[{"n":n+1,"chunk_id":chunks[i].get("id"),"title":chunks[i].get("title",""),
            "snippet":chunks[i]["text"][:300]} for n,i in enumerate(top)],
            "passages":[chunks[i]["text"] for i in top],
            "note":"Retrieval-only mode unless LLM provider configured; answer only from cited passages."}

# AI-07 Orchestrator: plain ordered Python, no agent framework (DEC-04)
def orchestrate(profile,items,mastery,targets,consent=False,screening_band="low"):
    steps=[]
    if not profile.get("has_assessment"):
        return {"next_action":"Take the adaptive assessment first","steps":["assessment_prompt"],"recommendations":[]}
    steps.append("learner_profile"); path=build_path(mastery,targets); steps.append("learning_path")
    pred=predict_performance(profile.get("features",{})); steps.append("performance_prediction:"+pred["status"])
    risk=stress_risk(consent,screening_band); steps.append("stress_risk")
    recs=recommend(items,profile,kind=profile.get("kind","teacher"),
                   n_interactions=profile.get("n_interactions",0),
                   predictor_integrated=pred["status"]=="evaluated"); steps.append("recommendations")
    return {"steps":steps,"path":path,"prediction":pred,"calm_mode":risk["calm_mode"],
            "recommendations":recs,"note":"Explanations cannot change order or numbers (FR-21)."}

# AI-08 Gamification rules
XP={"topic_done":10,"assessment_done":20,"class_attended":15,"assistant_question":5,"research_task":25,"certificate":30}
DAILY_CAP=100
def xp_for(event_type,already_today=0,assistant_today=0):
    if event_type=="assistant_question" and assistant_today>=3: return 0
    return max(0,min(XP.get(event_type,0),DAILY_CAP-already_today))
def level_for(total_xp):
    n=1
    while 50*(n+1)*n<=total_xp: n+=1
    return {"level":n,"xp":total_xp,"next_level_at":50*(n+1)*n}
def weekly_quests(path,calm_mode=False,theta=0.0):
    n=1 if calm_mode else 3
    return [{"topic":p["topic"],"title":f"Complete {p['topic'].replace('_',' ')}",
             "reward_xp":10,"deadline":None if calm_mode else "end_of_week","lighter":calm_mode}
            for p in path[:n]]

# AI-09 Screening scorer (deterministic, non-diagnostic)
def score_screening(phq9,gad7):
    if len(phq9)!=9 or len(gad7)!=7 or any(not 0<=x<=3 for x in phq9+gad7):
        raise ValueError("PHQ-9 needs 9 items and GAD-7 needs 7 items, each 0-3")
    p,g=sum(phq9),sum(gad7); urgent=phq9[8]>0
    band="high" if p>=15 or g>=15 else ("moderate" if p>=10 or g>=10 else "low")
    msg=("Thanks for sharing. Your answers suggest extra support might help. This is not a diagnosis. "
         "We can adjust your study pace, and you can see verified psychologists if you wish. You are in control."
         if band!="low" else
         "Thanks for checking in. Your answers suggest things feel manageable right now. "
         "This is a screening tool, not a diagnosis. You can repeat it any time.")
    return {"phq9_total":p,"gad7_total":g,"band":band,"urgent":urgent,"message":msg,
            "calm_mode":band in ("moderate","high") or urgent,
            "crisis_guidance":("You told us you may be having thoughts of hurting yourself. "
                "You are not alone and help is available now. If you are in immediate danger, "
                "contact local emergency services.") if urgent else None}

MODEL_REGISTRY=[
 {"id":"AI-01","name":"Adaptive assessment IRT 2PL","status":"baseline","metrics":None},
 {"id":"AI-02","name":"Hybrid recommender","status":"baseline","metrics":None},
 {"id":"AI-03","name":"Learning path DAG","status":"baseline","metrics":None},
 {"id":"AI-04","name":"Performance prediction Ridge","status":"not_started","metrics":None},
 {"id":"AI-05","name":"Stress risk RF vs LogReg","status":"baseline","metrics":None},
 {"id":"AI-06","name":"RAG assistant","status":"baseline","metrics":None},
 {"id":"AI-07","name":"Orchestrator","status":"baseline","metrics":None},
 {"id":"AI-08","name":"Gamification rules","status":"baseline","metrics":None},
 {"id":"AI-09","name":"Screening scorer","status":"baseline","metrics":None}]
