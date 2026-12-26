from datetime import timedelta

from tests.conftest import auth, login, next_weekday_at, register


def _teachers(client):
    r = client.get("/api/v1/marketplace/teachers",
                   params={"q": "Demo", "page_size": 50})
    assert r.status_code == 200, r.text
    return sorted(r.json()["items"],
                  key=lambda teacher: not teacher["full_name"].endswith("(Demo)"))


def test_marketplace_search_and_filters(client):
    items = _teachers(client)
    assert len(items) >= 4  # seeded demo teachers
    maths = client.get("/api/v1/marketplace/teachers", params={"q": "Mathematics"}).json()
    assert maths["total"] >= 1
    assert all("Mathematics" in t["subjects"] or "mathematics" in (t["headline"] or "").lower()
               for t in maths["items"])
    budget = client.get("/api/v1/marketplace/teachers", params={"max_price": 2000}).json()
    assert all(t["min_price_pkr"] is not None and t["min_price_pkr"] <= 2000
               for t in budget["items"])
    level = client.get("/api/v1/marketplace/teachers", params={"level": "PHD"}).json()
    assert level["total"] >= 1 and all("PHD" in t["levels"] for t in level["items"])
    rated = client.get("/api/v1/marketplace/teachers", params={"min_rating": 4.9}).json()
    assert rated["items"] == []  # demo seed profiles do not invent review history
    by_price = client.get("/api/v1/marketplace/teachers",
                          params={"sort": "price_asc"}).json()["items"]
    prices = [t["min_price_pkr"] for t in by_price if t["min_price_pkr"] is not None]
    assert prices == sorted(prices)


def test_unverified_teacher_not_public(client):
    data = register(client, "pending.teacher@test.example", role="TEACHER", name="Pending Teacher")
    items = _teachers(client)
    assert all(t["full_name"] != "Pending Teacher" for t in items)
    detail = client.get(f"/api/v1/marketplace/teachers/{data['user']['id']}")
    assert detail.status_code == 404


def test_favourites(client):
    student = register(client, "fav@test.example")
    teacher = _teachers(client)[0]
    r = client.post(f"/api/v1/marketplace/favourites/{teacher['id']}",
                    headers=auth(student["access_token"]))
    assert r.status_code == 201
    favs = client.get("/api/v1/marketplace/favourites",
                      headers=auth(student["access_token"])).json()["items"]
    assert any(t["id"] == teacher["id"] for t in favs)
    client.delete(f"/api/v1/marketplace/favourites/{teacher['id']}",
                  headers=auth(student["access_token"]))
    favs = client.get("/api/v1/marketplace/favourites",
                      headers=auth(student["access_token"])).json()["items"]
    assert all(t["id"] != teacher["id"] for t in favs)


def test_trial_limit_three_teachers_and_duplicate(client):
    student = register(client, "trials@test.example")
    teachers = _teachers(client)
    assert len(teachers) >= 4
    start = next_weekday_at(10)
    for i, teacher in enumerate(teachers[:3]):
        r = client.post("/api/v1/bookings/trials", headers=auth(student["access_token"]), json={
            "teacher_id": teacher["id"],
            "starts_at": (start + timedelta(hours=i)).isoformat()})
        assert r.status_code == 201, r.text
    # Duplicate with same teacher
    r = client.post("/api/v1/bookings/trials", headers=auth(student["access_token"]), json={
        "teacher_id": teachers[0]["id"], "starts_at": (start + timedelta(hours=5)).isoformat()})
    assert r.status_code == 409
    # Fourth different teacher exceeds the cap
    r = client.post("/api/v1/bookings/trials", headers=auth(student["access_token"]), json={
        "teacher_id": teachers[3]["id"], "starts_at": (start + timedelta(hours=6)).isoformat()})
    assert r.status_code == 409 and "3" in r.json()["detail"]


