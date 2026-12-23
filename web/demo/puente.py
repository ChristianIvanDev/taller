"""Corre servicio.py dentro del navegador, sobre SQLite. Las reglas son las mismas; aquí solo hay una persona a la vez, así que no hay candados."""

import json
import re
import sqlite3
from typing import Any

from taller import servicio


class Sqlite:
    def __init__(self, esquema: str):
        self._c = sqlite3.connect(":memory:", isolation_level=None)
        self._c.row_factory = sqlite3.Row
        self._c.execute("PRAGMA foreign_keys = ON")
        esquema = re.sub(r"CREATE TRIGGER .*;\n", "", esquema).replace("INT AUTO_INCREMENT PRIMARY KEY", "INTEGER PRIMARY KEY").replace(" ENGINE=InnoDB", "")
        self._c.executescript(esquema)

    def filas(self, sql: str, *datos: Any) -> list[dict[str, Any]]:
        return [dict(f) for f in self._c.execute(sql.replace("%s", "?").replace(" FOR UPDATE", ""), datos)]

    def hacer(self, sql: str, *datos: Any) -> int:
        return self._c.execute(sql.replace("%s", "?"), datos).lastrowid or 0

    def __enter__(self) -> "Sqlite":
        self._c.execute("BEGIN")
        return self

    def __exit__(self, error: Any, *_: Any) -> None:
        self._c.execute("ROLLBACK" if error else "COMMIT")


DE_CLIENTE = {"ver_cliente", "responder"}
DEL_TALLER = {"tablero", "ver_orden"}
CON_NOMBRE = {"alta_pieza", "recibir", "crear_orden", "presupuestar", "empezar", "terminar", "entregar", "cancelar"}


def crear(esquema: str) -> Any:
    bd = Sqlite(esquema)

    def pedir(que: str, datos: str) -> str:
        try:
            with bd as s:
                if que in CON_NOMBRE:
                    r = getattr(servicio, que)(s, "Ana", *json.loads(datos))
                elif que in DE_CLIENTE | DEL_TALLER:
                    r = getattr(servicio, que)(s, *json.loads(datos))
                else:
                    raise ValueError(que)
            return json.dumps({"bien": r})
        except servicio.Problema as e:
            return json.dumps({"error": str(e)})

    return pedir
