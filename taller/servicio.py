"""Lo que se puede hacer en el taller. Cada función corre completa dentro de una transacción (ver bd.py)."""

import hashlib
import hmac
import re
import secrets
import time
from typing import Any, Protocol

TOPE = 100_000_000_00  # centavos


class Problema(Exception):
    codigo = 422


class NoExiste(Problema):
    codigo = 404


class Choca(Problema):
    """Lo que se pide ya no corresponde con cómo está la orden."""

    codigo = 409


class Bd(Protocol):
    def filas(self, sql: str, *datos: Any) -> list[dict[str, Any]]: ...
    def hacer(self, sql: str, *datos: Any) -> int: ...


def huella(llave: str) -> str:
    return hashlib.sha256(llave.encode()).hexdigest()


def ahora() -> int:
    return time.time_ns() // 1_000_000


def _uno(filas: list[dict[str, Any]], que: str) -> dict[str, Any]:
    if not filas:
        raise NoExiste(f"No existe {que}.")
    return filas[0]


def _texto(x: str, campo: str, tope: int) -> str:
    x = x.strip()
    if not 1 <= len(x) <= tope:
        raise Problema(f"{campo}: de 1 a {tope} caracteres.")
    return x


def _entre(x: int, campo: str, menor: int, mayor: int) -> int:
    if not menor <= x <= mayor:
        raise Problema(f"{campo}: de {menor} a {mayor}.")
    return x


def _orden(bd: Bd, orden_id: int) -> dict[str, Any]:
    """Un solo candado para todo lo que cambia. Va antes de leer: lo que se lee después ya no puede moverse."""
    bd.filas("SELECT id FROM candado WHERE id = 1 FOR UPDATE")
    return _uno(bd.filas("SELECT * FROM ordenes WHERE id = %s", orden_id), "esa orden")


def _anotar(bd: Bd, quien: str, que: str, orden: int | None = None, pieza: int | None = None, cantidad: int | None = None, version: int | None = None) -> None:
    bd.hacer("INSERT INTO bitacora (cuando, quien, que, orden_id, pieza_id, cantidad, version) VALUES (%s, %s, %s, %s, %s, %s, %s)", ahora(), quien, que, orden, pieza, cantidad, version)


def _estado(bd: Bd, orden: dict[str, Any], estado: str, espera: int | None = None) -> None:
    bd.hacer("UPDATE ordenes SET estado = %s, espera_desde = %s WHERE id = %s", estado, espera, orden["id"])


# ---- Piezas


def alta_pieza(bd: Bd, quien: str, clave: str, nombre: str, precio: int) -> int:
    clave = _texto(clave, "Clave", 40).upper()
    bd.filas("SELECT id FROM candado WHERE id = 1 FOR UPDATE")
    if bd.filas("SELECT id FROM piezas WHERE clave = %s", clave):
        raise Choca(f"Ya hay una pieza con la clave {clave}.")
    return bd.hacer("INSERT INTO piezas (clave, nombre, precio) VALUES (%s, %s, %s)", clave, _texto(nombre, "Nombre", 120), _entre(precio, "Precio", 0, TOPE))


def recibir(bd: Bd, quien: str, pieza_id: int, cantidad: int, remision: str) -> dict[str, Any]:
    """Llegó mercancía. La misma remisión capturada dos veces cuenta una."""
    remision = _texto(remision, "Remisión", 40).upper()
    _entre(cantidad, "Cantidad", 1, 100_000)
    bd.filas("SELECT id FROM candado WHERE id = 1 FOR UPDATE")
    _uno(bd.filas("SELECT id FROM piezas WHERE id = %s", pieza_id), "esa pieza")
    antes = bd.filas("SELECT cantidad FROM recepciones WHERE remision = %s AND pieza_id = %s", remision, pieza_id)
    if antes:
        if antes[0]["cantidad"] != cantidad:
            raise Choca(f"Esa remisión ya se capturó con {antes[0]['cantidad']}.")
        return {"repetida": True, "surtidas": []}
    bd.hacer("INSERT INTO recepciones (remision, pieza_id, cantidad) VALUES (%s, %s, %s)", remision, pieza_id, cantidad)
    bd.hacer("UPDATE piezas SET existencia = existencia + %s WHERE id = %s", cantidad, pieza_id)
    _anotar(bd, quien, "llegó", pieza=pieza_id, cantidad=cantidad)
    return {"repetida": False, "surtidas": _surtir(bd, quien)}


