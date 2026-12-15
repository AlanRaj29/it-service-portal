from typing import Optional
from pydantic import BaseModel


class UserLogin(BaseModel):
    username: str
    password: str


class UserRegister(BaseModel):
    username: str
    password: str
    role: Optional[str] = "Caller"


class RoleUpdate(BaseModel):
    role: str


class IncidentCreate(BaseModel):
    short_description: Optional[str] = None
    title: Optional[str] = None
    caller: Optional[str] = None
    category: str
    priority: str
    status: Optional[str] = "Open"
    assigned_to: Optional[str] = "Unassigned"
    description: Optional[str] = ""


class IncidentUpdate(BaseModel):
    short_description: Optional[str] = None
    title: Optional[str] = None
    caller: Optional[str] = None
    category: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    assigned_to: Optional[str] = None
    description: Optional[str] = None
    resolution_code: Optional[str] = None
    resolution_notes: Optional[str] = None


class WorkNoteCreate(BaseModel):
    note: str


class ProblemCreate(BaseModel):
    title: str
    root_cause: Optional[str] = ""
    impact: str
    status: Optional[str] = "Investigating"
    related_incident: Optional[str] = ""


class ProblemUpdate(BaseModel):
    status: str


class AIRequest(BaseModel):
    prompt: str
    context: Optional[str] = ""
