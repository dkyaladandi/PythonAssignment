import hashlib
import hmac
import json
import httpx
from models import AgentProfile, NotificationEvent


def sign_payload(secret: str, raw_body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def deliver_notification(
    client: httpx.AsyncClient,
    agent: AgentProfile,
    event: NotificationEvent,
    max_attempts: int = 3,
) -> bool:
    raw_body = json.dumps(event.model_dump(mode="json"), separators=(",", ":")).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-AgentNet-Signature": sign_payload(agent.signing_secret, raw_body),
        "X-AgentNet-Delivery-Id": event.delivery_id,
    }

    for _ in range(max_attempts):
        try:
            resp = await client.post(str(agent.webhook_url), content=raw_body, headers=headers)
            if 200 <= resp.status_code < 300:
                return True
        except httpx.HTTPError:
            pass
    return False