import os
import sys
import tempfile
from pathlib import Path

# Tests use a throwaway database, never the demo data. Set before db is imported.
os.environ["MAIHELP_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
