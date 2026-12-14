"""Lanceur : `python run.py "Quel mois a eu le plus de commandes ?"` (sans rien installer)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from analyst_agent.cli import main  # noqa: E402

sys.exit(main())
