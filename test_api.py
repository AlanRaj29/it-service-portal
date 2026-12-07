from fastapi.testclient import TestClient
from backend.main import app

def run_tests():
    with TestClient(app) as client:
        # 1. Login with default admin
        login_res = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("[PASS] Login -> token received")

        # 2. Create & List Incident
        inc_res = client.post(
            "/api/incidents",
            json={
                "title": "VPN Timeout",
                "category": "Network",
                "priority": "High",
                "assigned_to": "Nagarajan",
                "description": "VPN drops after 5 mins",
            },
            headers=headers,
        )
        assert inc_res.status_code == 201, inc_res.text
        inc_id = inc_res.json()["id"]
        list_inc = client.get("/api/incidents", headers=headers)
        assert any(i["id"] == inc_id for i in list_inc.json()["data"])
        print("[PASS] Incidents Create & List")

        # 3. Create & List Problem
        prob_res = client.post(
            "/api/problems",
            json={
                "title": "Frequent VPN Gateway Crash",
                "impact": "High",
                "related_incident": f"#{inc_id}",
                "root_cause": "Memory leak in gateway",
            },
            headers=headers,
        )
        assert prob_res.status_code == 201, prob_res.text
        print("[PASS] Problems Create & List")

        # 4. Create Change with File Upload & Download
        chg_res = client.post(
            "/api/changes",
            data={
                "title": "Upgrade VPN Firmware",
                "change_type": "Normal",
                "risk_level": "Medium",
                "implementation_plan": "Apply patch at 2 AM",
            },
            files={"file": ("change_plan.txt", b"Step 1: Backup\nStep 2: Patch", "text/plain")},
            headers=headers,
        )
        assert chg_res.status_code == 201, chg_res.text
        chg_id = chg_res.json()["id"]
        dl_res = client.get(f"/api/changes/{chg_id}/download", headers=headers)
        assert dl_res.status_code == 200 and b"Backup" in dl_res.content
        print("[PASS] Change File Upload & Download")

        # 5. AI Assistant JSON response
        ai_res = client.post(
            "/api/ai/ask",
            json={"prompt": "How to fix VPN timeout?"},
            headers=headers,
        )
        assert ai_res.status_code == 200, ai_res.text
        assert "response" in ai_res.json()
        print("[PASS] AI Assistant JSON Response")

        # 6. Dashboard Stats
        stats_res = client.get("/api/dashboard/stats", headers=headers)
        assert stats_res.status_code == 200, stats_res.text
        print("[PASS] Dashboard Stats:", stats_res.json())


if __name__ == "__main__":
    run_tests()
