import os, sys, tempfile
from pathlib import Path
os.environ["CRWB_DATA"] = tempfile.mkdtemp(prefix="crwb_test_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import crwb.parts.unit  # noqa: E402,F401  部品の登録