def _necesita(bd: Bd, orden: dict[str, Any]) -> dict[int, int]:
    """Piezas de la versión autorizada, menos las que la orden ya tiene apartadas."""
    falta = {f["pieza_id"]: int(f["n"]) for f in bd.filas(
        "SELECT pieza_id, SUM(cantidad) AS n FROM renglones WHERE orden_id = %s AND version = %s AND pieza_id IS NOT NULL GROUP BY pieza_id", orden["id"], orden["autorizada"])}
    for a in bd.filas("SELECT pieza_id, cantidad FROM apartados WHERE orden_id = %s", orden["id"]):
        falta[a["pieza_id"]] = falta.get(a["pieza_id"], 0) - a["cantidad"]
    return {p: n for p, n in sorted(falta.items()) if n}


def _mover(bd: Bd, quien: str, orden_id: int, pieza_id: int, n: int) -> None:
    """Aparta (n > 0) o regresa (n < 0) piezas para una orden."""
    bd.hacer("UPDATE piezas SET apartadas = apartadas + %s WHERE id = %s", n, pieza_id)
    tiene = bd.filas("SELECT cantidad FROM apartados WHERE orden_id = %s AND pieza_id = %s", orden_id, pieza_id)
    queda = (tiene[0]["cantidad"] if tiene else 0) + n
    if not tiene:
        bd.hacer("INSERT INTO apartados (orden_id, pieza_id, cantidad) VALUES (%s, %s, %s)", orden_id, pieza_id, queda)
    elif queda:
        bd.hacer("UPDATE apartados SET cantidad = %s WHERE orden_id = %s AND pieza_id = %s", queda, orden_id, pieza_id)
    else:
        bd.hacer("DELETE FROM apartados WHERE orden_id = %s AND pieza_id = %s", orden_id, pieza_id)
    _anotar(bd, quien, "apartó" if n > 0 else "regresó", orden_id, pieza_id, abs(n))


def _surtir(bd: Bd, quien: str) -> list[int]:
    """
    Reparte lo que hay entre las órdenes que esperan, primero la que lleva más tiempo.
    Una orden recibe todo lo que le falta o nada: dos órdenes a medias, cada una con la pieza de la otra, no avanzan nunca.
    """
    esperan = bd.filas("SELECT * FROM ordenes WHERE estado = 'esperando' ORDER BY espera_desde, id")
    if not esperan:
        return []
    # Todo de una vez, y no por orden: el candado está puesto y con cientos en espera se notaba.
    falta: dict[int, dict[int, int]] = {o["id"]: {} for o in esperan}
    for r in bd.filas("SELECT r.orden_id, r.pieza_id, SUM(r.cantidad) AS n FROM ordenes o JOIN renglones r ON r.orden_id = o.id AND r.version = o.autorizada "
                      "WHERE o.estado = 'esperando' AND r.pieza_id IS NOT NULL GROUP BY r.orden_id, r.pieza_id"):
        falta[r["orden_id"]][r["pieza_id"]] = int(r["n"])
    for a in bd.filas("SELECT a.orden_id, a.pieza_id, a.cantidad FROM apartados a JOIN ordenes o ON o.id = a.orden_id WHERE o.estado = 'esperando'"):
        falta[a["orden_id"]][a["pieza_id"]] -= a["cantidad"]
    libres = {p["id"]: p["existencia"] - p["apartadas"] for p in bd.filas("SELECT id, existencia, apartadas FROM piezas")}
    surtidas = []
    for orden in esperan:
        suyas = {p: n for p, n in sorted(falta[orden["id"]].items()) if n}
        if all(n <= libres[p] for p, n in suyas.items()):
            for p, n in suyas.items():
                _mover(bd, quien, orden["id"], p, n)
                libres[p] -= n
            _estado(bd, orden, "por reparar")
            surtidas.append(orden["id"])
    return surtidas


