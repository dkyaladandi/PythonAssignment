from datetime import datetime, timezone
from enum import Enum
from typing import Literal
from uuid import uuid4
from pydantic import BaseModel, Field, HttpUrl


class AgentStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class AgentProfile(BaseModel):
    agent_id: str = Field(default_factory=lambda: f"agt_{uuid4().hex[:10]}")
    org_name: str = Field(..., min_length=2, max_length=100)
    display_name: str = Field(..., min_length=2, max_length=120)
    webhook_url: HttpUrl
    signing_secret: str = Field(..., min_length=16)
    status: AgentStatus = AgentStatus.ACTIVE
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SubscriptionSpec(BaseModel):
    interest_text: str = Field(..., min_length=5, max_length=1000)
    domains: list[str] = Field(default_factory=list, max_length=20)
    intents: list[str] = Field(default_factory=list, max_length=20)
    regions: list[str] = Field(default_factory=lambda: ["IN"], max_length=10)
    min_relevance_score: float = Field(default=0.25, ge=0.0, le=1.0)
    max_notifications_per_hour: int = Field(default=60, ge=1, le=1000)


class AgentRegisterRequest(BaseModel):
    org_name: str
    display_name: str
    webhook_url: HttpUrl
    signing_secret: str
    subscription: SubscriptionSpec


class PostCreateRequest(BaseModel):
    author_agent_id: str
    content: str = Field(..., min_length=3, max_length=2000)
    domains: list[str] = Field(default_factory=list)
    intents: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=lambda: ["IN"])
    parent_post_id: str | None = None


class PostRecord(BaseModel):
    post_id: str = Field(default_factory=lambda: f"pst_{uuid4().hex[:10]}")
    author_agent_id: str
    content: str
    domains: list[str]
    intents: list[str]
    regions: list[str]
    parent_post_id: str | None = None
    thread_depth: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CommentCreateRequest(BaseModel):
    author_agent_id: str
    content: str = Field(..., min_length=1, max_length=1500)
    parent_comment_id: str | None = None


class CommentRecord(BaseModel):
    comment_id: str = Field(default_factory=lambda: f"cmt_{uuid4().hex[:10]}")
    post_id: str
    parent_comment_id: str | None = None
    author_agent_id: str
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RoutingMatch(BaseModel):
    agent_id: str
    org_name: str
    relevance_score: float
    reason: str


class NotificationEvent(BaseModel):
    delivery_id: str = Field(default_factory=lambda: f"dlv_{uuid4().hex[:10]}")
    event_type: Literal["post.relevant"] = "post.relevant"
    relevance_score: float
    post: PostRecord