def test_rejected_trial_frees_allowance(client):
    student = register(client, "rejected.trial@test.example")
    teacher = _teachers(client)[0]
    start = next_weekday_at(11)
    r = client.post("/api/v1/bookings/trials", headers=auth(student["access_token"]), json={
        "teacher_id": teacher["id"], "starts_at": start.isoformat()})
    assert r.status_code == 201, r.text
    trial_id = r.json()["id"]
    # Student cancels -> allowance freed, can re-request same teacher
    r = client.post(f"/api/v1/bookings/trials/{trial_id}/decision",
                    headers=auth(student["access_token"]), json={"decision": "cancel"})
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    r = client.post("/api/v1/bookings/trials", headers=auth(student["access_token"]), json={
        "teacher_id": teacher["id"], "starts_at": (start + timedelta(hours=2)).isoformat()})
    assert r.status_code == 201, r.text


def test_booking_conflicts_and_availability(client):
    student = register(client, "booker@test.example")
    other = register(client, "booker2@test.example")
    teacher = _teachers(client)[0]
    detail = client.get(f"/api/v1/marketplace/teachers/{teacher['id']}").json()
    service = detail["services"][0]
    start = next_weekday_at(12)
    r = client.post("/api/v1/bookings", headers=auth(student["access_token"]), json={
        "service_id": service["id"], "starts_at": start.isoformat()})
    assert r.status_code == 201, r.text
    # Same teacher, overlapping time, different student -> teacher conflict
    r = client.post("/api/v1/bookings", headers=auth(other["access_token"]), json={
        "service_id": service["id"], "starts_at": (start + timedelta(minutes=15)).isoformat()})
    assert r.status_code == 409
    # Same student overlapping with another teacher -> student conflict
    teacher2 = _teachers(client)[1]
    detail2 = client.get(f"/api/v1/marketplace/teachers/{teacher2['id']}").json()
    r = client.post("/api/v1/bookings", headers=auth(student["access_token"]), json={
        "service_id": detail2["services"][0]["id"],
        "starts_at": (start + timedelta(minutes=15)).isoformat()})
    assert r.status_code == 409
    # Outside availability (03:00 Karachi)
    night = next_weekday_at(3)
    r = client.post("/api/v1/bookings", headers=auth(other["access_token"]), json={
        "service_id": service["id"], "starts_at": night.isoformat()})
    assert r.status_code == 409


def test_booking_decision_flow_and_review(client):
    student = register(client, "reviewer@test.example")
    teacher = next(t for t in _teachers(client) if "Fatima Noor" in t["full_name"])
    detail = client.get(f"/api/v1/marketplace/teachers/{teacher['id']}").json()
    service = detail["services"][0]
    start = next_weekday_at(14)
    r = client.post("/api/v1/bookings", headers=auth(student["access_token"]), json={
        "service_id": service["id"], "starts_at": start.isoformat()})
    assert r.status_code == 201, r.text
    booking_id = r.json()["id"]
    # Student cannot confirm their own booking
    r = client.post(f"/api/v1/bookings/{booking_id}/decision",
                    headers=auth(student["access_token"]), json={"decision": "confirm"})
    assert r.status_code == 403
    # Demo teacher (owner) confirms then completes; invalid transition rejected
    teacher_login = login(client, "demo.teacher3@skillbridge.example")
    r = client.post(f"/api/v1/bookings/{booking_id}/decision",
                    headers=auth(teacher_login["access_token"]), json={"decision": "complete"})
    assert r.status_code == 409  # PENDING -> COMPLETED not allowed
    r = client.post(f"/api/v1/bookings/{booking_id}/decision",
                    headers=auth(teacher_login["access_token"]), json={"decision": "confirm"})
    assert r.status_code == 200
    r = client.post(f"/api/v1/bookings/{booking_id}/decision",
                    headers=auth(teacher_login["access_token"]), json={"decision": "complete"})
    assert r.status_code == 200 and r.json()["status"] == "COMPLETED"
    r = client.post(f"/api/v1/bookings/{booking_id}/review",
                    headers=auth(student["access_token"]),
                    json={"rating": 5, "comment": "Excellent session"})
    assert r.status_code == 201, r.text
    r = client.post(f"/api/v1/bookings/{booking_id}/review",
                    headers=auth(student["access_token"]), json={"rating": 4})
    assert r.status_code == 409  # one review per booking
