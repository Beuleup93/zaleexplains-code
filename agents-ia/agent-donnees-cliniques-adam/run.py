"""Lanceur : `python run.py --help`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from adam_kit.cli import main  # noqa: E402

sys.exit(main())
