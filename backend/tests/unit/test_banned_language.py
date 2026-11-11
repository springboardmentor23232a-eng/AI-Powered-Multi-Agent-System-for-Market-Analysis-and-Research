"""Test to ensure forbidden / unapproved language never appears in UI source code or report templates.

Rules from VERITAS_MASTER_PROMPT.md:
- No recommendation language (BUY, HOLD, SELL, target price, advice-style upside).
- No unapproved risk models (VaR / Value-at-Risk).
- No overclaiming (hallucination-free, 100% reliable, 100% auditable, fully verified, cryptographic).
- No unverified claims of "Real-Time" or "Encrypted Data".
"""
import re
from pathlib import Path

# Paths to scan
ROOT_DIR = Path(__file__).resolve().parents[3]
FRONTEND_SRC = ROOT_DIR / "frontend" / "src"
BACKEND_APP = ROOT_DIR / "backend" / "app"

BANNED_PATTERNS = [
    # Recommendation / Advice language
    (r"\bBUY\b", "Recommendation rating 'BUY'"),
    (r"\bSELL\b", "Recommendation rating 'SELL'"),
    (r"\bHOLD\b", "Recommendation rating 'HOLD'"),
    (r"target price", "Recommendation language 'target price'"),
    (r"upside potential", "Recommendation language 'upside potential'"),
    # Unapproved risk metrics
    (r"\bVaR\b", "Unapproved metric 'VaR'"),
    (r"value-at-risk", "Unapproved metric 'Value-at-Risk'"),
    # Overclaims
    (r"hallucination-free", "Forbidden overclaim 'hallucination-free'"),
    (r"100%\s*reliable", "Forbidden overclaim '100% reliable'"),
    (r"100%\s*auditable", "Forbidden overclaim '100% auditable'"),
    (r"fully verified", "Forbidden overclaim 'fully verified'"),
    (r"cryptographic", "Forbidden overclaim 'cryptographic'"),
    # Unverified features
    (r"real-time\s+data", "Unverified claim 'real-time data'"),
    (r"encrypted data", "Unverified claim 'encrypted data'"),
]

# Patterns that are allowed in specific contexts (e.g. placeholder, threshold, holdings, buyout)
ALLOWED_EXCEPTIONS = [
    r"placeholder=",
    r"threshold",
    r"holdings",
    r"buyout",
    r"banned",
]


def test_no_banned_language_in_frontend():
    violations = []
    # Scan all TS/TSX/CSS files in frontend/src
    for path in FRONTEND_SRC.rglob("*"):
        if not path.is_file() or path.suffix not in (".ts", ".tsx", ".css", ".html"):
            continue
        # Skip test files testing for banned language
        if "test" in path.name:
            continue

        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()

        for line_no, line in enumerate(lines, 1):
            # Skip comments or imports if needed
            for pattern, desc in BANNED_PATTERNS:
                # Match case-insensitively for general phrases, case-sensitively for words like BUY/HOLD/SELL/VaR
                flags = 0 if pattern.startswith(r"\b") else re.IGNORECASE
                matches = re.finditer(pattern, line, flags)
                for m in matches:
                    matched_str = m.group(0)
                    # Check if line contains an allowed exception
                    if any(re.search(exc, line, re.IGNORECASE) for exc in ALLOWED_EXCEPTIONS):
                        continue
                    violations.append(f"{path.relative_to(ROOT_DIR)}:{line_no}: Found {desc} ('{matched_str}') in line: '{line.strip()}'")

    assert not violations, "Banned language found in frontend:\n" + "\n".join(violations)


def test_no_banned_language_in_backend_report_templates():
    violations = []
    # Scan backend/app/services/report.py and agents
    for path in [BACKEND_APP / "services" / "report.py", BACKEND_APP / "agents" / "risk.py"]:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()

        for line_no, line in enumerate(lines, 1):
            for pattern, desc in BANNED_PATTERNS:
                flags = 0 if pattern.startswith(r"\b") else re.IGNORECASE
                matches = re.finditer(pattern, line, flags)
                for m in matches:
                    matched_str = m.group(0)
                    if any(re.search(exc, line, re.IGNORECASE) for exc in ALLOWED_EXCEPTIONS):
                        continue
                    violations.append(f"{path.relative_to(ROOT_DIR)}:{line_no}: Found {desc} ('{matched_str}') in line: '{line.strip()}'")

    assert not violations, "Banned language found in backend report services:\n" + "\n".join(violations)


def test_no_banned_language_in_readme_and_docs():
    violations = []
    doc_paths = [ROOT_DIR / "README.md", *ROOT_DIR.glob("docs/*.md")]
    for path in doc_paths:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()

        for line_no, line in enumerate(lines, 1):
            for pattern, desc in BANNED_PATTERNS:
                flags = 0 if pattern.startswith(r"\b") else re.IGNORECASE
                matches = re.finditer(pattern, line, flags)
                for m in matches:
                    matched_str = m.group(0)
                    if any(re.search(exc, line, re.IGNORECASE) for exc in ALLOWED_EXCEPTIONS):
                        continue
                    violations.append(f"{path.relative_to(ROOT_DIR)}:{line_no}: Found {desc} ('{matched_str}') in line: '{line.strip()}'")

    assert not violations, "Banned language found in README/docs:\n" + "\n".join(violations)