# ---- Órdenes


def crear_orden(bd: Bd, quien: str, cliente: str, equipo: str, falla: str) -> dict[str, Any]:
    llave = secrets.token_urlsafe(24)
    orden = bd.hacer("INSERT INTO ordenes (cliente, equipo, falla, estado, huella, creada) VALUES (%s, %s, %s, 'recibida', %s, %s)",
                     _texto(cliente, "Cliente", 80), _texto(equipo, "Equipo", 120), _texto(falla, "Falla", 500), huella(llave), ahora())
    _anotar(bd, quien, "recibió", orden)
    return {"id": orden, "llave": llave}


def presupuestar(bd: Bd, quien: str, orden_id: int, renglones: list[dict[str, Any]]) -> dict[str, Any]:
    """Un presupuesto nuevo no toca lo que el cliente ya autorizó: es una propuesta hasta que conteste."""
    orden = _orden(bd, orden_id)
    if orden["estado"] in ("terminada", "entregada", "cancelada"):
        raise Choca(f"La orden está {orden['estado']}.")
    if not 1 <= len(renglones) <= 40:
        raise Problema("Un presupuesto lleva de 1 a 40 renglones.")
    listos = []
    for r in renglones:
        cantidad = _entre(r["cantidad"], "Cantidad", 1, 1_000)
        if r.get("pieza_id") is not None:
            # El precio y el nombre se copian: si mañana cambian, el presupuesto enviado no.
            p = _uno(bd.filas("SELECT id, nombre, precio FROM piezas WHERE id = %s", r["pieza_id"]), "esa pieza")
            listos.append((p["id"], p["nombre"], cantidad, p["precio"]))
        else:
            listos.append((None, _texto(r.get("descripcion") or "", "Descripción", 120), cantidad, _entre(r.get("precio") or 0, "Precio", 0, TOPE)))
    total = sum(c * p for _, _, c, p in listos)
    _entre(total, "Total", 1, TOPE)
    version = int(bd.filas("SELECT COALESCE(MAX(version), 0) + 1 AS v FROM presupuestos WHERE orden_id = %s", orden_id)[0]["v"])
    if orden["propuesta"] is not None:
        bd.hacer("UPDATE presupuestos SET respuesta = 'reemplazado' WHERE orden_id = %s AND version = %s", orden_id, orden["propuesta"])
    bd.hacer("INSERT INTO presupuestos (orden_id, version, total) VALUES (%s, %s, %s)", orden_id, version, total)
    for pieza, descripcion, cantidad, precio in listos:
        bd.hacer("INSERT INTO renglones (orden_id, version, pieza_id, descripcion, cantidad, precio) VALUES (%s, %s, %s, %s, %s, %s)", orden_id, version, pieza, descripcion, cantidad, precio)
    bd.hacer("UPDATE ordenes SET propuesta = %s WHERE id = %s", version, orden_id)
    _anotar(bd, quien, "presupuestó", orden_id, version=version)
    return {"version": version, "total": total}


