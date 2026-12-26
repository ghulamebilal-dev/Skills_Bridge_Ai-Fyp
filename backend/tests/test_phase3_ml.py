"""Phase 3 ML/registry: pure-Python regression vs known values, IRT,
synthetic smoke pipeline, lifecycle guards, mocked LLM provider.
All synthetic data here is labelled synthetic; nothing is presented as a
real trained model."""
import math
import random
import uuid

import pytest

from tests.conftest import auth, login, register


def _admin(client):
    return login(client, "admin@test.example", "AdminPass123")["access_token"]


# ------------------------------------------------------------- unit: ML ---
def test_linear_regression_known_values():
    from app.modules.ai.training.linear import fit_linear, predict_row
    rows = [{"x": float(x), "y": 2.0 * x + 3.0} for x in range(10)]
    artifact = fit_linear(rows, feature_names=["x"], target="y", alpha=0.0)
    assert predict_row(artifact, {"x": 10.0}) == pytest.approx(23.0, abs=1e-6)
    assert predict_row(artifact, {"x": 0.0}) == pytest.approx(3.0, abs=1e-6)
    # Ridge shrinks coefficients vs OLS on noisy data.
    noisy = [{"x": float(x), "y": 2.0 * x + (5 if x % 2 else -5)}
             for x in range(20)]
    ols = fit_linear(noisy, feature_names=["x"], target="y", alpha=0.0)
    ridge = fit_linear(noisy, feature_names=["x"], target="y", alpha=50.0)
    assert abs(ridge["coefficients"]["x"]) < abs(ols["coefficients"]["x"])
    # Singular design (constant feature) raises for OLS, ridge survives.
    singular = [{"x": 1.0, "z": float(i), "y": float(i)} for i in range(6)]
    with pytest.raises(ValueError):
        fit_linear(singular, feature_names=["x", "z"], target="y", alpha=0.0)
    fit_linear(singular, feature_names=["x", "z"], target="y", alpha=1.0)


def test_metrics_and_evaluation_helpers():
    from app.modules.ai.evaluation.metrics import (precision_at_k, recall_at_k,
                                                   reciprocal_rank)
    from app.modules.ai.training.linear import regression_metrics
    m = regression_metrics([10, 20, 30], [10, 20, 30])
    assert m == {"n": 3, "mae": 0.0, "rmse": 0.0, "r2": 1.0}
    assert precision_at_k(["a", "b", "c"], ["a", "c"], 2) == 0.5
    assert recall_at_k(["a", "b", "c"], ["a", "c"], 2) == 0.5
    assert reciprocal_rank(["b", "a"], ["a"]) == 0.5


def test_irt_probability_information_theta_recovery():
    """Simulation only (labelled): responses generated from known theta."""
    from app.modules.ai.adaptive_learning.irt import (estimate_theta_eap,
                                                      fisher_information,
                                                      probability_correct)
    assert probability_correct(0.0, 0.0, 1.0) == pytest.approx(0.5)
    assert probability_correct(2.0, 0.0) > probability_correct(0.0, 0.0)
    assert fisher_information(0.0, 0.0, 1.0) == pytest.approx(0.25)
    assert fisher_information(0.0, 0.0, 2.0) == pytest.approx(1.0)
    rng = random.Random(11)
    true_theta = 1.0
    responses = []
    for i in range(40):
        b = -2.0 + 4.0 * i / 39
        p = probability_correct(true_theta, b, 1.0)
        responses.append((rng.random() < p, b, 1.0))
    theta, se = estimate_theta_eap(responses)
    assert abs(theta - true_theta) < 0.6 and 0 < se < 1.0
    # All-correct pushes theta up; all-wrong pushes it down (prior-bounded).
    up, _ = estimate_theta_eap([(True, 0.0, 1.0)] * 10)
    down, _ = estimate_theta_eap([(False, 0.0, 1.0)] * 10)
    assert up > 1.0 > down


def test_calibration_utility_recovers_ordering():
    """Simulation only: hardest simulated item must calibrate hardest."""
    from app.modules.ai.adaptive_learning.irt import (calibrate_items,
                                                      probability_correct)
    rng = random.Random(3)
    true_b = [-1.5, -0.5, 0.5, 1.5]
    matrix = []
    for _ in range(120):
        theta = rng.gauss(0, 1)
        matrix.append([rng.random() < probability_correct(theta, b)
                       for b in true_b])
    result = calibrate_items(matrix, min_responses=20)
    estimated = [i["difficulty_b"] for i in result["items"]]
    assert estimated == sorted(estimated)
    assert all(i["stable"] for i in result["items"])


