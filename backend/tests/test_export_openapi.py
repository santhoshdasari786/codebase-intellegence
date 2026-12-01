import json

import pytest

from app.export_openapi import openapi_json


def test_the_document_ignores_this_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EMBEDDING_MODEL", "not-a-model")

    document = json.loads(openapi_json())

    assert "/api/v1/system" in document["paths"]
    schemas = document["components"]["schemas"]
    assert {"ErrorBody", "ErrorCode"} <= set(schemas)
    # Validation failures use the same error body as everything else.
    assert "HTTPValidationError" not in schemas
