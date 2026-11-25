import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DOC_PATHS = [
    REPO_ROOT / "docs" / "MODULE1_TRACEABILITY.md",
    REPO_ROOT / "docs" / "MODULE3_TRACEABILITY.md",
    REPO_ROOT / "docs" / "MODULE4_TRACEABILITY.md",
]


def test_traceability_doc_exists():
    for doc_path in DOC_PATHS:
        assert doc_path.exists(), f"Traceability document not found at {doc_path}"


def test_traceability_cited_files_exist():
    for doc_path in DOC_PATHS:
        text = doc_path.read_text(encoding="utf-8")
        cited_paths = set(re.findall(r"`([a-zA-Z0-9_\-\./]+\.(?:py|tsx|ts|yml|md))`", text))
        assert len(cited_paths) > 0, f"No file paths found in {doc_path.name}"

        missing_paths = []
        for rel_path in cited_paths:
            clean_path = rel_path.split("::")[0].strip()
            full_path = REPO_ROOT / clean_path
            if not full_path.exists():
                missing_paths.append(clean_path)

        assert not missing_paths, f"The following cited paths in {doc_path.name} do not exist: {missing_paths}"


def test_traceability_cited_tests_exist():
    for doc_path in DOC_PATHS:
        text = doc_path.read_text(encoding="utf-8")
        cited_tests = set(re.findall(r"`([a-zA-Z0-9_]+\.py::[a-zA-Z0-9_]+)`", text))
        assert len(cited_tests) > 0, f"No test identifiers found in {doc_path.name}"

        missing_tests = []
        for test_id in cited_tests:
            filename, test_func = test_id.split("::")
            matches = list((REPO_ROOT / "backend" / "tests").rglob(filename))
            if not matches:
                missing_tests.append(f"{test_id} (file not found)")
                continue

            test_file_path = matches[0]
            tree = ast.parse(test_file_path.read_text(encoding="utf-8"), filename=str(test_file_path))
            func_names = {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}

            if test_func not in func_names:
                missing_tests.append(f"{test_id} (function {test_func} not in {test_file_path.name})")

        assert not missing_tests, f"The following cited tests in {doc_path.name} do not exist: {missing_tests}"

