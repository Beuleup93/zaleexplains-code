"""Lanceur : `python run.py --help` (sans rien installer d'autre que les dépendances)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from injection_lab.cli import main  # noqa: E402

sys.exit(main())
