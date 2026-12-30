def test_export(client, auth):
    tid = client.post("/api/research", json={"ticker": "DEMO"}, headers=auth).json()["task_id"]
    assert client.get(f"/api/export/{tid}", headers=auth).text.startswith("# Stock research report")
    assert client.get(f"/api/export/{tid}?format=pdf", headers=auth).content.startswith(b"%PDF")
