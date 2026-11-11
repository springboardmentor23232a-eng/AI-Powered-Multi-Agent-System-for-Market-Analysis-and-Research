#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation.openapi_export import build_postman_collection
from app.main import app


def main() -> None:
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    openapi = app.openapi()
    openapi_path = docs / "openapi.json"
    collection_path = docs / "postman_collection.json"
    openapi_path.write_text(json.dumps(openapi, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    collection_path.write_text(
        json.dumps(build_postman_collection(openapi), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    operation_count = sum(
        method.lower() in {"get", "post", "put", "patch", "delete", "head", "options"}
        for path in openapi.get("paths", {}).values()
        for method in path
    )
    print(f"Exported {operation_count} OpenAPI operations to {openapi_path} and {collection_path}")


if __name__ == "__main__":
    main()
