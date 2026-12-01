import pytest

from app.core.errors import AppError, ErrorCode
from app.providers.llm import RewrittenQuestion, Turn
from app.retrieval.filters import SearchFilters
from app.retrieval.planner import Planner, find_identifiers, find_intent
from fakes import FakeAnswerModel


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Where is verify_password defined?", ["verify_password"]),
        ("What does `login` do?", ["login"]),
        ("How does InvoiceSender work?", ["InvoiceSender"]),
        ("Explain addToCart, please.", ["addToCart"]),
        ("What is in app/auth.py?", ["app/auth.py"]),
        ("What does POST /login return?", ["/login"]),
        ("Is MAX_RETRIES used in config.yaml?", ["MAX_RETRIES", "config.yaml"]),
        ("Look at orders.service.create().", ["orders.service.create"]),
        ("How does signing in work?", []),
        ("What is the API for? E.g. users.", []),
        ("`x` and `x` and ``", []),
    ],
)
def test_identifiers(question: str, expected: list[str]) -> None:
    assert find_identifiers(question) == expected


def test_identifiers_are_limited() -> None:
    question = " ".join(f"name_{i}" for i in range(40)) + " " + "x_" * 300

    found = find_identifiers(question)

    assert len(found) == 10
    assert all(len(item) <= 200 for item in found)


@pytest.mark.parametrize(
    ("question", "intent"),
    [
        ("Which endpoints exist?", "endpoints"),
        ("What does the /login route do?", "endpoints"),
        ("What happens on GET requests?", "endpoints"),
        ("What are the main dependencies?", "dependencies"),
        ("Which libraries are used?", "dependencies"),
        ("What imports app/auth.py?", "relationships"),
        ("Which files depend on the mailer?", "relationships"),
        ("Where is verify_password called from?", "relationships"),
        ("How is a password checked?", "code"),
        ("How do I get the total?", "code"),
    ],
)
def test_intent(question: str, intent: str) -> None:
    assert find_intent(question) == intent


async def test_a_first_question_uses_rules_only() -> None:
    model = FakeAnswerModel()
    filters = SearchFilters(languages=["python"])

    result = await Planner(model).plan("Where is verify_password?", [], filters, None)

    assert model.rewrites == []
    assert result.usage is None
    plan = result.plan
    assert plan.query == "Where is verify_password?"
    assert plan.identifiers == ["verify_password"]
    assert plan.filters == filters
    assert plan.inferred == SearchFilters()


HISTORY = [
    Turn(role="user", content="How does verify_password work?"),
    Turn(role="assistant", content="It hashes."),
]


async def test_a_follow_up_is_rewritten() -> None:
    model = FakeAnswerModel()
    model.rewritten = RewrittenQuestion(
        query="Where is verify_password called from?",
        identifiers=["verify_password"],
        languages=["python"],
        file_kinds=["source", "nonsense"],
        symbol_kinds=["function", "gadget"],
        path_prefix="app/",
        intent="relationships",
    )

    result = await Planner(model).plan("and where is it called?", HISTORY, SearchFilters(), None)

    plan = result.plan
    assert plan.query == "Where is verify_password called from?"
    assert plan.intent == "relationships"
    assert plan.filters == SearchFilters()
    assert plan.inferred == SearchFilters(
        languages=["python"], file_kinds=["source"], symbol_kinds=["function"], path_prefix="app/"
    )
    assert result.usage is not None
    system, history, question = model.rewrites[0]
    assert "search query" in system
    assert history == HISTORY
    assert question == "and where is it called?"


async def test_a_failed_rewrite_falls_back_to_the_question_and_last_names() -> None:
    model = FakeAnswerModel()
    model.rewrite_error = AppError(ErrorCode.ANSWER_SERVICE_UNAVAILABLE)

    result = await Planner(model).plan("and where is it called?", HISTORY, SearchFilters(), None)

    assert result.plan.query == "and where is it called?"
    assert result.plan.identifiers == ["verify_password"]
    assert result.plan.intent == "relationships"
    assert result.usage is None


async def test_an_overlong_rewrite_is_cut() -> None:
    model = FakeAnswerModel()
    model.rewritten = RewrittenQuestion(query="q " * 5000, identifiers=["x" * 500, "ok_name"])

    result = await Planner(model).plan("and?", HISTORY, SearchFilters(), None)

    assert len(result.plan.query) <= 2000
    assert result.plan.identifiers == ["ok_name"]
