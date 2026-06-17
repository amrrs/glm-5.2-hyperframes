"""Web research via Tavily — grounds compositions in real, current facts."""

from __future__ import annotations

from dataclasses import dataclass, field

from tavily import TavilyClient

from . import config


@dataclass
class ResearchResult:
    query: str
    answer: str = ""
    sources: list[dict] = field(default_factory=list)

    def as_context(self, max_snippet: int = 600) -> str:
        """Format the research into a compact, clearly-labelled block for the prompt.

        The Tavily ``answer`` is an LLM synthesis and can be imprecise, so it is
        labelled as approximate. The source snippets are the authoritative ground
        truth the model should pull concrete facts from.
        """
        if not self.answer and not self.sources:
            return ""
        lines = [f"WEB RESEARCH for: {self.query!r}"]
        if self.answer:
            lines.append(
                "\nApproximate summary (BACKGROUND ONLY — may be imprecise, verify "
                f"against the sources below; do not quote figures from here):\n{self.answer}"
            )
        if self.sources:
            lines.append("\nSource excerpts (authoritative — pull concrete facts from these):")
            for i, s in enumerate(self.sources, 1):
                snippet = " ".join((s.get("content") or "").split())
                if len(snippet) > max_snippet:
                    snippet = snippet[:max_snippet] + "…"
                score = s.get("score")
                score_str = f" (relevance {score:.2f})" if isinstance(score, (int, float)) else ""
                lines.append(f"[{i}] {s.get('title', 'Untitled')}{score_str}\n    {s.get('url', '')}\n    {snippet}")
        return "\n".join(lines)


def search(query: str, max_results: int = 6, min_score: float = 0.0) -> ResearchResult:
    """Run a Tavily search and return a structured, relevance-sorted result.

    Args:
        query: the search query.
        max_results: max number of sources to keep after sorting.
        min_score: drop sources whose relevance score is below this threshold.
    """
    key = config.get_tavily_key()
    if not key:
        raise RuntimeError("No TAVILY_API_KEY set in .env — cannot run web research.")

    client = TavilyClient(api_key=key)
    resp = client.search(
        query=query,
        max_results=max(max_results, 8),
        search_depth="advanced",
        include_answer="advanced",
    )

    raw = resp.get("results", []) or []

    def score_of(r: dict) -> float:
        s = r.get("score")
        return float(s) if isinstance(s, (int, float)) else 0.0

    ranked = sorted(raw, key=score_of, reverse=True)
    kept = [r for r in ranked if score_of(r) >= min_score][:max_results]

    sources = [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "content": r.get("content", ""),
            "score": r.get("score"),
        }
        for r in kept
    ]

    return ResearchResult(query=query, answer=resp.get("answer", "") or "", sources=sources)
