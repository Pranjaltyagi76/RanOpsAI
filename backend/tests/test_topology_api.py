import uuid
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_session


def _topology(client: TestClient, key: str) -> dict:
    items = client.get("/api/v1/topologies").json()["items"]
    return next(item for item in items if item["key"] == key)


def _graph(client: TestClient, key: str) -> dict:
    response = client.get(f"/api/v1/topologies/{_topology(client, key)['id']}/graph")
    assert response.status_code == 200, response.text
    return response.json()


def _component(client: TestClient, key: str) -> dict:
    node = next(n for n in _graph(client, "demo-medium")["nodes"] if n["component_key"] == key)
    response = client.get(f"/api/v1/components/{node['id']}")
    assert response.status_code == 200, response.text
    return response.json()


def test_list_topologies_smallest_first(db_client: TestClient) -> None:
    body = db_client.get("/api/v1/topologies").json()

    assert [(t["key"], t["component_count"]) for t in body["items"]] == [
        ("demo-small", 13),
        ("demo-medium", 23),
    ]
    assert (body["total"], body["limit"], body["offset"]) == (2, 20, 0)


def test_list_topologies_is_paginated(db_client: TestClient) -> None:
    body = db_client.get("/api/v1/topologies", params={"limit": 1, "offset": 1}).json()

    assert [t["key"] for t in body["items"]] == ["demo-medium"]
    assert body["total"] == 2
    assert db_client.get("/api/v1/topologies", params={"limit": 101}).status_code == 422


def test_topology_detail_counts_components_by_type(db_client: TestClient) -> None:
    topology_id = _topology(db_client, "demo-medium")["id"]

    body = db_client.get(f"/api/v1/topologies/{topology_id}").json()

    assert body["component_counts"] == {
        "core": 1,
        "transport_link": 7,
        "cu": 1,
        "du": 2,
        "ru": 4,
        "cell": 4,
        "ue_group": 4,
    }


def test_graph_edges_connect_returned_nodes(db_client: TestClient) -> None:
    graph = _graph(db_client, "demo-medium")
    keys = {node["id"]: node["component_key"] for node in graph["nodes"]}
    edges = {(keys[edge["source"]], keys[edge["target"]]) for edge in graph["edges"]}

    assert len(keys) == 23
    assert len(edges) == 22
    assert {("CORE-01", "LINK-BH-01"), ("CU-01", "LINK-MH-02"), ("CELL-04", "UEG-04")} <= edges
    assert Counter(n["link_type"] for n in graph["nodes"] if n["link_type"]) == {
        "backhaul": 1,
        "midhaul": 2,
        "fronthaul": 4,
    }


def test_component_detail_includes_metadata_and_relationships(db_client: TestClient) -> None:
    body = _component(db_client, "RU-03")

    assert body["topology_key"] == "demo-medium"
    assert body["status"] == "normal"
    assert body["metadata"]["band"] == "n78"
    assert [(c["component_key"], c["hops"]) for c in body["upstream"]][:2] == [
        ("LINK-FH-03", 1),
        ("DU-02", 2),
    ]
    assert [(c["component_key"], c["hops"]) for c in body["downstream"]] == [
        ("CELL-03", 1),
        ("UEG-03", 2),
    ]


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/api/v1/topologies/{id}", "topology_not_found"),
        ("/api/v1/topologies/{id}/graph", "topology_not_found"),
        ("/api/v1/components/{id}", "component_not_found"),
    ],
)
def test_unknown_ids_return_404(db_client: TestClient, path: str, code: str) -> None:
    response = db_client.get(path.format(id=uuid.uuid4()))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == code


def test_topologies_cannot_be_created_through_the_api(client: TestClient) -> None:
    assert client.post("/api/v1/topologies", json={}).status_code == 405


def test_malformed_id_is_a_validation_error(client: TestClient) -> None:
    client.app.dependency_overrides[get_session] = lambda: None

    response = client.get("/api/v1/topologies/not-a-uuid")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_missing_database_returns_503(client: TestClient) -> None:
    response = client.get("/api/v1/topologies")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_not_configured"


def test_unreachable_database_returns_503(client: TestClient) -> None:
    def unreachable():
        raise OperationalError("SELECT 1", {}, OSError("connection refused"))

    client.app.dependency_overrides[get_session] = unreachable

    response = client.get("/api/v1/topologies")

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "database_unavailable",
        "message": "Database is unreachable.",
        "details": {},
    }
