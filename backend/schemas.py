from pydantic import BaseModel
from typing import Optional, List, Dict, Any


class ProblemSchema(BaseModel):
    number: str
    title: str
    difficulty: Optional[str] = None
    tags: List[str] = []
    url: str
    slug: Optional[str] = None
    editorial_url: Optional[str] = None
    content: Optional[str] = None
    example_testcases: Optional[str] = None


class ContestResponse(BaseModel):
    platform: str
    contest: str
    contest_id: int
    start_time: Optional[int] = None
    problems: List[ProblemSchema] = []


class ContestLookupRequest(BaseModel):
    input: str


class ChatRequest(BaseModel):
    session_id: str
    message: str
    contest_input: Optional[str] = None
    problem_number: Optional[str] = None
    escalate_hint: bool = False


class ChatResponse(BaseModel):
    reply: str
    model: str
    videos: List[Dict[str, Any]] = []
    contest_context_loaded: bool = False
    hint_level: int = 1


class HintLevelRequest(BaseModel):
    level: int


class HintLevelResponse(BaseModel):
    hint_level: int


class SessionResponse(BaseModel):
    id: str
    session_key: str
    messages: List[Dict[str, Any]]
    contest_context: str
    contest_data: Optional[Dict[str, Any]]
    created_at: str
    updated_at: str