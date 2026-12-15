import json
import os
import re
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
    RoleUpdate,
    UserLogin,
    UserRegister,
    WorkNoteCreate,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_ROLES = {"Admin", "ITIL", "Caller"}
RESOLUTION_CODES = [
    "Human Error",
    "Upgrade Issue",
    "Configuration Error",
    "Software Bug",
    "Network Issue",
    "Hardware Failure",
    "Access / Permission",
    "Other",
]

app = FastAPI(
    title="Answerson ServiceHub API",
    description="Internal Incident, Problem, Change Management & ServiceHub Copilot API",
    version="2.0.0",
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


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
def serve_login_page():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/dashboard", response_class=HTMLResponse)
def serve_dashboard_page():
    return FileResponse(FRONTEND_DIR / "dashboard.html")


# ========================
# HELPER: GEMINI REST CALL
# ========================


def _call_gemini(prompt_text: str, demo_fallback: str) -> tuple[str, str]:
    """Call Google Gemini Flash REST API with multi-model fallback."""
    load_dotenv(override=True)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return "demo_mode", demo_fallback

    try:
        import requests

        models_to_try = [
            "gemini-flash-lite-latest",
            "gemini-flash-latest",
            "gemini-2.5-flash",
            "gemini-3.8-flash",
        ]
        last_error = ""
        for model_name in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            resp = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt_text}]}]},
                timeout=30,
            )
            data = resp.json()
            if resp.status_code == 200:
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return f"gemini ({model_name})", text
            last_error = f"{model_name} ({resp.status_code}): {data.get('error', {}).get('message', resp.text)}"

        return "fallback", f"All Gemini models are currently busy. Last error: {last_error}"
    except Exception as exc:
        return "fallback", f"Gemini API call failed ({exc}). Please check your GEMINI_API_KEY in .env."


def _require_admin(current_user: dict):
    if current_user.get("role") != "Admin":
        raise HTTPException(status_code=403, detail="Admin access required for this action")


# ========================
# AUTHENTICATION & ROLES
# ========================


@app.post("/api/auth/register", status_code=201)
def register_user(user: UserRegister):
    db = get_db()
    try:
        existing = db.execute("SELECT id FROM users WHERE username = %s", (user.username,)).fetchone()
        if existing:
            raise HTTPException(status_code=400, detail="Username already exists")

        role = user.role if user.role in ALLOWED_ROLES else "Caller"
        db.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)",
            (user.username, hash_password(user.password), role),
        )
        db.commit()
        return {"status": "success", "message": f"User '{user.username}' registered as {role}"}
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


@app.get("/api/users")
def list_users(current_user: dict = Depends(get_current_user)):
    _require_admin(current_user)
    db = get_db()
    try:
        rows = db.execute("SELECT id, username, role, created_at FROM users ORDER BY id ASC").fetchall()
        return {"status": "success", "data": [row_to_dict(r) for r in rows]}
    finally:
        db.close()


@app.put("/api/users/{username}/role")
def update_user_role(
    username: str, payload: RoleUpdate, current_user: dict = Depends(get_current_user)
):
    _require_admin(current_user)
    if payload.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail=f"Role must be one of {sorted(ALLOWED_ROLES)}")

    db = get_db()
    try:
        existing = db.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="User not found")

        db.execute("UPDATE users SET role = %s WHERE username = %s", (payload.role, username))
        db.commit()
        return {"status": "success", "message": f"Updated {username}'s role to {payload.role}"}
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
            "role": current_user["role"],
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
        result = []
        for r in rows:
            d = row_to_dict(r)
            if not d.get("incident_number"):
                d["incident_number"] = f"INC{d['id']:04d}"
            if not d.get("short_description"):
                d["short_description"] = d.get("title", "")
            result.append(d)
        return {"status": "success", "data": result}
    finally:
        db.close()


