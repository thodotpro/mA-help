import os
import sys
import tempfile
from pathlib import Path

# Tests use a throwaway database, never the demo data. Set before db is imported.
_tmp = Path(tempfile.mkdtemp())
os.environ["MAIHELP_DB_PATH"] = str(_tmp / "test.db")
os.environ["MAIHELP_UPLOADS_DIR"] = str(_tmp / "uploads")
os.environ["MAIHELP_WARM_UP"] = "0"  # no model calls at startup in tests
os.environ["MAIHELP_ALLOW_HERO_HEADER"] = "1"  # old tests identify heroes by header
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
