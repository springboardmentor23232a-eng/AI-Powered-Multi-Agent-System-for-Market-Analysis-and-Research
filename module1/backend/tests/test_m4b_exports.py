import io
import zipfile

from app import report_export
from tests.test_m3_supervisor import start, supervise


def test_markdown_has_charts_as_text_and_tables():
    res, _ = supervise()
    md = report_export.to_markdown(res.report)
    assert "**Charts (past prices only)**" in md and "Revenue and net income by year" in md
    assert any(ch in md for ch in "\u2581\u2588") and "charts/price.svg" not in md   # plain .md has no dangling image links


def test_zip_bundle_has_md_svgs_pdf():
    res, _ = supervise()
    z = zipfile.ZipFile(io.BytesIO(report_export.to_zip(res.report)))
    names = z.namelist()
    assert {"report.md", "charts/price.svg", "charts/rsi.svg", "charts/fundamental.svg"} <= set(names) and any(n.endswith(".pdf") for n in names)
    assert "![" in z.read("report.md").decode() and z.read("charts/price.svg").lstrip().startswith(b"<?xml") or b"<svg" in z.read("charts/price.svg")


def test_zip_endpoint(user_client, make_client):
    tid = start(user_client)
    r = user_client.get(f"/api/research/{tid}/report.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip" and zipfile.ZipFile(io.BytesIO(r.content)).testzip() is None
    assert make_client("eve@example.com").get(f"/api/research/{tid}/report.zip").status_code == 404