@app.get("/api/incidents/{incident_id}")
def get_incident_detail(incident_id: int, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        row = row_to_dict(
            db.execute("SELECT * FROM incidents WHERE id = %s", (incident_id,)).fetchone()
        )
        if not row:
            raise HTTPException(status_code=404, detail="Incident not found")
        if not row.get("incident_number"):
            row["incident_number"] = f"INC{row['id']:04d}"
        if not row.get("short_description"):
            row["short_description"] = row.get("title", "")

        notes = [
            row_to_dict(n)
            for n in db.execute(
                "SELECT * FROM incident_notes WHERE incident_id = %s ORDER BY id ASC",
                (incident_id,),
            ).fetchall()
        ]
        return {"status": "success", "data": row, "notes": notes}
    finally:
        db.close()


@app.post("/api/incidents", status_code=201)
def create_incident(incident: IncidentCreate, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") == "ITIL":
        raise HTTPException(
            status_code=403,
            detail="ITIL role can only view incidents and add work notes",
        )

    short_desc = (incident.short_description or incident.title or "").strip()
    if not short_desc:
        raise HTTPException(status_code=400, detail="Short Description is required")

    caller = (incident.caller or current_user["username"]).strip()
    assigned_to = (incident.assigned_to or "Unassigned").strip()

    db = get_db()
    try:
        cur = db.execute(
            """
            INSERT INTO incidents (title, short_description, caller, category, priority, status, assigned_to, description, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                short_desc,
                short_desc,
                caller,
                incident.category,
                incident.priority,
                incident.status or "Open",
                assigned_to,
                incident.description or "",
                current_user["username"],
            ),
        )
        new_id = cur.lastrowid
        inc_num = f"INC{new_id:04d}"
        db.execute("UPDATE incidents SET incident_number = %s WHERE id = %s", (inc_num, new_id))
        db.commit()
        return {
            "status": "success",
            "id": new_id,
            "incident_number": inc_num,
            "message": f"Incident {inc_num} created successfully",
        }
    finally:
        db.close()


@app.put("/api/incidents/{incident_id}")
def update_incident(
    incident_id: int, payload: IncidentUpdate, current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") == "ITIL":
        raise HTTPException(
            status_code=403,
            detail="ITIL role can only post work notes and cannot modify incident fields",
        )

    db = get_db()
    try:
        existing = row_to_dict(
            db.execute("SELECT * FROM incidents WHERE id = %s", (incident_id,)).fetchone()
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Incident not found")

        short_desc = payload.short_description or payload.title or existing.get("short_description") or existing["title"]
        caller = payload.caller if payload.caller is not None else existing.get("caller", "")
        category = payload.category if payload.category is not None else existing["category"]
        priority = payload.priority if payload.priority is not None else existing["priority"]
        status = payload.status if payload.status is not None else existing["status"]
        assigned_to = payload.assigned_to if payload.assigned_to is not None else existing["assigned_to"]
        description = payload.description if payload.description is not None else existing.get("description", "")
        res_code = payload.resolution_code if payload.resolution_code is not None else existing.get("resolution_code", "")
        res_notes = payload.resolution_notes if payload.resolution_notes is not None else existing.get("resolution_notes", "")

        db.execute(
            """
            UPDATE incidents
            SET title = %s, short_description = %s, caller = %s, category = %s,
                priority = %s, status = %s, assigned_to = %s, description = %s,
                resolution_code = %s, resolution_notes = %s
            WHERE id = %s
            """,
            (
                short_desc,
                short_desc,
                caller,
                category,
                priority,
                status,
                assigned_to,
                description,
                res_code,
                res_notes,
                incident_id,
            ),
        )
        db.commit()
        return {"status": "success", "message": "Incident updated successfully"}
    finally:
        db.close()


@app.delete("/api/incidents/{incident_id}")
def delete_incident(incident_id: int, current_user: dict = Depends(get_current_user)):
    _require_admin(current_user)
    db = get_db()
    try:
        db.execute("DELETE FROM incident_notes WHERE incident_id = %s", (incident_id,))
        db.execute("DELETE FROM incidents WHERE id = %s", (incident_id,))
        db.commit()
        return {"status": "success", "message": "Incident deleted"}
    finally:
        db.close()


@app.post("/api/incidents/{incident_id}/notes", status_code=201)
def add_incident_note(
    incident_id: int, payload: WorkNoteCreate, current_user: dict = Depends(get_current_user)
):
    note_text = payload.note.strip()
    if not note_text:
        raise HTTPException(status_code=400, detail="Work note cannot be empty")

    db = get_db()
    try:
        existing = db.execute("SELECT id FROM incidents WHERE id = %s", (incident_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Incident not found")

        db.execute(
            "INSERT INTO incident_notes (incident_id, author, author_role, note) VALUES (%s, %s, %s, %s)",
            (incident_id, current_user["username"], current_user["role"], note_text),
        )
        db.commit()
        return {"status": "success", "message": "Work note posted"}
    finally:
        db.close()


@app.post("/api/incidents/{incident_id}/ai-summarize")
def ai_summarize_incident(incident_id: int, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        inc = row_to_dict(
            db.execute("SELECT * FROM incidents WHERE id = %s", (incident_id,)).fetchone()
        )
        if not inc:
            raise HTTPException(status_code=404, detail="Incident not found")

        notes = [
            row_to_dict(n)
            for n in db.execute(
                "SELECT author, author_role, note, created_at FROM incident_notes WHERE incident_id = %s ORDER BY id ASC",
                (incident_id,),
            ).fetchall()
        ]
    finally:
        db.close()

    inc_num = inc.get("incident_number") or f"INC{inc['id']:04d}"
    short_desc = inc.get("short_description") or inc["title"]
    caller = inc.get("caller") or "Unknown"
    assigned = inc.get("assigned_to") or "Unassigned"
    notes_text = (
        "\n".join(f"- [{n['author']} ({n['author_role']})]: {n['note']}" for n in notes)
        if notes
        else "No work notes posted yet."
    )

    prompt = (
        "You are ServiceHub Copilot, an IT Service Management assistant. "
        "Summarize this incident clearly in 3-5 simple sentences for an engineer/manager. "
        "Explicitly mention: (1) Incident Number, (2) Caller and who it is Assigned To, "
        "(3) What the issue is (Short Description + Description), and "
        "(4) What work has been done so far based on the Work Notes.\n\n"
        f"Incident Number: {inc_num}\n"
        f"Caller: {caller}\n"
        f"Assigned To: {assigned}\n"
        f"Category: {inc['category']} | Priority: {inc['priority']} | Status: {inc['status']}\n"
        f"Short Description: {short_desc}\n"
        f"Description: {inc.get('description', '')}\n"
        f"Work Notes:\n{notes_text}"
    )

    demo_fallback = (
        f"Summary for {inc_num}: Reported by Caller '{caller}' and assigned to '{assigned}' "
        f"({inc['category']} - {inc['priority']}). Issue: {short_desc}. "
        f"Work notes count: {len(notes)}."
    )

    source, summary_text = _call_gemini(prompt, demo_fallback)

    return {
        "status": "success",
        "source": source,
        "incident_number": inc_num,
        "caller": caller,
        "assigned_to": assigned,
        "summary": summary_text,
    }


@app.post("/api/incidents/{incident_id}/ai-resolve")
def ai_resolve_incident(incident_id: int, current_user: dict = Depends(get_current_user)):
    db = get_db()
    try:
        inc = row_to_dict(
            db.execute("SELECT * FROM incidents WHERE id = %s", (incident_id,)).fetchone()
        )
        if not inc:
            raise HTTPException(status_code=404, detail="Incident not found")

        notes = [
            row_to_dict(n)
            for n in db.execute(
                "SELECT author, author_role, note FROM incident_notes WHERE incident_id = %s ORDER BY id ASC",
                (incident_id,),
            ).fetchall()
        ]
    finally:
        db.close()

    inc_num = inc.get("incident_number") or f"INC{inc['id']:04d}"
    short_desc = inc.get("short_description") or inc["title"]
    notes_text = (
        "\n".join(f"- [{n['author']}]: {n['note']}" for n in notes)
        if notes
        else "No work notes posted yet."
    )

    prompt = (
        "You are ServiceHub Copilot. Analyze this IT incident and suggest a Resolution Code and Resolution Notes. "
        f"You MUST choose resolution_code strictly from this list: {RESOLUTION_CODES}. "
        'Reply ONLY with valid JSON in this exact format: {"resolution_code": "...", "resolution_notes": "..."}.\n\n'
        f"Incident Number: {inc_num}\n"
        f"Category: {inc['category']} | Priority: {inc['priority']}\n"
        f"Short Description: {short_desc}\n"
        f"Description: {inc.get('description', '')}\n"
        f"Work Notes:\n{notes_text}"
    )

    demo_fallback = json.dumps({
        "resolution_code": "Configuration Error",
        "resolution_notes": f"Verified {inc['category']} settings for '{short_desc}', applied fix, and confirmed service stability with caller.",
    })

    source, raw_text = _call_gemini(prompt, demo_fallback)

    res_code = "Other"
    res_notes = raw_text
    try:
        cleaned = re.sub(r"^```json\s*|\s*```$", "", raw_text.strip(), flags=re.IGNORECASE | re.MULTILINE)
        parsed = json.loads(cleaned)
        if parsed.get("resolution_code") in RESOLUTION_CODES:
            res_code = parsed["resolution_code"]
        res_notes = parsed.get("resolution_notes", raw_text)
    except Exception:
        for code in RESOLUTION_CODES:
            if code.lower() in raw_text.lower():
                res_code = code
                break

    return {
        "status": "success",
        "source": source,
        "incident_number": inc_num,
        "resolution_code": res_code,
        "resolution_notes": res_notes,
        "note": "Preview only — click Save Resolution to store in database.",
    }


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
    if current_user.get("role") == "ITIL":
        raise HTTPException(status_code=403, detail="ITIL role cannot create problem records")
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
    if current_user.get("role") == "ITIL":
        raise HTTPException(status_code=403, detail="ITIL role cannot update problem records")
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
    _require_admin(current_user)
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
    if current_user.get("role") == "ITIL":
        raise HTTPException(status_code=403, detail="ITIL role cannot submit change requests")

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
    _require_admin(current_user)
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
# SERVICEHUB COPILOT (AI CHAT)
# ========================


@app.post("/api/ai/ask")
def ask_ai(payload: AIRequest, current_user: dict = Depends(get_current_user)):
    prompt_text = payload.prompt.strip()
    if not prompt_text:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")

    system_prompt = (
        "You are ServiceHub Copilot, an IT Service Management (ITSM) assistant helping engineers troubleshoot "
        "incidents, root-cause problems, and change requests. Give clear, concise, actionable steps.\n\n"
        f"User Question: {prompt_text}"
    )
    demo_fallback = (
        f"[Demo AI Response — add your free GEMINI_API_KEY in .env for live AI]\n\n"
        f"Suggested troubleshooting steps for: '{prompt_text}'\n"
        "1. Check recent logs and error codes related to the affected service.\n"
        "2. Verify network connectivity, database status, and recent change deployments.\n"
        "3. If recurring, link this incident to a Problem record for root-cause analysis."
    )

    source, ai_answer = _call_gemini(system_prompt, demo_fallback)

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
