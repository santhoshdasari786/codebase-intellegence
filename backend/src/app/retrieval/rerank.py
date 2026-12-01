"""Whether the evidence is strong enough, and what to suggest when it is not."""

from app.retrieval.filters import SearchFilters
from app.retrieval.models import Decision, SearchPlan, Tip


def decide(*, found: bool, named: bool, scores: list[float], minimum: float | None) -> Decision:
    """Too weak when nothing was found, or the best score is under the set minimum.

    A named definition or a chosen endpoint is enough by itself. With no scores, because
    reranking is off or failed, or no minimum set, there is no score cut-off.
    """

    if not found:
        return "insufficient"
    if named or minimum is None or not scores:
        return "enough"
    return "enough" if max(scores) >= minimum else "insufficient"


def tips_for(plan: SearchPlan, filters: SearchFilters, closest: list[str]) -> list[Tip]:
    """Fixed advice, chosen by rule."""

    tips: list[Tip] = []
    if not plan.identifiers:
        tips.append("use_exact_name")
    if filters != SearchFilters():
        tips.append("remove_filters")
    if closest:
        tips.append("open_closest_file")
    return tips