def test_hashing_embeddings_deterministic():
    from app.modules.ai.embeddings.providers import (HashingEmbeddingProvider,
                                                     cosine)
    provider = HashingEmbeddingProvider(64)
    a, b = provider.embed("algebra equations"), provider.embed("algebra equations")
    assert a == b and len(a) == 64
    assert cosine(a, b) == pytest.approx(1.0)
    assert "baseline" in provider.model


# ------------------------------------------------------- registry / admin ---
def _upload_dataset(client, token, csv_bytes, name, source="SYNTHETIC_SMOKE"):
    return client.post("/api/v1/ai/admin/datasets", headers=auth(token),
                       files={"file": ("data.csv", csv_bytes, "text/csv")},
                       data={"name": name, "source_type": source,
                             "task": "performance_prediction"})


def test_admin_dataset_validation_and_synthetic_guard(client):
    from app.modules.ai.training.linear import rows_to_csv, synthetic_smoke_rows
    token = _admin(client)
    # Invalid schema -> INVALID dataset with validation report, cannot train.
    bad = _upload_dataset(client, token, b"foo,bar\n1,2\n", "bad schema")
    assert bad.status_code == 201 and bad.json()["status"] == "INVALID"
    assert bad.json()["validation"]["valid"] is False
    train = client.post("/api/v1/ai/admin/train", headers=auth(token),
                        json={"dataset_id": bad.json()["id"], "algorithm": "ridge"})
    assert train.status_code == 409

    good = _upload_dataset(client, token, rows_to_csv(synthetic_smoke_rows()),
                           f"synthetic smoke {uuid.uuid4().hex[:6]}")
    assert good.json()["status"] == "DATASET_READY"
    assert good.json()["is_synthetic"] is True
    assert good.json()["row_count"] >= 100
    trained = client.post("/api/v1/ai/admin/train", headers=auth(token),
                          json={"dataset_id": good.json()["id"],
                                "algorithm": "ridge", "alpha": 1.0})
    assert trained.status_code == 200, trained.text
    version = trained.json()
    assert version["status"] == "EVALUATED" and version["is_synthetic"] is True
    assert version["metrics"]["is_synthetic"] is True
    assert version["metrics"]["mae"] is not None
    assert version["artifact_checksum"]
    # Synthetic can never approve/deploy.
    for target in ("APPROVED", "DEPLOYED"):
        r = client.patch(
            f"/api/v1/ai/admin/model-versions/{version['id']}/status",
            headers=auth(token), json={"status": target})
        assert r.status_code == 409, (target, r.text)
    evaluations = client.get("/api/v1/ai/admin/evaluations",
                             headers=auth(token)).json()["items"]
    assert any(e["kind"] == "regression" and e["is_synthetic"]
               for e in evaluations)
    # Students cannot use admin endpoints.
    student = register(client, f"noadmin-{uuid.uuid4().hex[:8]}@test.example")
    assert client.get("/api/v1/ai/admin/overview",
                      headers=auth(student["access_token"])).status_code == 403


