import json
import logging
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from taller import servicio as sv
from taller.api import crear_app
from taller.bd import Mysql


@pytest.fixture
def llave(bd: Mysql) -> str:
    with bd.transaccion() as s:
        return sv.alta_persona(s, "Ana")


@pytest.fixture
def web(bd: Mysql, llave: str) -> TestClient:
    return TestClient(crear_app(bd), headers={"Authorization": f"Bearer {llave}"}, raise_server_exceptions=False)


def orden(web: Any) -> dict[str, Any]:
    o = web.post("/api/ordenes", json={"cliente": "Luis", "equipo": "Lavadora", "falla": "No centrifuga"}).json()
    p = web.post("/api/piezas", json={"clave": f"b{o['id']}", "nombre": "Banda", "precio": 100_00}).json()["id"]
    web.post(f"/api/piezas/{p}/entradas", json={"cantidad": 1, "remision": "F-1"})
    v = web.post(f"/api/ordenes/{o['id']}/presupuestos", json={"renglones": [{"pieza_id": p, "cantidad": 1}, {"descripcion": "Mano de obra", "cantidad": 1, "precio": 200_00}]})
    assert v.json() == {"version": 1, "total": 300_00}
    return o


def test_recorrido_completo(web: TestClient) -> None:
    o = orden(web)
    cliente = {"Authorization": f"Bearer {o['llave']}"}
    assert web.get(f"/api/cliente/{o['id']}", headers=cliente).json()["propuesta"]["total"] == 300_00
    assert web.post(f"/api/cliente/{o['id']}", headers=cliente, json={"version": 1, "total": 300_00, "acepta": True}).json()["estado"] == "por reparar"
    for paso in ("empezar", "terminar"):
        assert web.post(f"/api/ordenes/{o['id']}/{paso}").status_code == 200
    assert web.post(f"/api/ordenes/{o['id']}/entregar").json() == {"cobrar": 300_00}
    t = web.get("/api/tablero").json()
    assert (t["yo"], t["ordenes"], t["piezas"][0]["existencia"]) == ("Ana", [], 0)
    assert web.get(f"/api/ordenes/{o['id']}").json()["historia"][-1]["quien"] == "Ana"


def test_quien_puede_que(web: TestClient) -> None:
    o = orden(web)
    rutas = [("GET", "/api/tablero"), ("POST", "/api/ordenes"), ("POST", "/api/piezas"), ("POST", "/api/piezas/1/entradas"), ("GET", f"/api/ordenes/{o['id']}"),
             ("POST", f"/api/ordenes/{o['id']}/presupuestos"), ("POST", f"/api/ordenes/{o['id']}/cancelar"), ("GET", f"/api/cliente/{o['id']}"), ("POST", f"/api/cliente/{o['id']}")]
    for metodo, ruta in rutas:
        assert web.request(metodo, ruta, headers={"Authorization": ""}).status_code == 401, ruta
    for metodo, ruta in rutas[:7]:
        # La llave del cliente no abre el taller.
        assert web.request(metodo, ruta, headers={"Authorization": f"Bearer {o['llave']}"}).status_code == 401, ruta
    # Y la del taller no contesta por el cliente.
    assert web.get(f"/api/cliente/{o['id']}").status_code == 404
    assert web.post(f"/api/cliente/{o['id']}", json={"version": 1, "total": 300_00, "acepta": True}).status_code == 404


@pytest.mark.parametrize(("ruta", "cuerpo", "codigo"), [
    ("/api/ordenes", {"cliente": "", "equipo": "x", "falla": "x"}, 422), ("/api/ordenes", {"cliente": "x", "equipo": "x", "falla": "x", "estado": "entregada"}, 422),
    ("/api/piezas", {"clave": "z", "nombre": "x", "precio": -1}, 422), ("/api/piezas", {"clave": "z", "nombre": "x", "precio": "100"}, 422), ("/api/piezas", {"clave": "z", "nombre": "x", "precio": 1.5}, 422),
    ("/api/piezas/1/entradas", {"cantidad": 0, "remision": "x"}, 422), ("/api/piezas/99/entradas", {"cantidad": 1, "remision": "x"}, 404), ("/api/ordenes/1/volar", {}, 404),
    ("/api/ordenes/99/empezar", {}, 404), ("/api/ordenes/1/empezar", {}, 409), ("/api/ordenes/1/presupuestos", {"renglones": [{"pieza_id": 99, "cantidad": 1}]}, 404),
])
def test_lo_que_no_se_acepta(web: TestClient, ruta: str, cuerpo: dict[str, Any], codigo: int) -> None:
    orden(web)
    r = web.post(ruta, json=cuerpo)
    assert r.status_code == codigo, r.text


def test_tamano_y_cabeceras(web: TestClient) -> None:
    assert web.post("/api/ordenes", content=b"x" * 70_000).status_code == 413
    assert web.post("/api/ordenes", content=iter([b"x" * 10])).status_code == 413
    h = web.get("/api/tablero").headers
    assert (h["cache-control"], h["x-content-type-options"], h["referrer-policy"]) == ("no-store", "nosniff", "no-referrer")
    assert "default-src 'self'" in h["content-security-policy"]
    assert web.get("/openapi.json").status_code == 404


def test_un_error_interno_no_cuenta_nada(web: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    def falla(*_: Any) -> None:
        raise RuntimeError("secreto-interno")
    monkeypatch.setattr(sv, "tablero", falla)
    with caplog.at_level(logging.CRITICAL):
        r = web.get("/api/tablero")
    assert r.status_code == 500 and "secreto" not in r.text


def test_mil_ordenes_no_mezclan_llaves(web: TestClient, bd: Mysql) -> None:
    a, b = orden(web), orden(web)
    assert web.get(f"/api/cliente/{a['id']}", headers={"Authorization": f"Bearer {b['llave']}"}).status_code == 404
    with bd.transaccion() as s:
        assert a["llave"] not in json.dumps(s.filas("SELECT * FROM ordenes"))


def test_se_mata_el_servidor_y_lo_confirmado_sigue(url: str, bd: Mysql, llave: str, tmp_path: Path) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    dicho = (tmp_path / "servidor.txt").open("wb")

    def encender() -> subprocess.Popen[bytes]:
        p = subprocess.Popen([sys.executable, "-m", "taller", "servir", str(puerto)], cwd=Path(__file__).parent.parent, env=os.environ | {"TALLER_BD": url}, stdout=dicho, stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                httpx.get(f"http://127.0.0.1:{puerto}/api/tablero")
                return p
            except httpx.TransportError:
                time.sleep(0.1)
        raise AssertionError("no arrancó")

    confirmadas: list[int] = []
    for vuelta in range(3):
        p = encender()
        with httpx.Client(base_url=f"http://127.0.0.1:{puerto}", headers={"Authorization": f"Bearer {llave}"}) as c:
            fin = time.monotonic() + 0.8
            if vuelta == 0:
                assert c.post("/api/piezas", json={"clave": "b", "nombre": "Banda", "precio": 1}).status_code == 201
            while time.monotonic() < fin:
                r = c.post("/api/piezas/1/entradas", json={"cantidad": 1, "remision": f"{vuelta}-{len(confirmadas)}"})
                assert r.status_code == 200
                confirmadas.append(1)
        p.kill()
        p.wait()
    with bd.transaccion() as s:
        assert s.filas("SELECT existencia FROM piezas")[0]["existencia"] == len(confirmadas) > 30
    dicho.close()
    assert llave not in (tmp_path / "servidor.txt").read_text(errors="replace")
