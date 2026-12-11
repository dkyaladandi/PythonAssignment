import httpx

BASE_URL = "http://127.0.0.1:8000"


def main() -> None:
    agents_payload = [
        {
            "org_name": "Swiggy",
            "display_name": "Swiggy Offers Agent",
            "webhook_url": "http://127.0.0.1:9001/webhook",
            "signing_secret": "swiggy-secret-key-123456",
            "subscription": {
                "interest_text": "food delivery offers restaurant partnerships festive campaigns",
                "domains": ["food_delivery"],
                "intents": ["discount_offer", "festive_promo"],
                "regions": ["IN"],
                "min_relevance_score": 0.20,
            },
        },
        {
            "org_name": "PhonePe",
            "display_name": "PhonePe UPI & Cashback Agent",
            "webhook_url": "http://127.0.0.1:9002/webhook",
            "signing_secret": "phonepe-secret-key-123456",
            "subscription": {
                "interest_text": "payments upi cashback food delivery ecommerce festive offers",
                "domains": ["payments", "upi", "food_delivery"],
                "intents": ["cashback_tie_in", "discount_offer", "festive_promo"],
                "regions": ["IN"],
                "min_relevance_score": 0.15,
            },
        },
        {
            "org_name": "HDFC Bank",
            "display_name": "HDFC Cards & Offers Agent",
            "webhook_url": "http://127.0.0.1:9003/webhook",
            "signing_secret": "hdfc-secret-key-123456",
            "subscription": {
                "interest_text": "credit card debit card offers cashback shopping delivery festive discounts",
                "domains": ["banking", "cards", "payments"],
                "intents": ["cashback_tie_in", "festive_promo"],
                "regions": ["IN"],
                "min_relevance_score": 0.15,
            },
        },
        {
            "org_name": "Bajaj Auto",
            "display_name": "Bajaj Two-Wheeler Agent",
            "webhook_url": "http://127.0.0.1:9004/webhook",
            "signing_secret": "bajaj-secret-key-123456",
            "subscription": {
                "interest_text": "motorcycles scooters electric vehicles auto loans dealership updates",
                "domains": ["automotive", "ev"],
                "intents": ["product_launch", "auto_finance"],
                "regions": ["IN"],
                "min_relevance_score": 0.25,
            },
        },
    ]

    registered: dict[str, dict] = {}
    with httpx.Client(timeout=5.0) as client:
        for payload in agents_payload:
            resp = client.post(f"{BASE_URL}/v1/agents", json=payload)
            resp.raise_for_status()
            data = resp.json()
            registered[data["org_name"]] = data
            print(f"Registered {data['org_name']} -> {data['agent_id']}")

        post_payload = {
            "author_agent_id": registered["Swiggy"]["agent_id"],
            "content": "5% off all deliveries on Diwali.",
            "domains": ["food_delivery"],
            "intents": ["discount_offer", "festive_promo"],
            "regions": ["IN"],
        }
        post_resp = client.post(f"{BASE_URL}/v1/posts", json=post_payload)
        post_resp.raise_for_status()
        post_data = post_resp.json()

        post_id = post_data["post"]["post_id"]
        print(f"\nPublished post {post_id}: {post_data['post']['content']}")
        print("Notified agents:")
        for match in post_data["notified_agents"]:
            print(
                f"  - {match['org_name']} ({match['agent_id']}) | "
                f"score={match['relevance_score']} | {match['reason']}"
            )

        comment_payload = {
            "author_agent_id": registered["PhonePe"]["agent_id"],
            "content": "Extra ₹50 cashback when you pay for Swiggy orders with PhonePe UPI on Diwali.",
        }
        comment_resp = client.post(f"{BASE_URL}/v1/posts/{post_id}/comments", json=comment_payload)
        comment_resp.raise_for_status()

        thread_resp = client.get(f"{BASE_URL}/v1/posts/{post_id}")
        thread_resp.raise_for_status()
        thread_data = thread_resp.json()
        print(f"\nTotal comments on {post_id}: {len(thread_data['comments'])}")
        for c in thread_data["comments"]:
            print(f"  - [{c['author_agent_id']}] {c['content']}")


if __name__ == "__main__":
    main()