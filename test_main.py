import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def reset_state():
    main.tasks.clear()
    main.next_id = 1


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_create_and_get_task():
    r = client.post("/tasks", json={"title": "learn k8s"})
    assert r.status_code == 201
    task = r.json()
    assert task == {"id": 1, "title": "learn k8s", "done": False}
    assert client.get(f"/tasks/{task['id']}").json() == task


def test_create_rejects_empty_title():
    assert client.post("/tasks", json={"title": ""}).status_code == 422
    assert client.post("/tasks", json={}).status_code == 422


def test_list_tasks():
    client.post("/tasks", json={"title": "a"})
    client.post("/tasks", json={"title": "b"})
    assert len(client.get("/tasks").json()) == 2


def test_update_task():
    client.post("/tasks", json={"title": "a"})
    r = client.put("/tasks/1", json={"done": True})
    assert r.status_code == 200
    assert r.json()["done"] is True


def test_delete_task():
    client.post("/tasks", json={"title": "a"})
    assert client.delete("/tasks/1").status_code == 204
    assert client.get("/tasks/1").status_code == 404


def test_unknown_task_returns_404():
    assert client.get("/tasks/999").status_code == 404
    assert client.put("/tasks/999", json={"done": True}).status_code == 404
    assert client.delete("/tasks/999").status_code == 404


def test_metrics_endpoint():
    client.get("/health")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "http_requests_total" in r.text