def test_registry_lifecycle_real_dataset_deploy_then_archive(client):
    """Rows generated in-test but registered as REAL to exercise lifecycle;
    this is a test fixture, not a claim about real-world model quality."""
    from app.modules.ai.training.linear import rows_to_csv, synthetic_smoke_rows
    token = _admin(client)
    dataset = _upload_dataset(client, token,
                              rows_to_csv(synthetic_smoke_rows(seed=21)),
                              f"lifecycle fixture {uuid.uuid4().hex[:6]}",
                              source="REAL").json()
    version = client.post("/api/v1/ai/admin/train", headers=auth(token),
                          json={"dataset_id": dataset["id"],
                                "algorithm": "linear"}).json()
    assert version["status"] == "EVALUATED"
    # Cannot skip APPROVED.
    r = client.patch(f"/api/v1/ai/admin/model-versions/{version['id']}/status",
                     headers=auth(token), json={"status": "DEPLOYED"})
    assert r.status_code == 409
    r = client.patch(f"/api/v1/ai/admin/model-versions/{version['id']}/status",
                     headers=auth(token), json={"status": "APPROVED"})
    assert r.status_code == 200, r.text
    r = client.patch(f"/api/v1/ai/admin/model-versions/{version['id']}/status",
                     headers=auth(token), json={"status": "DEPLOYED"})
    assert r.status_code == 200 and r.json()["status"] == "DEPLOYED"
    # Prediction now computes from the deployed artifact...
    student = register(client, f"deploy-{uuid.uuid4().hex[:8]}@test.example")
    pred = client.get("/api/v1/ai/performance/prediction",
                      headers=auth(student["access_token"])).json()
    assert pred["status"] == "DEPLOYED" and pred["prediction"] is not None
    # ...then archive to restore the honest default for other tests.
    r = client.patch(f"/api/v1/ai/admin/model-versions/{version['id']}/status",
                     headers=auth(token), json={"status": "ARCHIVED"})
    assert r.status_code == 200
    pred = client.get("/api/v1/ai/performance/prediction",
                      headers=auth(student["access_token"])).json()
    assert pred["status"] == "NOT_TRAINED" and pred["prediction"] is None


def test_admin_model_create_and_evaluations(client):
    token = _admin(client)
    name = f"fixture_model_{uuid.uuid4().hex[:8]}"
    created = client.post("/api/v1/ai/admin/models", headers=auth(token),
                          json={"name": name, "task": "fixture"})
    assert created.status_code == 201
    assert created.json()["status"] == "NOT_CONFIGURED"
    version = client.post(
        f"/api/v1/ai/admin/models/{created.json()['id']}/versions",
        headers=auth(token), json={"version": "v1"})
    assert version.json()["status"] == "REGISTERED"
    # REGISTERED -> DEPLOYED is not an allowed transition.
    r = client.patch(
        f"/api/v1/ai/admin/model-versions/{version.json()['id']}/status",
        headers=auth(token), json={"status": "DEPLOYED"})
    assert r.status_code == 409

    overview = client.get("/api/v1/ai/admin/overview", headers=auth(token)).json()
    assert "executions" in overview and "feedback" in overview
    executions = client.get("/api/v1/ai/admin/executions",
                            headers=auth(token)).json()
    assert "items" in executions

    rec_eval = client.post("/api/v1/ai/admin/evaluate/recommendations",
                           headers=auth(token),
                           json={"ranked_ids": ["a", "b", "c"],
                                 "relevant_ids": ["a", "c"], "k": 2}).json()
    assert rec_eval["precision_at_k"] == 0.5
    docs = client.get("/api/v1/ai/documents", headers=auth(token)).json()["items"]
    sample = next(d for d in docs if d["is_sample"])
    ret_eval = client.post(
        "/api/v1/ai/admin/evaluate/retrieval", headers=auth(token),
        json={"queries": [{"query": "spaced repetition study",
                           "relevant_document_ids": [sample["id"]]}],
              "k": 5}).json()
    assert ret_eval["queries"] == 1 and ret_eval["recall_at_k"] is not None


def test_mocked_llm_provider(client, monkeypatch):
    """Mocked provider (httpx MockTransport) — labelled mock, no network."""
    import httpx

    from app.core.config import Settings
    from app.modules.ai.orchestration import graph
    from app.modules.ai.providers.llm import OpenAICompatibleProvider

    def handler(request):
        assert request.headers["authorization"] == "Bearer test-key"
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "Mocked LLM answer."}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 4}})

    settings = Settings(ai_llm_provider="openai_compatible",
                        ai_llm_base_url="https://llm.example/v1",
                        ai_llm_api_key="test-key", ai_llm_model="mock-model")
    provider = OpenAICompatibleProvider(
        settings, transport=httpx.MockTransport(handler))
    assert provider.configured
    result = provider.complete([{"role": "user", "content": "hi"}])
    assert result.text == "Mocked LLM answer." and result.prompt_tokens == 11

    monkeypatch.setattr(graph, "get_llm_provider", lambda: provider)
    student = register(client, f"mockllm-{uuid.uuid4().hex[:8]}@test.example")
    r = client.post("/api/v1/ai/assistant/chat",
                    headers=auth(student["access_token"]),
                    json={"message": "Find me a teacher"})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "llm" and r.json()["answer"] == "Mocked LLM answer."
    assert r.json()["provider_status"] == "Model Available"
