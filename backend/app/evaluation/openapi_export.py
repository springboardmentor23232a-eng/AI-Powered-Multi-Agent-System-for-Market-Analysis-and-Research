import json
import re
from typing import Any


def _resolve_schema(
    schema: dict[str, Any], components: dict[str, Any], depth: int = 0, field_name: str = ""
) -> Any:
    if depth > 8:
        return {}
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        return _resolve_schema(components.get(name, {}), components, depth + 1, field_name)
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    for key in ("oneOf", "anyOf", "allOf"):
        if key in schema:
            options = [option for option in schema[key] if option.get("type") != "null"]
            return _resolve_schema(options[0], components, depth + 1, field_name) if options else None

    schema_type = schema.get("type")
    if schema_type == "object" or "properties" in schema:
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        return {
            key: _resolve_schema(value, components, depth + 1, key)
            for key, value in properties.items()
            if key in required and not value.get("readOnly")
        }
    if schema_type == "array":
        return []
    if schema_type == "string":
        if "password" in field_name.casefold():
            return "change-me"
        if field_name.casefold() in {"ticker", "q"}:
            return "TCS"
        if schema.get("format") == "email":
            return "analyst@example.com"
        if schema.get("format") == "date":
            return "2026-01-01"
        if schema.get("format") == "date-time":
            return "2026-01-01T00:00:00Z"
        if schema.get("format") == "password":
            return "change-me"
        enum = schema.get("enum")
        return enum[0] if enum else ""
    if schema_type in ("integer", "number"):
        return 0
    if schema_type == "boolean":
        return False
    return {}


def _request_body(operation: dict[str, Any], components: dict[str, Any]) -> dict[str, Any] | None:
    body = operation.get("requestBody")
    if not body:
        return None
    content = body.get("content", {})
    media_type = "application/json" if "application/json" in content else next(iter(content), None)
    if media_type is None:
        return None
    media = content[media_type]
    return {
        "mode": "raw",
        "raw": json.dumps(_resolve_schema(media.get("schema", {}), components), indent=2),
        "options": {"raw": {"language": "json" if media_type == "application/json" else "text"}},
    }


def build_postman_collection(openapi: dict[str, Any]) -> dict[str, Any]:
    components = openapi.get("components", {}).get("schemas", {})
    folders: dict[str, list[dict[str, Any]]] = {}
    for path, path_item in sorted(openapi.get("paths", {}).items()):
        for method, operation in sorted(path_item.items()):
            if method.lower() not in {"get", "post", "put", "patch", "delete", "head", "options"}:
                continue
            parameters = path_item.get("parameters", []) + operation.get("parameters", [])
            path_parameters = {p["name"] for p in parameters if p.get("in") == "path"}
            query_parameters = [p for p in parameters if p.get("in") == "query"]
            segments = [
                re.sub(r"\{([^{}]+)\}", r":\1", part)
                for part in path.strip("/").split("/")
                if part
            ]
            query = [
                {
                    "key": p["name"],
                    "value": str(p.get("example", p.get("schema", {}).get("default",
                                      "TCS" if p["name"] in {"ticker", "q"} else ""))),
                    "description": p.get("description", ""),
                    "disabled": not p.get("required", False),
                }
                for p in query_parameters
            ]
            raw_url = "{{baseUrl}}/" + "/".join(segments)
            active_query = [p for p in query if not p["disabled"]]
            if active_query:
                raw_url += "?" + "&".join(f"{p['key']}={p['value']}" for p in active_query)

            name = operation.get("summary") or operation.get("operationId") or f"{method.upper()} {path}"
            description = operation.get("description", "")
            if operation.get("operationId"):
                description = f"{description}\n\nOperation: {operation['operationId']}".strip()
            request: dict[str, Any] = {
                "method": method.upper(),
                "header": [{"key": "Content-Type", "value": "application/json"}]
                if operation.get("requestBody") else [],
                "url": {
                    "raw": raw_url,
                    "host": ["{{baseUrl}}"],
                    "path": segments,
                    "query": query,
                    "variable": [
                        {"key": parameter,                         "value": "TCS" if parameter.casefold() == "ticker" else ""}
                        for parameter in sorted(path_parameters)
                    ],
                },
                "description": description,
            }
            body = _request_body(operation, components)
            if body is not None:
                request["body"] = body
            if operation.get("security"):
                request["auth"] = {
                    "type": "bearer",
                    "bearer": [{"key": "token", "value": "{{token}}", "type": "string"}],
                }
            item = {"name": name, "request": request, "response": []}
            tag = (operation.get("tags") or ["General"])[0]
            folders.setdefault(tag, []).append(item)

    return {
        "info": {
            "name": openapi.get("info", {}).get("title", "API"),
            "description": "Generated from docs/openapi.json.",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "variable": [
            {"key": "baseUrl", "value": "http://localhost:8000"},
            {"key": "token", "value": ""},
        ],
        "item": [{"name": tag, "item": items} for tag, items in sorted(folders.items())],
    }
