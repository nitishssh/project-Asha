import os
import tempfile
from pathlib import Path

# Keep test runs out of the real database (backend/data/asha.db). This runs before
# any test module imports the app, so get_database() picks the temporary file up.
_TEST_DB_DIR = tempfile.mkdtemp(prefix="asha-test-db-")
os.environ["ASHA_DB_PATH"] = str(Path(_TEST_DB_DIR) / "asha.db")
