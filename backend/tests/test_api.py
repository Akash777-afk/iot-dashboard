from scripts.init_db import DEFAULT_CSV

TOTAL = 100_114


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "connected", "devices": TOTAL}


def test_export_matches_source_csv_exactly(client):
    # Runs before any test that modifies data: the DB round-trip must be lossless,
    # because the frontend parses this export with the same code it used for the static file.
    r = client.get("/api/devices/export.csv", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.headers.get("content-encoding") == "gzip"
    source = DEFAULT_CSV.read_text(encoding="utf-8").splitlines()
    assert r.text.splitlines() == source


def test_export_honours_filters(client):
    lines = client.get("/api/devices/export.csv", params={"city": "Chennai"}).text.splitlines()
    assert len(lines) == 1 + 28_415


def test_list_devices_paginates(client):
    r = client.get("/api/devices", params={"page": 2, "pageSize": 25})
    body = r.json()
    assert r.status_code == 200
    assert body["total"] == TOTAL
    assert body["page"] == 2 and body["pageSize"] == 25
    assert len(body["rows"]) == 25
    row = body["rows"][0]
    # camelCase keys matching the frontend's MasterRecord
    for key in ("deviceId", "deviceType", "issueCategory", "appletAction", "location", "lastReported"):
        assert key in row
    assert row["location"] == f'{row["locality"]}, {row["city"]}'


def test_filters_match_csv_counts(client):
    # Counts taken straight from the CSV.
    assert client.get("/api/devices", params={"city": "Chennai"}).json()["total"] == 28_415
    assert client.get("/api/devices", params={"issueCategory": "Critical"}).json()["total"] == 9_784
    assert client.get("/api/devices", params={"security": "Blacklisted"}).json()["total"] == 702


def test_search_and_invalid_filter(client):
    r = client.get("/api/devices", params={"search": "sm-1778"}).json()
    assert r["total"] >= 1
    assert all("SM-1778" in d["deviceId"] for d in r["rows"])
    assert client.get("/api/devices", params={"status": "Bogus"}).status_code == 422


def test_get_device_and_404(client):
    r = client.get("/api/devices/SM-177806")
    assert r.status_code == 200
    d = r.json()
    assert d["customer"] == "TP Western Odisha Distribution"
    assert d["lastReported"] == "2026-07-23 00:00"
    assert client.get("/api/devices/NOPE-1").status_code == 404


def test_update_writes_history(client):
    before = client.get("/api/devices/SM-177806").json()
    assert before["status"] == "Active"

    r = client.patch(
        "/api/devices/SM-177806",
        json={"status": "Degraded", "note": "signal drop reported"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "Degraded"

    # Setting the same value again must not add a history row.
    client.patch("/api/devices/SM-177806", json={"status": "Degraded"})

    history = client.get("/api/devices/SM-177806/history").json()
    assert len(history) == 1
    h = history[0]
    assert (h["field"], h["oldValue"], h["newValue"]) == ("status", "Active", "Degraded")
    assert h["note"] == "signal drop reported"
    assert h["changedBy"] == "admin@test.io"  # the signed-in user, not "anonymous"

    assert client.patch("/api/devices/SM-177806", json={}).status_code == 400
    assert client.patch("/api/devices/SM-177806", json={"status": "Nope"}).status_code == 422


def test_summary(client):
    s = client.get("/api/analytics/summary").json()
    assert s["totalDevices"] == TOTAL
    assert s["byIssueCategory"]["Healthy Devices"] == 61_983
    assert s["byAppletAction"] == {"Check": 63_026, "Update": 37_088}

    filtered = client.get("/api/analytics/summary", params={"city": "Chennai"}).json()
    assert filtered["totalDevices"] == 28_415
    assert list(filtered["byCity"]) == ["Chennai"]


def test_issue_breakdown(client):
    b = client.get(
        "/api/analytics/issues", params=[("category", "Critical"), ("category", "Devices at Risk")]
    ).json()
    assert b["total"] == 9_784 + 28_347
    assert sum(b["byCustomer"].values()) == b["total"]
    assert client.get("/api/analytics/issues").json()["total"] == TOTAL


# ---- Applet upgrades (run last: they change the applet counts asserted above) ----


def _pending_ids(client, n):
    rows = client.get("/api/devices", params={"appletAction": "Update", "pageSize": n}).json()["rows"]
    return [r["deviceId"] for r in rows]


def test_single_applet_upgrade(client):
    device_id = _pending_ids(client, 1)[0]
    old = client.get(f"/api/devices/{device_id}").json()["applet"]

    r = client.post(f"/api/devices/{device_id}/applet-upgrade", json={"targetVersion": "v2.1.0"})
    assert r.status_code == 200
    assert (r.json()["applet"], r.json()["appletAction"], r.json()["appletUpdateStatus"]) == (
        "v2.1.0", "Check", "Updated",
    )

    h = client.get(f"/api/devices/{device_id}/history").json()[0]
    assert (h["field"], h["oldValue"], h["newValue"]) == ("applet", old, "v2.1.0")

    # Already upgraded → conflict; bad version string → validation error.
    assert client.post(f"/api/devices/{device_id}/applet-upgrade", json={"targetVersion": "v2.1.0"}).status_code == 409
    assert client.post(f"/api/devices/{device_id}/applet-upgrade", json={"targetVersion": "latest"}).status_code == 422


def test_bulk_applet_upgrade(client):
    before = client.get("/api/analytics/summary").json()["byAppletAction"]["Update"]
    expected = _pending_ids(client, 7)

    r = client.post("/api/devices/applet-upgrade/bulk", json={"count": 7, "targetVersion": "v2.1.0"})
    assert r.status_code == 200
    body = r.json()
    assert body["updated"] == 7
    assert body["deviceIds"] == expected  # oldest pending rows first

    after = client.get("/api/analytics/summary").json()["byAppletAction"]["Update"]
    assert after == before - 7
    for device_id in expected:
        assert client.get(f"/api/devices/{device_id}").json()["appletAction"] == "Check"
        assert client.get(f"/api/devices/{device_id}/history").json()[0]["note"] == "Bulk applet upgrade"