def responder(bd: Bd, orden_id: int, llave: str, version: int, total: int, acepta: bool) -> dict[str, Any]:
    """El cliente contesta desde su enlace. Acepta exactamente lo que vio, o nada."""
    orden = _orden(bd, orden_id)
    if not hmac.compare_digest(orden["huella"], huella(llave)):
        raise NoExiste("No existe esa orden.")
    p = _uno(bd.filas("SELECT * FROM presupuestos WHERE orden_id = %s AND version = %s", orden_id, version), "ese presupuesto")
    quiere = "aceptado" if acepta else "rechazado"
    if p["respuesta"] == quiere:
        return {"estado": orden["estado"], "repetida": True}
    if orden["propuesta"] != version or p["total"] != total:
        raise Choca("El presupuesto cambió. Revísalo de nuevo antes de contestar.")
    bd.hacer("UPDATE presupuestos SET respuesta = %s WHERE orden_id = %s AND version = %s", quiere, orden_id, version)
    _anotar(bd, "cliente", "aceptó" if acepta else "rechazó", orden_id, version=version)
    if not acepta:
        # Si ya había algo autorizado, la reparación sigue con eso.
        bd.hacer("UPDATE ordenes SET propuesta = NULL WHERE id = %s", orden_id)
        return {"estado": orden["estado"], "repetida": False}
    bd.hacer("UPDATE ordenes SET propuesta = NULL, autorizada = %s WHERE id = %s", version, orden_id)
    orden["autorizada"] = version
    falta = _necesita(bd, orden)
    for pieza, n in falta.items():
        if n < 0:
            _mover(bd, "sistema", orden_id, pieza, n)
    if any(n > 0 for n in falta.values()) or orden["estado"] != "en reparación":
        # Se forma. Quien ya esperaba conserva su lugar.
        _estado(bd, orden, "esperando", orden["espera_desde"] or ahora())
    _surtir(bd, "sistema")
    return {"estado": _orden(bd, orden_id)["estado"], "repetida": False}


def empezar(bd: Bd, quien: str, orden_id: int) -> None:
    orden = _orden(bd, orden_id)
    if orden["estado"] != "por reparar":
        raise Choca("Todavía no tiene todo para repararse." if orden["estado"] in ("recibida", "esperando") else f"La orden está {orden['estado']}.")
    _estado(bd, orden, "en reparación")
    _anotar(bd, quien, "empezó", orden_id)


def terminar(bd: Bd, quien: str, orden_id: int) -> None:
    orden = _orden(bd, orden_id)
    if orden["estado"] != "en reparación":
        raise Choca(f"La orden está {orden['estado']}.")
    if orden["propuesta"] is not None:
        raise Choca("El cliente no ha contestado el último presupuesto.")
    for a in bd.filas("SELECT pieza_id, cantidad FROM apartados WHERE orden_id = %s", orden_id):
        bd.hacer("UPDATE piezas SET existencia = existencia - %s, apartadas = apartadas - %s WHERE id = %s", a["cantidad"], a["cantidad"], a["pieza_id"])
        _anotar(bd, quien, "usó", orden_id, a["pieza_id"], a["cantidad"])
    bd.hacer("DELETE FROM apartados WHERE orden_id = %s", orden_id)
    _estado(bd, orden, "terminada")
    _anotar(bd, quien, "terminó", orden_id)


def entregar(bd: Bd, quien: str, orden_id: int) -> dict[str, Any]:
    """Se cobra lo que el cliente autorizó. No hay dónde escribir otra cantidad."""
    orden = _orden(bd, orden_id)
    if orden["estado"] != "terminada":
        raise Choca(f"La orden está {orden['estado']}.")
    _estado(bd, orden, "entregada")
    _anotar(bd, quien, "entregó", orden_id, version=orden["autorizada"])
    return {"cobrar": bd.filas("SELECT total FROM presupuestos WHERE orden_id = %s AND version = %s", orden_id, orden["autorizada"])[0]["total"]}


def cancelar(bd: Bd, quien: str, orden_id: int) -> list[int]:
    orden = _orden(bd, orden_id)
    if orden["estado"] in ("terminada", "entregada", "cancelada"):
        raise Choca(f"La orden está {orden['estado']}.")
    for a in bd.filas("SELECT pieza_id, cantidad FROM apartados WHERE orden_id = %s", orden_id):
        _mover(bd, quien, orden_id, a["pieza_id"], -a["cantidad"])
    bd.hacer("UPDATE ordenes SET propuesta = NULL WHERE id = %s", orden_id)
    _estado(bd, orden, "cancelada")
    _anotar(bd, quien, "canceló", orden_id)
    return _surtir(bd, quien)


# ---- Para mirar


