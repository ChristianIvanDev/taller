import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ))

from taller.bd import Mysql  # noqa: E402


@pytest.fixture(scope="session")
def url() -> Iterator[str]:
    """Un MySQL de verdad, temporal."""
    p = subprocess.Popen(["node", "pruebas/mysql.mjs"], cwd=RAIZ, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout and p.stdin
    linea = p.stdout.readline()
    assert linea, "MySQL no arrancó"
    yield json.loads(linea)["url"]
    p.stdin.close()
    p.wait(30)


@pytest.fixture
def bd(url: str) -> Iterator[Mysql]:
    """Cada prueba tiene su propia base."""
    bd = Mysql(url, conexiones=1)
    with bd.transaccion() as s:
        s.hacer("DROP DATABASE taller")
        s.hacer("CREATE DATABASE taller")
    bd.cerrar()
    bd = Mysql(url, conexiones=24)
    bd.crear()
    yield bd
    bd.cerrar()
