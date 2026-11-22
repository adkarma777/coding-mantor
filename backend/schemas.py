from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal

# Session keys are generated client-side (crypto.randomUUID()); legacy keys are shorter.
SESSION_KEY_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
MAX_MESSAGE_CHARS = 8000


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
    input: str = Field(min_length=1, max_length=100)


class ChatRequest(BaseModel):
    session_id: str = Field(pattern=SESSION_KEY_PATTERN)
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    contest_input: Optional[str] = Field(default=None, max_length=100)
    problem_number: Optional[str] = Field(default=None, max_length=10)
    escalate_hint: bool = False
    mode: Literal["socratic", "explain"] = "socratic"
    language: Optional[Literal["Python", "C++", "Java", "JavaScript"]] = None


class SessionSummary(BaseModel):
    session_key: str
    title: str
    message_count: int
    contest: Optional[str] = None
    hint_level: int
    created_at: str
    updated_at: str


class SessionPage(BaseModel):
    sessions: List[SessionSummary]
    next_cursor: Optional[str] = None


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


class ResourcesRequest(BaseModel):
    platform: str
    contest_id: str
    problem_number: str
    problem_title: str
    problem_slug: str
    contest_name: str = ""
    tags: List[str] = []


class VideoItem(BaseModel):
    title: str
    channel: str
    thumbnail: str
    url: str
    video_id: str


class ResourcesResponse(BaseModel):
    solution_videos: List[VideoItem]
    concept_videos: List[VideoItem]
    editorial_url: str
    problem_url: str
    cached: bool = False