def _presupuesto(bd: Bd, orden_id: int, version: int | None) -> dict[str, Any] | None:
    if version is None:
        return None
    p = bd.filas("SELECT version, total FROM presupuestos WHERE orden_id = %s AND version = %s", orden_id, version)[0]
    return p | {"renglones": bd.filas("SELECT pieza_id, descripcion, cantidad, precio FROM renglones WHERE orden_id = %s AND version = %s ORDER BY id", orden_id, version)}


def tablero(bd: Bd) -> dict[str, Any]:
    return {
        "ordenes": bd.filas("SELECT o.id, o.cliente, o.equipo, o.falla, o.estado, o.propuesta, o.autorizada, o.espera_desde, p.total FROM ordenes o "
                            "LEFT JOIN presupuestos p ON p.orden_id = o.id AND p.version = o.autorizada WHERE o.estado NOT IN ('entregada', 'cancelada') ORDER BY o.id DESC LIMIT 200"),
        "piezas": bd.filas("SELECT id, clave, nombre, precio, existencia, apartadas FROM piezas ORDER BY nombre LIMIT 1000"),
    }


def _falta(bd: Bd, orden: dict[str, Any]) -> list[dict[str, Any]]:
    necesita = _necesita(bd, orden)
    return [{"pieza_id": p["id"], "pieza": p["nombre"], "faltan": necesita[p["id"]] - (p["existencia"] - p["apartadas"])}
            for p in bd.filas("SELECT id, nombre, existencia, apartadas FROM piezas ORDER BY id") if necesita.get(p["id"], 0) > p["existencia"] - p["apartadas"]]


def ver_orden(bd: Bd, orden_id: int) -> dict[str, Any]:
    o = _uno(bd.filas("SELECT id, cliente, equipo, falla, estado, propuesta, autorizada, espera_desde FROM ordenes WHERE id = %s", orden_id), "esa orden")
    return o | {
        "propuesta": _presupuesto(bd, orden_id, o["propuesta"]),
        "autorizada": _presupuesto(bd, orden_id, o["autorizada"]),
        "falta": _falta(bd, o) if o["estado"] == "esperando" else [],
        "historia": bd.filas("SELECT b.cuando, b.quien, b.que, b.cantidad, b.version, p.nombre AS pieza FROM bitacora b LEFT JOIN piezas p ON p.id = b.pieza_id WHERE b.orden_id = %s ORDER BY b.id", orden_id),
    }


def ver_cliente(bd: Bd, orden_id: int, llave: str) -> dict[str, Any]:
    """Lo que ve el cliente: su equipo y sus presupuestos. Nada de otras órdenes, de existencias ni de quién trabaja aquí."""
    o = bd.filas("SELECT id, equipo, falla, estado, propuesta, autorizada, huella FROM ordenes WHERE id = %s", orden_id)
    if not o or not hmac.compare_digest(o[0]["huella"], huella(llave)):
        raise NoExiste("No existe esa orden.")
    de = lambda v: (p := _presupuesto(bd, orden_id, v)) and p | {"renglones": [{k: r[k] for k in ("descripcion", "cantidad", "precio")} for r in p["renglones"]]}
    return {k: o[0][k] for k in ("id", "equipo", "falla", "estado")} | {"propuesta": de(o[0]["propuesta"]), "autorizada": de(o[0]["autorizada"])}


def alta_persona(bd: Bd, nombre: str) -> str:
    nombre = _texto(nombre, "Nombre", 40)
    if nombre in ("cliente", "sistema") or not re.fullmatch(r"[\w .'-]+", nombre):
        raise Problema("Ese nombre no se puede usar.")
    llave = secrets.token_urlsafe(32)
    bd.hacer("INSERT INTO personas (nombre, huella) VALUES (%s, %s)", nombre, huella(llave))
    return llave


def quien_es(bd: Bd, llave: str) -> str | None:
    p = bd.filas("SELECT nombre FROM personas WHERE huella = %s", huella(llave))
    return p[0]["nombre"] if p else None
