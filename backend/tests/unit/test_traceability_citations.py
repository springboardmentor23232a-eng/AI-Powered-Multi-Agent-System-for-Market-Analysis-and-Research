import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DOC_PATH = REPO_ROOT / "docs" / "MODULE1_TRACEABILITY.md"


def test_traceability_doc_exists():
    assert DOC_PATH.exists(), f"Traceability document not found at {DOC_PATH}"


def test_traceability_cited_files_exist():
    text = DOC_PATH.read_text(encoding="utf-8")
    # Match backticked paths ending in .tsx, .ts, .py, .yml, .md
    cited_paths = set(re.findall(r"`([a-zA-Z0-9_\-\./]+\.(?:py|tsx|ts|yml|md))`", text))
    assert len(cited_paths) > 0, "No file paths found in traceability doc"

    missing_paths = []
    for rel_path in cited_paths:
        # Strip sub-path prefixes or component names if any
        clean_path = rel_path.split("::")[0].strip()
        full_path = REPO_ROOT / clean_path
        if not full_path.exists():
            missing_paths.append(clean_path)

    assert not missing_paths, f"The following cited paths in MODULE1_TRACEABILITY.md do not exist: {missing_paths}"


def test_traceability_cited_tests_exist():
    text = DOC_PATH.read_text(encoding="utf-8")
    # Match test identifiers like `test_module1_flow.py::test_full_module1_registration_to_history_flow`
    cited_tests = set(re.findall(r"`([a-zA-Z0-9_]+\.py::[a-zA-Z0-9_]+)`", text))
    assert len(cited_tests) > 0, "No test identifiers found in traceability doc"

    missing_tests = []
    for test_id in cited_tests:
        filename, test_func = test_id.split("::")
        # Locate the test file in backend/tests
        matches = list((REPO_ROOT / "backend" / "tests").rglob(filename))
        if not matches:
            missing_tests.append(f"{test_id} (file not found)")
            continue

        test_file_path = matches[0]
        tree = ast.parse(test_file_path.read_text(encoding="utf-8"), filename=str(test_file_path))
        func_names = {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}

        if test_func not in func_names:
            missing_tests.append(f"{test_id} (function {test_func} not in {test_file_path.name})")

    assert not missing_tests, f"The following cited tests in MODULE1_TRACEABILITY.md do not exist: {missing_tests}"

