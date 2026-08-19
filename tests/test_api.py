"""End-to-end tests for the URL shortener API."""

LONG_URL = "https://www.example.com/a/very/long/path?with=query"


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_shorten_returns_short_url(client):
    response = client.post("/shorten", json={"url": LONG_URL})

    assert response.status_code == 201
    body = response.json()
    assert body["original_url"] == LONG_URL
    assert body["short_url"].endswith(body["short_code"])
    assert len(body["short_code"]) == 7


def test_shorten_rejects_invalid_url(client):
    response = client.post("/shorten", json={"url": "not-a-url"})
    assert response.status_code == 422


def test_same_url_reuses_short_code(client):
    first = client.post("/shorten", json={"url": LONG_URL}).json()
    second = client.post("/shorten", json={"url": LONG_URL}).json()
    assert first["short_code"] == second["short_code"]


def test_custom_code_is_used(client):
    response = client.post(
        "/shorten", json={"url": LONG_URL, "custom_code": "visma"}
    )
    assert response.status_code == 201
    assert response.json()["short_code"] == "visma"


def test_duplicate_custom_code_conflicts(client):
    client.post("/shorten", json={"url": LONG_URL, "custom_code": "visma"})
    response = client.post(
        "/shorten", json={"url": "https://example.org", "custom_code": "visma"}
    )
    assert response.status_code == 409


def test_redirect_to_original(client):
    code = client.post("/shorten", json={"url": LONG_URL}).json()["short_code"]

    response = client.get(f"/{code}", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == LONG_URL


def test_redirect_unknown_code_returns_404(client):
    response = client.get("/doesnotexist", follow_redirects=False)
    assert response.status_code == 404


def test_stats_counts_visits(client):
    code = client.post("/shorten", json={"url": LONG_URL}).json()["short_code"]
    client.get(f"/{code}", follow_redirects=False)
    client.get(f"/{code}", follow_redirects=False)

    stats = client.get(f"/api/stats/{code}").json()
    assert stats["visit_count"] == 2
    assert stats["original_url"] == LONG_URL
