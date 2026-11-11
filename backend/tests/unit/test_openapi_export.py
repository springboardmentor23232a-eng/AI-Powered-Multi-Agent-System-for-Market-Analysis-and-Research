import os
import subprocess
import sys
from pathlib import Path

from app.evaluation.openapi_export import build_postman_collection


BACKEND = Path(__file__).resolve().parents[2]


def test_postman_collection_covers_openapi_routes_and_auth():
    schema = {
        "info": {"title": "Fixture API"},
        "components": {
            "schemas": {
                "ResearchRequest": {
                    "type": "object",
                    "required": ["ticker", "password"],
                    "properties": {
                        "ticker": {"type": "string"},
                        "password": {"type": "string", "format": "password"},
                        "optional_note": {"type": "string"},
                        "as_of": {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]},
                    },
                },
            },
        },
        "paths": {
            "/research": {
                "post": {
                    "tags": ["research"],
                    "summary": "Start research",
                    "operationId": "start_research",
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ResearchRequest"},
                            },
                        },
                    },
                    "security": [{"HTTPBearer": []}],
                },
            },
            "/stocks/{ticker}/prices": {
                "get": {
                    "tags": ["stocks"],
                    "summary": "Get prices",
                    "parameters": [
                        {"name": "ticker", "in": "path", "required": True},
                        {"name": "period", "in": "query", "required": False},
                    ],
                },
            },
        },
    }

    collection = build_postman_collection(schema)
    groups = {item["name"]: item["item"] for item in collection["item"]}
    research_request = groups["research"][0]["request"]
    prices_request = groups["stocks"][0]["request"]

    assert collection["info"]["name"] == "Fixture API"
    assert research_request["auth"]["type"] == "bearer"
    assert '"ticker": "TCS"' in research_request["body"]["raw"]
    assert '"password": "change-me"' in research_request["body"]["raw"]
    assert "optional_note" not in research_request["body"]["raw"]
    assert prices_request["url"]["raw"] == "{{baseUrl}}/stocks/:ticker/prices"
    assert prices_request["url"]["query"][0]["key"] == "period"
    assert prices_request["url"]["variable"] == [{"key": "ticker", "value": "TCS"}]


def test_production_docs_endpoints_remain_disabled():
    env = {**os.environ, "ENVIRONMENT": "production"}
    script = "from app.main import app; assert app.docs_url is None; assert app.openapi_url is None"

    subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
