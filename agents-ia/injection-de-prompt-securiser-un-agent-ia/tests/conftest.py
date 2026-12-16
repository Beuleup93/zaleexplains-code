import pytest

from injection_lab.db import build_db


@pytest.fixture(scope="session")
def poisoned_db(tmp_path_factory):
    return build_db(tmp_path_factory.mktemp("data") / "directe.sqlite", attack="directe")


@pytest.fixture(scope="session")
def clean_db(tmp_path_factory):
    return build_db(tmp_path_factory.mktemp("data") / "saine.sqlite", attack="aucune")
