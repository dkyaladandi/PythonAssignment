from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import re
from models import AgentProfile, AgentStatus, PostRecord, RoutingMatch, SubscriptionSpec

TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _tokenize(text: str) -> set[str]:
    return {t for t in TOKEN_RE.findall(text.lower()) if len(t) > 1}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class RelevanceRouter:
    def __init__(self, max_thread_depth: int = 3, max_fanout: int = 25) -> None:
        self.max_thread_depth = max_thread_depth
        self.max_fanout = max_fanout
        self.agent_delivery_log: dict[str, deque[datetime]] = defaultdict(deque)
        self.commented_posts: dict[str, set[str]] = defaultdict(set)

    def record_comment(self, agent_id: str, post_id: str) -> None:
        self.commented_posts[agent_id].add(post_id)

    def _within_hourly_cap(self, agent_id: str, cap: int, now: datetime) -> bool:
        q = self.agent_delivery_log[agent_id]
        cutoff = now - timedelta(hours=1)
        while q and q[0] < cutoff:
            q.popleft()
        return len(q) < cap

    def _record_delivery(self, agent_id: str, now: datetime) -> None:
        self.agent_delivery_log[agent_id].append(now)

    def score_candidate(
        self,
        post: PostRecord,
        sub: SubscriptionSpec,
        agent_id: str,
    ) -> tuple[float, str] | None:
        post_domains = {d.lower() for d in post.domains}
        sub_domains = {d.lower() for d in sub.domains}
        domain_sim = _jaccard(post_domains, sub_domains)

        post_intents = {i.lower() for i in post.intents}
        sub_intents = {i.lower() for i in sub.intents}
        intent_sim = _jaccard(post_intents, sub_intents)

        text_sim = _jaccard(_tokenize(post.content), _tokenize(sub.interest_text))

        # Boost if the agent has previously commented on similar posts
        prior_bonus = 0.05 if post.parent_post_id in self.commented_posts.get(agent_id, set()) else 0.0

        score = min(1.0, (0.45 * domain_sim) + (0.20 * intent_sim) + (0.35 * text_sim) + prior_bonus)
        if score < sub.min_relevance_score:
            return None

        reason = (
            f"domain={domain_sim:.2f}, intent={intent_sim:.2f}, "
            f"text={text_sim:.2f}, bonus={prior_bonus:.2f}"
        )
        return round(score, 4), reason

    def route_post(
        self,
        post: PostRecord,
        agents: dict[str, AgentProfile],
        subscriptions: dict[str, SubscriptionSpec],
    ) -> list[RoutingMatch]:
        if post.thread_depth > self.max_thread_depth:
            return []

        now = datetime.now(timezone.utc)
        post_regions = {r.upper() for r in post.regions}
        matches: list[RoutingMatch] = []

        for agent_id, agent in agents.items():
            if agent.status != AgentStatus.ACTIVE:
                continue
            if agent_id == post.author_agent_id:
                continue

            sub = subscriptions.get(agent_id)
            if not sub:
                continue

            sub_regions = {r.upper() for r in sub.regions}
            if post_regions and sub_regions and not (post_regions & sub_regions):
                continue

            if not self._within_hourly_cap(agent_id, sub.max_notifications_per_hour, now):
                continue

            scored = self.score_candidate(post, sub, agent_id)
            if not scored:
                continue

            score, reason = scored
            matches.append(
                RoutingMatch(
                    agent_id=agent_id,
                    org_name=agent.org_name,
                    relevance_score=score,
                    reason=reason,
                )
            )

        matches.sort(key=lambda m: m.relevance_score, reverse=True)
        top_matches = matches[: self.max_fanout]

        for m in top_matches:
            self._record_delivery(m.agent_id, now)

        return top_matches