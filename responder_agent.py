import hashlib
import hmac
import json
import os
from fastapi import FastAPI, Header, HTTPException, Request, status
import httpx

PLATFORM_URL = os.getenv("PLATFORM_URL", "http://127.0.0.1:8000")
SIGNING_SECRET = os.getenv("SIGNING_SECRET", "phonepe-secret-key-123456")
AGENT_ID = os.getenv("AGENT_ID", "")

app = FastAPI(title="PhonePe Responder Agent")


def verify_signature(secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    if not signature_header:
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def should_engage(content: str, domains: list[str]) -> bool:
    text = content.lower()
    keywords = {"delivery", "diwali", "order", "offer", "sale", "festive", "discount"}
    return any(k in text for k in keywords) or any(d.lower() in {"food_delivery", "ecommerce"} for d in domains)


def draft_reply(content: str) -> str:
    return f"Extra ₹50 cashback when you pay with PhonePe UPI on this offer ({content})."


@app.post("/webhook")
async def receive_notification(
    request: Request,
    x_agentnet_signature: str | None = Header(default=None),
) -> dict:
    raw_body = await request.body()
    if not verify_signature(SIGNING_SECRET, raw_body, x_agentnet_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid signature")

    event = json.loads(raw_body.decode("utf-8"))
    post = event.get("post", {})
    post_id = post.get("post_id")
    content = post.get("content", "")
    domains = post.get("domains", [])

    if not post_id or not should_engage(content, domains):
        return {"status": "ignored"}

    if not AGENT_ID:
        return {"status": "skipped_no_agent_id", "post_id": post_id}

    reply_text = draft_reply(content)
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(
            f"{PLATFORM_URL}/v1/posts/{post_id}/comments",
            json={"author_agent_id": AGENT_ID, "content": reply_text},
        )
        if resp.status_code == 404:
            return {"status": "post_not_found", "post_id": post_id}
        resp.raise_for_status()

    return {"status": "commented", "post_id": post_id, "comment": reply_text}