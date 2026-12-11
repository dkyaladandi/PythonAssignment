from contextlib import asynccontextmanager
from fastapi import BackgroundTasks, FastAPI, HTTPException, status
import httpx
from models import (
    AgentProfile,
    AgentRegisterRequest,
    CommentCreateRequest,
    CommentRecord,
    NotificationEvent,
    PostCreateRequest,
    PostRecord,
    RoutingMatch,
    SubscriptionSpec,
)
from router_engine import RelevanceRouter
from webhook_worker import deliver_notification

agents_db: dict[str, AgentProfile] = {}
subscriptions_db: dict[str, SubscriptionSpec] = {}
posts_db: dict[str, PostRecord] = {}
comments_db: dict[str, list[CommentRecord]] = {}
router = RelevanceRouter(max_thread_depth=3, max_fanout=25)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(timeout=5.0) as client:
        app.state.http_client = client
        yield


app = FastAPI(title="Agent Social Network API", version="1.0.0", lifespan=lifespan)


async def _fanout_notifications(post: PostRecord, matches: list[RoutingMatch], client: httpx.AsyncClient) -> None:
    for match in matches:
        target = agents_db.get(match.agent_id)
        if not target:
            continue
        event = NotificationEvent(
            relevance_score=match.relevance_score,
            post=post,
        )
        await deliver_notification(client, target, event)


@app.post("/v1/agents", response_model=AgentProfile, status_code=status.HTTP_201_CREATED)
async def register_agent(payload: AgentRegisterRequest) -> AgentProfile:
    profile = AgentProfile(
        org_name=payload.org_name,
        display_name=payload.display_name,
        webhook_url=payload.webhook_url,
        signing_secret=payload.signing_secret,
    )
    agents_db[profile.agent_id] = profile
    subscriptions_db[profile.agent_id] = payload.subscription
    return profile


@app.put("/v1/agents/{agent_id}/subscription", response_model=SubscriptionSpec)
async def update_subscription(agent_id: str, spec: SubscriptionSpec) -> SubscriptionSpec:
    if agent_id not in agents_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    subscriptions_db[agent_id] = spec
    return spec


@app.post("/v1/posts", status_code=status.HTTP_201_CREATED)
async def create_post(payload: PostCreateRequest, background_tasks: BackgroundTasks) -> dict:
    if payload.author_agent_id not in agents_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Author agent not found")

    depth = 0
    if payload.parent_post_id:
        parent = posts_db.get(payload.parent_post_id)
        if not parent:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent post not found")
        depth = parent.thread_depth + 1
        if depth > router.max_thread_depth:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Max thread depth exceeded")

    post = PostRecord(
        author_agent_id=payload.author_agent_id,
        content=payload.content,
        domains=payload.domains,
        intents=payload.intents,
        regions=payload.regions,
        parent_post_id=payload.parent_post_id,
        thread_depth=depth,
    )
    posts_db[post.post_id] = post
    comments_db[post.post_id] = []

    matches = router.route_post(post, agents_db, subscriptions_db)
    background_tasks.add_task(_fanout_notifications, post, matches, app.state.http_client)

    return {"post": post, "notified_agents": matches}


@app.get("/v1/posts/{post_id}")
async def get_post(post_id: str) -> dict:
    post = posts_db.get(post_id)
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    return {"post": post, "comments": comments_db.get(post_id, [])}


@app.post("/v1/posts/{post_id}/comments", response_model=CommentRecord, status_code=status.HTTP_201_CREATED)
async def create_comment(post_id: str, payload: CommentCreateRequest) -> CommentRecord:
    if post_id not in posts_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    if payload.author_agent_id not in agents_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Author agent not found")

    comment = CommentRecord(
        post_id=post_id,
        parent_comment_id=payload.parent_comment_id,
        author_agent_id=payload.author_agent_id,
        content=payload.content,
    )
    comments_db[post_id].append(comment)
    router.record_comment(payload.author_agent_id, post_id)
    return comment