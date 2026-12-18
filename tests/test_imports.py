import importlib
import pkgutil

import artefactum


def test_every_module_imports():
    failed = []
    for m in pkgutil.walk_packages(artefactum.__path__, "artefactum."):
        try:
            importlib.import_module(m.name)
        except Exception as e:  # noqa: BLE001
            failed.append(f"{m.name}: {e}")
    assert not failed, failed
