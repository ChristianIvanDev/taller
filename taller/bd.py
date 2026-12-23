"""Conexiones a MySQL. Cada petición es una transacción: entra completa o no entra."""

import os
import queue
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import pymysql

ESQUEMA = Path(__file__).with_name("esquema.sql")


class Sesion:
    def __init__(self, conexion: Any):
        self._c = conexion

    def filas(self, sql: str, *datos: Any) -> list[dict[str, Any]]:
        with self._c.cursor() as c:
            c.execute(sql, datos)
            return list(c.fetchall())

    def hacer(self, sql: str, *datos: Any) -> int:
        with self._c.cursor() as c:
            c.execute(sql, datos)
            return int(c.lastrowid or 0)


class Mysql:
    def __init__(self, url: str | None = None, conexiones: int = 8):
        u = urlparse(url or os.environ["TALLER_BD"])
        self._datos: dict[str, Any] = dict(
            host=u.hostname, port=u.port or 3306, user=unquote(u.username or ""), password=unquote(u.password or ""), database=u.path.strip("/"),
            charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor, autocommit=False, connect_timeout=5, read_timeout=20, write_timeout=20,
            # Lo que se lee después de esperar el candado debe ser lo último guardado, no una foto anterior.
            init_command="SET SESSION transaction_isolation = 'READ-COMMITTED', innodb_lock_wait_timeout = 10",
        )
        self._libres: queue.LifoQueue[Any] = queue.LifoQueue()
        for _ in range(conexiones):
            self._libres.put(None)

    def _viva(self, c: Any) -> Any:
        """MySQL cierra las conexiones que nadie usa, y también las pierde si se reinicia."""
        if c is not None:
            try:
                c.ping()
                return c
            except pymysql.Error:
                pass
        return pymysql.connect(**self._datos)

    @contextmanager
    def transaccion(self) -> Iterator[Sesion]:
        c = self._libres.get(timeout=15)
        try:
            c = self._viva(c)
            c.begin()
            yield Sesion(c)
            c.commit()
        except BaseException:
            if c is not None:
                try:
                    c.rollback()
                except pymysql.Error:
                    pass  # Se perdió la conexión: MySQL ya deshizo todo y la siguiente petición abre otra.
            raise
        finally:
            self._libres.put(c)

    def cerrar(self) -> None:
        while not self._libres.empty():
            if (c := self._libres.get()) is not None:
                c.close()

    def crear(self) -> None:
        """Crea las tablas en una base vacía."""
        with self.transaccion() as s:
            if s.filas("SHOW TABLES LIKE 'candado'"):
                return
            for orden in ESQUEMA.read_text(encoding="utf-8").split(";\n"):
                if orden.strip():
                    s.hacer(orden)
