import os
import uuid
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from backend.auth import create_access_token, get_current_user, hash_password, verify_password
from backend.database import get_db, init_db, row_to_dict
from backend.models import (
    AIRequest,
    IncidentCreate,
    IncidentUpdate,
    ProblemCreate,
    ProblemUpdate,
    UserLogin,
    UserRegister,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app = FastAPI(
    title="IT Service Portal API",
    description="Incident, Problem, Change Management & AI Assistant API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event():
    init_db()


# Serve static CSS/JS files
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
def serve_login_page():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/dashboard", response_class=HTMLResponse)
def serve_dashboard_page():
    return FileResponse(FRONTEND_DIR / "dashboard.html")


# ========================
# AUTHENTICATION ENDPOINTS
# ========================


@app.post("/api/auth/register", status_code=201)
def register_user(user: UserRegister):
    db = get_db()
    try:
        existing = db.execute("SELECT id FROM users WHERE username = %s", (user.username,)).fetchone()
        if existing:
            raise HTTPException(status_code=400, detail="Username already exists")

        db.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)",
            (user.username, hash_password(user.password), user.role or "Engineer"),
        )
        db.commit()
        return {"status": "success", "message": f"User '{user.username}' registered successfully"}
    finally:
        db.close()


@app.post("/api/auth/login")
def login_user(user: UserLogin):
    db = get_db()
    try:
        row = db.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = %s",
            (user.username,),
        ).fetchone()
        record = row_to_dict(row)
        if not record or not verify_password(user.password, record["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid username or password")

        token = create_access_token(record["username"], record["role"])
        return {
            "status": "success",
            "access_token": token,
            "token_type": "bearer",
            "username": record["username"],
            "role": record["role"],
        }
    finally:
        db.close()


# ========================
# DASHBOARD STATS
# ========================


@app.get("/api/dashboard/stats")
def get_dashboard_stats(current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        inc_rows = [row_to_dict(r) for r in db.execute("SELECT status FROM incidents").fetchall()]
        prob_rows = [row_to_dict(r) for r in db.execute("SELECT status FROM problems").fetchall()]
        chg_rows = [row_to_dict(r) for r in db.execute("SELECT status FROM changes").fetchall()]

        return {
            "status": "success",
            "user": current_user["username"],
            "incidents": {
                "total": len(inc_rows),
                "open": sum(1 for r in inc_rows if r["status"] == "Open"),
                "in_progress": sum(1 for r in inc_rows if r["status"] == "In Progress"),
                "resolved": sum(1 for r in inc_rows if r["status"] == "Resolved"),
            },
            "problems": {
                "total": len(prob_rows),
                "investigating": sum(1 for r in prob_rows if r["status"] == "Investigating"),
                "resolved": sum(1 for r in prob_rows if r["status"] == "Resolved"),
            },
            "changes": {
                "total": len(chg_rows),
                "pending": sum(1 for r in chg_rows if r["status"] == "Pending Approval"),
                "approved": sum(1 for r in chg_rows if r["status"] == "Approved"),
            },
        }
    finally:
        db.close()


# ========================
# MY INCIDENTS ENDPOINTS
# ========================


@app.get("/api/incidents")
def list_incidents(status: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        if status and status != "All":
            rows = db.execute(
                "SELECT * FROM incidents WHERE status = %s ORDER BY id DESC", (status,)
            ).fetchall()
        else:
            rows = db.execute("SELECT * FROM incidents ORDER BY id DESC").fetchall()
        return {"status": "success", "data": [row_to_dict(r) for r in rows]}
    finally:
        db.close()


@app.post("/api/incidents", status_code=201)
def create_incident(incident: IncidentCreate, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        cur = db.execute(
            """
            INSERT INTO incidents (title, category, priority, status, assigned_to, description, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                incident.title,
                incident.category,
                incident.priority,
                incident.status or "Open",
                incident.assigned_to or "Unassigned",
                incident.description or "",
                current_user["username"],
            ),
        )
        db.commit()
        return {"status": "success", "id": cur.lastrowid, "message": "Incident created successfully"}
    finally:
        db.close()


@app.put("/api/incidents/{incident_id}")
def update_incident(
    incident_id: int, payload: IncidentUpdate, current_user: dict = Depends(get_current_user)
):
    db = get_db()
    try:
        existing = db.execute("SELECT id FROM incidents WHERE id = %s", (incident_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Incident not found")

        if payload.assigned_to is not None:
            db.execute(
                "UPDATE incidents SET status = %s, assigned_to = %s WHERE id = %s",
                (payload.status, payload.assigned_to, incident_id),
            )
        else:
            db.execute("UPDATE incidents SET status = %s WHERE id = %s", (payload.status, incident_id))
        db.commit()
        return {"status": "success", "message": "Incident updated"}
    finally:
        db.close()


@app.delete("/api/incidents/{incident_id}")
def delete_incident(incident_id: int, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        db.execute("DELETE FROM incidents WHERE id = %s", (incident_id,))
        db.commit()
        return {"status": "success", "message": "Incident deleted"}
    finally:
        db.close()


# ========================
# MY PROBLEMS ENDPOINTS
# ========================


@app.get("/api/problems")
def list_problems(current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        rows = db.execute("SELECT * FROM problems ORDER BY id DESC").fetchall()
        return {"status": "success", "data": [row_to_dict(r) for r in rows]}
    finally:
        db.close()


@app.post("/api/problems", status_code=201)
def create_problem(problem: ProblemCreate, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        cur = db.execute(
            """
            INSERT INTO problems (title, root_cause, impact, status, related_incident, created_by)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                problem.title,
                problem.root_cause or "",
                problem.impact,
                problem.status or "Investigating",
                problem.related_incident or "",
                current_user["username"],
            ),
        )
        db.commit()
        return {"status": "success", "id": cur.lastrowid, "message": "Problem logged successfully"}
    finally:
        db.close()


@app.put("/api/problems/{problem_id}")
def update_problem(
    problem_id: int, payload: ProblemUpdate, current_user: dict = Depends(get_current_user)
):
    db = get_db()
    try:
        existing = db.execute("SELECT id FROM problems WHERE id = %s", (problem_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Problem not found")

        db.execute("UPDATE problems SET status = %s WHERE id = %s", (payload.status, problem_id))
        db.commit()
        return {"status": "success", "message": "Problem updated"}
    finally:
        db.close()


@app.delete("/api/problems/{problem_id}")
def delete_problem(problem_id: int, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        db.execute("DELETE FROM problems WHERE id = %s", (problem_id,))
        db.commit()
        return {"status": "success", "message": "Problem deleted"}
    finally:
        db.close()


# ========================
# MY CHANGE ENDPOINTS (WITH FILE UPLOAD)
# ========================


@app.get("/api/changes")
def list_changes(current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        rows = db.execute("SELECT * FROM changes ORDER BY id DESC").fetchall()
        return {"status": "success", "data": [row_to_dict(r) for r in rows]}
    finally:
        db.close()


@app.post("/api/changes", status_code=201)
async def create_change(
    title: str = Form(...),
    change_type: str = Form(...),
    risk_level: str = Form(...),
    status: str = Form("Pending Approval"),
    implementation_plan: str = Form(""),
    file: Optional[UploadFile] = File(None),
    current_user: dict = Depends(get_current_user),
):
    saved_file_name = None
    saved_file_path = None

    if file and file.filename:
        unique_name = f"{uuid.uuid4().hex[:8]}_{file.filename}"
        dest = UPLOAD_DIR / unique_name
        content = await file.read()
        with open(dest, "wb") as f:
            f.write(content)
        saved_file_name = file.filename
        saved_file_path = unique_name

    db = get_db()
    try:
        cur = db.execute(
            """
            INSERT INTO changes (title, change_type, risk_level, status, implementation_plan, file_name, file_path, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                title,
                change_type,
                risk_level,
                status,
                implementation_plan,
                saved_file_name,
                saved_file_path,
                current_user["username"],
            ),
        )
        db.commit()
        return {
            "status": "success",
            "id": cur.lastrowid,
            "file_saved": saved_file_name,
            "message": "Change request submitted successfully",
        }
    finally:
        db.close()


@app.get("/api/changes/{change_id}/download")
def download_change_file(change_id: int, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        row = row_to_dict(
            db.execute("SELECT file_name, file_path FROM changes WHERE id = %s", (change_id,)).fetchone()
        )
        if not row or not row.get("file_path"):
            raise HTTPException(status_code=404, detail="No file attached to this change request")

        full_path = UPLOAD_DIR / row["file_path"]
        if not full_path.exists():
            raise HTTPException(status_code=404, detail="File not found on server")

        return FileResponse(path=full_path, filename=row["file_name"])
    finally:
        db.close()


@app.delete("/api/changes/{change_id}")
def delete_change(change_id: int, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        row = row_to_dict(
            db.execute("SELECT file_path FROM changes WHERE id = %s", (change_id,)).fetchone()
        )
        if row and row.get("file_path"):
            full_path = UPLOAD_DIR / row["file_path"]
            if full_path.exists():
                full_path.unlink()

        db.execute("DELETE FROM changes WHERE id = %s", (change_id,))
        db.commit()
        return {"status": "success", "message": "Change request deleted"}
    finally:
        db.close()


# ========================
# AI ASSISTANT ENDPOINT (JSON RESPONSE)
# ========================


@app.post("/api/ai/ask")
def ask_ai(payload: AIRequest, current_user: dict = Depends(get_current_user)):
    load_dotenv(override=True)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    prompt_text = payload.prompt.strip()
    if not prompt_text:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")

    source = "gemini"
    if api_key:
        try:
            import requests

            system_prompt = (
                "You are an IT Service Management (ITSM) assistant helping engineers troubleshoot "
                "incidents, root-cause problems, and change requests. Give clear, concise, actionable steps.\n\n"
                f"User Question: {prompt_text}"
            )
            models_to_try = [
                "gemini-flash-lite-latest",
                "gemini-flash-latest",
                "gemini-2.5-flash",
                "gemini-3.8-flash",
            ]
            ai_answer = None
            last_error = ""
            for model_name in models_to_try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
                resp = requests.post(
                    url,
                    json={"contents": [{"parts": [{"text": system_prompt}]}]},
                    timeout=30,
                )
                data = resp.json()
                if resp.status_code == 200:
                    ai_answer = data["candidates"][0]["content"]["parts"][0]["text"]
                    source = f"gemini ({model_name})"
                    break
                last_error = f"{model_name} ({resp.status_code}): {data.get('error', {}).get('message', resp.text)}"

            if ai_answer is None:
                source = "fallback"
                ai_answer = f"All Gemini models are currently busy. Last error: {last_error}"
        except Exception as exc:
            source = "fallback"
            ai_answer = f"Gemini API call failed ({exc}). Please check your GEMINI_API_KEY in .env."
    else:
        source = "demo_mode"
        ai_answer = (
            f"[Demo AI Response — add your free GEMINI_API_KEY in .env for live AI]\n\n"
            f"Suggested troubleshooting steps for: '{prompt_text}'\n"
            "1. Check recent logs and error codes related to the affected service.\n"
            "2. Verify network connectivity, database status, and recent change deployments.\n"
            "3. If recurring, link this incident to a Problem record for root-cause analysis."
        )

    db = get_db()
    try:
        db.execute(
            "INSERT INTO ai_logs (username, prompt, response) VALUES (%s, %s, %s)",
            (current_user["username"], prompt_text, ai_answer),
        )
        db.commit()
    finally:
        db.close()

    return {
        "status": "success",
        "source": source,
        "user": current_user["username"],
        "prompt": prompt_text,
        "response": ai_answer,
    }
