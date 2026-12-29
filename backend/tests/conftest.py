import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Tests run against a throwaway database and a synthetic test provider (tests/sample_provider.py), never the network. The app itself never uses synthetic data.
_db = Path(tempfile.gettempdir()) / "orionnex_test.db"
_db.unlink(missing_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{_db.as_posix()}"
os.environ["DATA_SOURCE"] = "kaggle"
os.environ["SECRET_KEY"] = "test-secret-key-used-only-by-the-test-suite-0123456789"

# Models are trained and saved in a throwaway folder, so the tests never depend on or overwrite the shipped ones.
os.environ["ORIONNEX_MODEL_DIR"] = str(Path(tempfile.gettempdir()) / "orionnex_test_models")

# Swap in the test provider before any router imports get_provider.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app.marketdata as _marketdata  # noqa: E402
from sample_provider import SampleProvider  # noqa: E402

_provider = SampleProvider()
_marketdata.get_provider = lambda: _provider
