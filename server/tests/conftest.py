import os
import tempfile
from pathlib import Path

os.environ.setdefault("MONGODB_DATABASE", "kineframe_test")
os.environ.setdefault("TASK_MODE", "inline")
os.environ.setdefault("LOG_LEVEL", "ERROR")
os.environ.setdefault("LOCAL_STORAGE_PATH", str(Path(tempfile.mkdtemp(prefix="kineframe-tests-"))))
