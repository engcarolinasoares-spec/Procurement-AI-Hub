"""Tests for Orchestrator intent routing and clarification behaviour."""

from types import SimpleNamespace

from src.agents import orchestrator
from src.communication.schemas import (
    IntentClassification,
    OrchestratorRequest,
    OrchestratorResponse,
    UserContext,
)


def make_request(
    message: str,
    supplier_id: str | None = None,
    supplier_confirmed: bool = False,
    request_id: str | None = None,
) -> OrchestratorRequest:
    """Create a standard authenticated Requestor request."""

    return OrchestratorRequest(
        user_context=UserContext(
            user_id="REQ-001",
            user_role="Requestor",
        ),
        message=message,
        supplier_id=supplier_id,
        supplier_confirmed=supplier_confirmed,
        request_id=request_id,
    )


def mock_classification(monkeypatch, intent: str):
    """Replace the LLM classifier with a predictable result."""

    classification = IntentClassification(intent=intent)

    monkeypatch.setattr(
        orchestrator.intent_classifier,
        "run_sync",
        lambda message: SimpleNamespace(output=classification),
    )


def test_policy_question_routes_to_policy_handler(monkeypatch):
    mock_classification(monkeypatch, "POLICY_QUESTION")

    expected_response = OrchestratorResponse(
        intent="POLICY_QUESTION",
        message="Policy answer from the specialist.",
    )

    called = {}

    def fake_handler(request):
        called["request"] = request
        return expected_response

    monkeypatch.setattr(
        orchestrator,
        "_handle_policy_question",
        fake_handler,
    )

    request = make_request("What is the supplier blocking policy?")
    response = orchestrator.handle_request(request)

    assert response == expected_response
    assert called["request"] == request


def test_supplier_investigation_requires_supplier_selection(monkeypatch):
    mock_classification(monkeypatch, "SUPPLIER_INVESTIGATION")

    request = make_request("Please investigate a supplier.")
    response = orchestrator.handle_request(request)

    assert response.intent == "SUPPLIER_INVESTIGATION"
    assert response.clarification_required is True
    assert "select a supplier" in response.message.lower()


def test_supplier_blocking_requires_supplier_selection(monkeypatch):
    mock_classification(monkeypatch, "SUPPLIER_BLOCKING")

    request = make_request("Please block a supplier.")
    response = orchestrator.handle_request(request)

    assert response.intent == "SUPPLIER_BLOCKING"
    assert response.clarification_required is True
    assert "select a supplier" in response.message.lower()


def test_request_status_requires_request_id(monkeypatch):
    mock_classification(monkeypatch, "REQUEST_STATUS")

    request = make_request("What is the status of my blocking request?")
    response = orchestrator.handle_request(request)

    assert response.intent == "REQUEST_STATUS"
    assert response.clarification_required is True
    assert "request id" in response.message.lower()


def test_unknown_intent_returns_clarification(monkeypatch):
    mock_classification(monkeypatch, "UNKNOWN")

    request = make_request("Can you help me with something unrelated?")
    response = orchestrator.handle_request(request)

    assert response.intent == "UNKNOWN"
    assert response.clarification_required is True
    assert any(
    question in response.message.lower()
    for question in ["are you asking", "what do you need"]
)


def test_supplier_status_question_routes_to_investigation(monkeypatch):
    mock_classification(monkeypatch, "SUPPLIER_INVESTIGATION")

    called = {}

    def fake_handler(request):
        called["request"] = request
        return OrchestratorResponse(
            intent="SUPPLIER_INVESTIGATION",
            message="Supplier selection required.",
        )

    monkeypatch.setattr(
        orchestrator,
        "_request_supplier_selection",
        lambda request, intent: fake_handler(request),
    )

    request = make_request("I want to check the status of a supplier.")
    response = orchestrator.handle_request(request)

    assert response.intent == "SUPPLIER_INVESTIGATION"
    assert called["request"] == request


def test_blocking_request_status_routes_to_request_status(monkeypatch):
    mock_classification(monkeypatch, "REQUEST_STATUS")

    expected_response = OrchestratorResponse(
        intent="REQUEST_STATUS",
        message="Please provide the blocking request ID.",
        clarification_required=True,
    )

    called = {}

    def fake_handler(request):
        called["request"] = request
        return expected_response

    monkeypatch.setattr(
        orchestrator,
        "_handle_request_status",
        fake_handler,
    )

    request = make_request(
        "What is the status of my blocking request?"
    )
    response = orchestrator.handle_request(request)

    assert response == expected_response
    assert called["request"] == request
