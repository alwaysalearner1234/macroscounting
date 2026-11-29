"""HTTP-level tests covering auth, draft persistence, scouting, and coaching routes."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.services.fearless_engine import DRAFT_SEQUENCE
from tests.conftest import register_and_login


def _create_series(client: TestClient, headers: dict[str, str], series_format: str = "Bo3") -> int:
    response = client.post(
        "/draft/series",
        json={"team_blue": "C9", "team_red": "TL", "format": series_format},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _draft_full_game(client: TestClient, headers: dict[str, str], series_id: int, prefix: str) -> list[str]:
    picks = []
    for index, (action_type, team) in enumerate(DRAFT_SEQUENCE):
        champion = f"{prefix}{index}"
        response = client.post(f"/draft/series/{series_id}/actions", json={"champion": champion}, headers=headers)
        assert response.status_code == 200, response.text
        body = response.json()
        assert (body["action_type"], body["team"]) == (action_type, team)
        if action_type == "pick":
            picks.append(champion)
    return picks


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_register_login_and_auth_failures(client: TestClient) -> None:
    credentials = {"email": "Coach@Example.com", "password": "correct-horse-battery"}
    assert client.post("/auth/register", json=credentials).status_code == 201
    assert client.post("/auth/register", json=credentials).status_code == 409
    assert client.post("/auth/login", json={**credentials, "password": "wrong-password"}).status_code == 401
    assert client.post("/auth/register", json={"email": "a@b.com", "password": "short"}).status_code == 422
    assert client.post("/auth/register", json={"email": "a@b.com", "password": "é" * 40}).status_code == 422
    login = client.post("/auth/login", json={"email": "coach@example.com", "password": "correct-horse-battery"})
    assert login.status_code == 200
    assert login.json()["user"]["email"] == "coach@example.com"
    assert client.get("/scouting/reports").status_code == 401
    assert client.get("/scouting/reports", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_draft_actions_persist_across_requests(client: TestClient, auth_headers: dict[str, str]) -> None:
    series_id = _create_series(client, auth_headers)
    client.post(f"/draft/series/{series_id}/actions", json={"champion": "Ahri"}, headers=auth_headers)
    client.post(f"/draft/series/{series_id}/actions", json={"champion": "Zed"}, headers=auth_headers)
    client.post(f"/draft/series/{series_id}/actions", json={"champion": "Lux"}, headers=auth_headers)

    state = client.get(f"/draft/series/{series_id}", headers=auth_headers).json()
    assert state["state"]["action_index"] == 3
    assert state["games"][0]["blue_bans"] == ["Ahri", "Lux"]
    assert state["games"][0]["red_bans"] == ["Zed"]


def test_full_fearless_series_over_http(client: TestClient, auth_headers: dict[str, str]) -> None:
    series_id = _create_series(client, auth_headers, "Bo3")
    early = client.post(f"/draft/series/{series_id}/games/1/result", json={"winner": "blue"}, headers=auth_headers)
    assert early.status_code == 409

    game_one_picks = _draft_full_game(client, auth_headers, series_id, "G1_")
    extra = client.post(f"/draft/series/{series_id}/actions", json={"champion": "Extra"}, headers=auth_headers)
    assert extra.status_code == 409
    wrong_game = client.post(f"/draft/series/{series_id}/games/2/result", json={"winner": "blue"}, headers=auth_headers)
    assert wrong_game.status_code == 409
    result = client.post(f"/draft/series/{series_id}/games/1/result", json={"winner": "blue"}, headers=auth_headers)
    assert result.status_code == 200, result.text
    assert result.json()["state"]["game_number"] == 2

    # A locked champion can be banned in game two but not picked.
    assert client.post(
        f"/draft/series/{series_id}/actions", json={"champion": game_one_picks[0]}, headers=auth_headers
    ).status_code == 200
    for index in range(5):
        client.post(f"/draft/series/{series_id}/actions", json={"champion": f"G2Ban{index}"}, headers=auth_headers)
    locked_pick = client.post(
        f"/draft/series/{series_id}/actions", json={"champion": game_one_picks[1].upper()}, headers=auth_headers
    )
    assert locked_pick.status_code == 409
    assert "locked" in locked_pick.json()["detail"]

    series = client.get(f"/draft/series/{series_id}", headers=auth_headers).json()
    assert series["locked_champions"] == sorted(pick.casefold() for pick in game_one_picks)
    assert series["state"]["action_index"] == 6


def test_series_validation_and_ownership(client: TestClient, auth_headers: dict[str, str]) -> None:
    same_teams = client.post(
        "/draft/series", json={"team_blue": "C9", "team_red": " c9 ", "format": "Bo3"}, headers=auth_headers
    )
    assert same_teams.status_code == 422
    bad_format = client.post(
        "/draft/series", json={"team_blue": "C9", "team_red": "TL", "format": "Bo7"}, headers=auth_headers
    )
    assert bad_format.status_code == 422

    series_id = _create_series(client, auth_headers)
    other_headers = register_and_login(client, "rival@example.com")
    assert client.get(f"/draft/series/{series_id}", headers=other_headers).status_code == 404


def test_scouting_and_coach_brief(client: TestClient, auth_headers: dict[str, str]) -> None:
    assert client.post(
        "/coach/brief", json={"opponent_team": "TL"}, headers=auth_headers
    ).status_code == 404

    sample = Path(__file__).resolve().parents[2] / "data" / "sample_grid_match.json"
    matches = json.loads(sample.read_text(encoding="utf-8"))["matches"]
    upsert = client.put("/scouting/reports", json={"opponent_team": "TL", "matches": matches}, headers=auth_headers)
    assert upsert.status_code == 200, upsert.text
    assert upsert.json()["metrics_json"]["matches"] == 2

    replaced = client.put("/scouting/reports", json={"opponent_team": "TL", "matches": []}, headers=auth_headers)
    assert replaced.json()["metrics_json"]["matches"] == 0
    assert len(client.get("/scouting/reports", headers=auth_headers).json()) == 1
    assert client.get("/scouting/reports/TL", headers=auth_headers).status_code == 200
    assert client.get("/scouting/reports/G2", headers=auth_headers).status_code == 404

    brief = client.post("/coach/brief", json={"opponent_team": "TL"}, headers=auth_headers)
    assert brief.status_code == 200
    assert '"matches": 0' in brief.json()["brief"]
