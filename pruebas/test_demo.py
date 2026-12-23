import json
import sys
from pathlib import Path

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "web" / "demo"))
import puente  # noqa: E402


def test_la_demostracion_usa_las_mismas_reglas() -> None:
    pedir = puente.crear((RAIZ / "taller" / "esquema.sql").read_text(encoding="utf-8"))

    def p(que: str, *datos: object) -> object:
        r = json.loads(pedir(que, json.dumps(datos)))
        return r["error"] if "error" in r else r["bien"]

    bomba = p("alta_pieza", "bomba", "Bomba", 100)
    p("recibir", bomba, 1, "F-1")
    ordenes = [p("crear_orden", n, "Lavadora", "No desagua") for n in ("Marta", "Luis")]
    for o in ordenes:
        p("presupuestar", o["id"], [{"pieza_id": bomba, "cantidad": 1}])
    assert [p("responder", o["id"], o["llave"], 1, 100, True)["estado"] for o in ordenes] == ["por reparar", "esperando"]
    assert p("responder", 2, ordenes[0]["llave"], 1, 100, True) == "No existe esa orden."
    assert p("recibir", bomba, 1, "F-2") == {"repetida": False, "surtidas": [2]}
    assert p("recibir", bomba, 1, "f-2") == {"repetida": True, "surtidas": []}
    assert p("empezar", 1) is None
    assert p("terminar", 2) == "La orden está por reparar."
    assert p("ver_orden", 1)["historia"][-1]["que"] == "empezó"
