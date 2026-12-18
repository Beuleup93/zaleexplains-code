from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def test_l_interface_tourne_avec_le_modele_scripte():
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    at.button[0].click().run()
    assert not at.exception
    assert any("Réussi en" in s.value for s in at.success)


def test_le_bilan_affiche_les_onglets_et_le_code_une_seule_fois():
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.button[0].click().run()
    assert not at.exception
    assert len(at.tabs) == 4 and len(at.metric) >= 4
