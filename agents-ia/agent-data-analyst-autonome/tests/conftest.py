import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data_agent.corrupt import write_all  # noqa: E402


@pytest.fixture(scope="session")
def data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("donnees")
    write_all(folder, n=1500, seed=42, corrupt_seed=7)
    return folder, json.loads((folder / "defects.json").read_text(encoding="utf-8"))
