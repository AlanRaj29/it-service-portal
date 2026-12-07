from typing import Optional
from pydantic import BaseModel


class UserLogin(BaseModel):
    username: str
    password: str


class UserRegister(BaseModel):
    username: str
    password: str
    role: Optional[str] = "Engineer"


class IncidentCreate(BaseModel):
    title: str
    category: str
    priority: str
    status: Optional[str] = "Open"
    assigned_to: Optional[str] = "Unassigned"
    description: Optional[str] = ""


class IncidentUpdate(BaseModel):
    status: str
    assigned_to: Optional[str] = None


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
