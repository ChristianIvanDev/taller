import random
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pymysql
import pytest

from taller import servicio as sv
from taller.bd import Mysql


class T:
    """Atajos: cada llamada es su propia transacción, como en una petición."""

    def __init__(self, bd: Mysql):
        self.bd = bd
        self.llaves: dict[int, str] = {}
        self.remision = 0

    def __getattr__(self, nombre: str) -> Any:
        def llamar(*args: Any) -> Any:
            with self.bd.transaccion() as s:
                f = getattr(sv, nombre)
                return f(s, *args) if nombre.startswith("ver") or nombre in ("tablero", "responder") else f(s, "Ana", *args)
        return llamar

    def sql(self, q: str, *d: Any) -> list[dict[str, Any]]:
        with self.bd.transaccion() as s:
            return s.filas(q, *d)

    def pieza(self, clave: str, hay: int = 0, precio: int = 100_00) -> int:
        p = self.alta_pieza(clave, f"Pieza {clave}", precio)
        if hay:
            self.llega(p, hay)
        return p

    def llega(self, pieza: int, n: int) -> list[int]:
        self.remision += 1
        return self.recibir(pieza, n, f"R-{self.remision}")["surtidas"]

    def orden(self, *piezas: tuple[int, int], mano: int = 200_00) -> int:
        o = self.crear_orden("Luis", "Lavadora", "No centrifuga")
        self.llaves[o["id"]] = o["llave"]
        self.presupuestar(o["id"], self.renglones(piezas, mano))
        return o["id"]

    @staticmethod
    def renglones(piezas: Any, mano: int = 200_00) -> list[dict[str, Any]]:
        return [{"descripcion": "Mano de obra", "cantidad": 1, "precio": mano}] + [{"pieza_id": p, "cantidad": n} for p, n in piezas]

    def contesta(self, orden: int, acepta: bool = True) -> str:
        p = self.ver_cliente(orden, self.llaves[orden])["propuesta"]
        return self.responder(orden, self.llaves[orden], p["version"], p["total"], acepta)["estado"]

    def autorizada(self, *piezas: tuple[int, int]) -> int:
        o = self.orden(*piezas)
        self.contesta(o)
        return o

    def estado(self, o: int) -> str:
        return self.ver_orden(o)["estado"]

    def stock(self, p: int) -> tuple[int, int]:
        f = self.sql("SELECT existencia, apartadas FROM piezas WHERE id = %s", p)[0]
        return f["existencia"], f["apartadas"]

    def cuadra(self) -> None:
        """Lo que dicen las piezas, los apartados y la bitácora debe ser lo mismo, contado por separado."""
        assert self.sql("SELECT p.id FROM piezas p WHERE p.apartadas <> (SELECT COALESCE(SUM(cantidad), 0) FROM apartados a WHERE a.pieza_id = p.id)") == []
        assert self.sql("SELECT p.id FROM piezas p WHERE p.existencia <> (SELECT COALESCE(SUM(CASE que WHEN 'llegó' THEN cantidad WHEN 'usó' THEN -cantidad ELSE 0 END), 0) FROM bitacora b WHERE b.pieza_id = p.id)") == []
        assert self.sql("SELECT p.id FROM piezas p WHERE p.apartadas <> (SELECT COALESCE(SUM(CASE que WHEN 'apartó' THEN cantidad WHEN 'llegó' THEN 0 ELSE -cantidad END), 0) FROM bitacora b WHERE b.pieza_id = p.id)") == []
        # Quien puede reparar tiene apartado exactamente lo que se autorizó.
        for o in self.sql("SELECT id, autorizada FROM ordenes WHERE estado IN ('por reparar', 'en reparación')"):
            pide = self.sql("SELECT pieza_id, SUM(cantidad) AS n FROM renglones WHERE orden_id = %s AND version = %s AND pieza_id IS NOT NULL GROUP BY pieza_id ORDER BY pieza_id", o["id"], o["autorizada"])
            tiene = self.sql("SELECT pieza_id, cantidad FROM apartados WHERE orden_id = %s ORDER BY pieza_id", o["id"])
            assert [(f["pieza_id"], int(f["n"])) for f in pide] == [(f["pieza_id"], f["cantidad"]) for f in tiene]


@pytest.fixture
def t(bd: Mysql) -> T:
    return T(bd)


def test_de_principio_a_fin(t: T) -> None:
    banda = t.pieza("banda", 3)
    o = t.orden((banda, 2))
    assert t.stock(banda) == (3, 0), "sin autorizar no se aparta nada"
    assert t.contesta(o) == "por reparar"
    assert t.stock(banda) == (3, 2)
    t.empezar(o)
    t.terminar(o)
    assert t.stock(banda) == (1, 0)
    assert t.entregar(o) == {"cobrar": 400_00}
    assert [h["que"] for h in t.ver_orden(o)["historia"]] == ["recibió", "presupuestó", "aceptó", "apartó", "empezó", "usó", "terminó", "entregó"]
    t.cuadra()


def test_la_ultima_pieza_no_se_promete_dos_veces(t: T) -> None:
    p = t.pieza("bomba", 1)
    a, b, c = (t.autorizada((p, 1)) for _ in range(3))
    assert [t.estado(x) for x in (a, b, c)] == ["por reparar", "esperando", "esperando"]
    assert t.ver_orden(b)["falta"] == [{"pieza_id": p, "pieza": "Pieza bomba", "faltan": 1}]
    assert t.llega(p, 1) == [b], "llega una: le toca a quien lleva más tiempo"
    assert t.cancelar(a) == [c], "se cancela una: su pieza pasa a la siguiente"
    t.cuadra()


def test_dos_ordenes_no_se_estorban_con_media_pieza_cada_una(t: T) -> None:
    x, y = t.pieza("x", 1), t.pieza("y")
    a = t.autorizada((x, 1), (y, 1))
    assert t.stock(x) == (1, 0), "sin la otra pieza no detiene esta"
    b = t.autorizada((x, 1))
    assert t.estado(b) == "por reparar"
    t.llega(y, 1)
    assert t.estado(a) == "esperando"
    assert t.llega(x, 1) == [a]


def test_un_cambio_no_autorizado_no_se_cobra_ni_detiene(t: T) -> None:
    p, extra = t.pieza("banda", 1), t.pieza("motor", 1, 900_00)
    o = t.autorizada((p, 1))
    t.empezar(o)
    t.presupuestar(o, t.renglones([(p, 1), (extra, 1)]))
    with pytest.raises(sv.Choca, match="no ha contestado"):
        t.terminar(o)
    assert t.contesta(o, acepta=False) == "en reparación"
    assert t.stock(extra) == (1, 0)
    t.terminar(o)
    assert t.entregar(o) == {"cobrar": 300_00}


def test_un_cambio_autorizado_a_media_reparacion(t: T) -> None:
    p, extra = t.pieza("banda", 2), t.pieza("motor")
    o = t.autorizada((p, 2))
    t.empezar(o)
    t.presupuestar(o, t.renglones([(p, 1), (extra, 1)]))
    assert t.contesta(o) == "esperando"
    assert t.stock(p) == (2, 1), "la que ya no se usa queda libre"
    assert t.llega(extra, 1) == [o]
    t.empezar(o)
    t.presupuestar(o, t.renglones([(extra, 1)], mano=350_00))
    assert t.contesta(o) == "en reparación", "si no falta nada, no se detiene"
    t.terminar(o)
    assert t.entregar(o) == {"cobrar": 450_00}, "la versión autorizada, no la primera"
    t.cuadra()


def test_lo_que_se_libera_en_un_cambio_llega_a_quien_espera(t: T) -> None:
    p = t.pieza("banda", 2)
    a = t.autorizada((p, 2))
    b = t.autorizada((p, 1))
    t.presupuestar(a, t.renglones([(p, 1)]))
    t.contesta(a)
    assert (t.estado(a), t.estado(b)) == ("por reparar", "por reparar")
    t.cuadra()


def test_quien_espera_conserva_su_lugar_si_cambia_el_presupuesto(t: T) -> None:
    p = t.pieza("banda")
    a, b = t.autorizada((p, 1)), t.autorizada((p, 1))
    t.presupuestar(a, t.renglones([(p, 1)], mano=100_00))
    t.contesta(a)
    assert t.llega(p, 1) == [a]
    assert t.estado(b) == "esperando"


def test_el_cliente_acepta_exactamente_lo_que_vio(t: T) -> None:
    o = t.orden()
    ll = t.llaves[o]
    t.presupuestar(o, t.renglones([], mano=500_00))
    with pytest.raises(sv.Choca, match="cambió"):
        t.responder(o, ll, 1, 200_00, True)
    with pytest.raises(sv.Choca, match="cambió"):
        t.responder(o, ll, 2, 200_00, True)
    assert t.responder(o, ll, 2, 500_00, True)["repetida"] is False
    assert t.responder(o, ll, 2, 500_00, True)["repetida"] is True, "doble clic"
    with pytest.raises(sv.Choca):
        t.responder(o, ll, 2, 500_00, False)
    with pytest.raises(sv.NoExiste):
        t.responder(o, t.llaves[t.orden()], 2, 500_00, True)
    with pytest.raises(sv.NoExiste):
        t.responder(o, ll, 9, 500_00, True)


def test_el_presupuesto_guarda_el_precio_del_dia(t: T) -> None:
    p = t.pieza("banda", 1)
    o = t.autorizada((p, 1))
    with t.bd.transaccion() as s:
        s.hacer("UPDATE piezas SET precio = 99900, nombre = 'Otra' WHERE id = %s", p)
    t.empezar(o)
    t.terminar(o)
    assert t.entregar(o) == {"cobrar": 300_00}
    assert t.ver_orden(o)["autorizada"]["renglones"][1]["descripcion"] == "Pieza banda"


def test_lo_que_ve_el_cliente(t: T) -> None:
    p = t.pieza("banda", 1)
    o = t.orden((p, 1))
    v = t.ver_cliente(o, t.llaves[o])
    assert set(v) == {"id", "equipo", "falla", "estado", "propuesta", "autorizada"}
    assert set(v["propuesta"]["renglones"][0]) == {"descripcion", "cantidad", "precio"}
    with pytest.raises(sv.NoExiste):
        t.ver_cliente(o, "otra-llave-cualquiera")
    with pytest.raises(sv.NoExiste):
        t.ver_cliente(999, t.llaves[o])


def test_la_misma_remision_cuenta_una_vez(t: T) -> None:
    p, q = t.pieza("banda"), t.pieza("motor")
    assert t.recibir(p, 5, "f-001")["repetida"] is False
    assert t.recibir(p, 5, " F-001 ")["repetida"] is True
    with pytest.raises(sv.Choca, match="con 5"):
        t.recibir(p, 6, "F-001")
    t.recibir(q, 2, "F-001")
    assert (t.stock(p), t.stock(q)) == ((5, 0), (2, 0))


def test_cada_paso_en_su_momento(t: T) -> None:
    p = t.pieza("banda")
    o = t.orden((p, 1))
    for paso in ("empezar", "terminar", "entregar"):
        with pytest.raises(sv.Choca):
            getattr(t, paso)(o)
    t.contesta(o)
    with pytest.raises(sv.Choca, match="todo para repararse"):
        t.empezar(o)
    t.llega(p, 1)
    t.empezar(o)
    with pytest.raises(sv.Choca):
        t.empezar(o)
    t.terminar(o)
    for paso in ("terminar", "cancelar"):
        with pytest.raises(sv.Choca):
            getattr(t, paso)(o)
    with pytest.raises(sv.Choca):
        t.presupuestar(o, t.renglones([]))
    t.entregar(o)
    with pytest.raises(sv.Choca):
        t.entregar(o)
    with pytest.raises(sv.NoExiste):
        t.empezar(999)


def test_solo_mano_de_obra_no_espera_nada(t: T) -> None:
    o = t.orden()
    assert t.contesta(o) == "por reparar"


def test_queda_escrito_que_paso_con_cada_presupuesto(t: T) -> None:
    o = t.orden()
    for acepta in (True, False):
        t.presupuestar(o, t.renglones([]))
        t.contesta(o, acepta)
    assert [f["respuesta"] for f in t.sql("SELECT respuesta FROM presupuestos ORDER BY version")] == ["reemplazado", "aceptado", "rechazado"]
    with pytest.raises(sv.Problema, match="de 1 a 40 renglones"):
        t.presupuestar(o, [])


def test_cancelar_anula_la_propuesta(t: T) -> None:
    o = t.orden()
    t.cancelar(o)
    with pytest.raises(sv.Choca):
        t.responder(o, t.llaves[o], 1, 200_00, True)
    assert t.estado(o) == "cancelada"


@pytest.mark.parametrize("renglones", [
    [], [{"descripcion": "x", "cantidad": 0, "precio": 1}], [{"descripcion": "x", "cantidad": -1, "precio": 1}], [{"descripcion": "x", "cantidad": 1, "precio": -5}],
    [{"descripcion": "  ", "cantidad": 1, "precio": 1}], [{"cantidad": 1, "precio": 1}], [{"descripcion": "x", "cantidad": 1, "precio": 0}],
    [{"descripcion": "x", "cantidad": 1001, "precio": 1}], [{"descripcion": "x" * 121, "cantidad": 1, "precio": 1}], [{"descripcion": "x", "cantidad": 2, "precio": sv.TOPE}],
    [{"descripcion": "x", "cantidad": 1, "precio": 1}] * 41,
])
def test_presupuestos_imposibles(t: T, renglones: list[dict[str, Any]]) -> None:
    o = t.orden()
    with pytest.raises(sv.Problema):
        t.presupuestar(o, renglones)
    assert t.ver_orden(o)["propuesta"]["version"] == 1


def test_la_base_tambien_se_defiende(t: T) -> None:
    p = t.pieza("banda", 1)
    t.orden((p, 1))
    for q in ("UPDATE bitacora SET cantidad = 9", "DELETE FROM bitacora", "UPDATE renglones SET precio = 1", "UPDATE piezas SET apartadas = 2", "UPDATE piezas SET existencia = -1"):
        with pytest.raises(pymysql.Error), t.bd.transaccion() as s:
            s.hacer(q)


def test_si_algo_falla_a_la_mitad_no_queda_nada(t: T) -> None:
    p = t.pieza("banda", 1)
    o = t.autorizada((p, 1))
    t.empezar(o)
    with pytest.raises(RuntimeError), t.bd.transaccion() as s:
        sv.terminar(s, "Ana", o)
        raise RuntimeError("se fue la luz")
    assert (t.estado(o), t.stock(p)) == ("en reparación", (1, 1))


def test_se_decide_con_lo_ultimo_guardado(t: T) -> None:
    p = t.pieza("bomba", 1)
    with t.bd.transaccion() as uno:
        antes = uno.filas("SELECT existencia FROM piezas WHERE id = %s", p)
        t.recibir(p, 4, "F-9")
        assert antes[0]["existencia"] == 1
        assert uno.filas("SELECT existencia FROM piezas WHERE id = %s", p)[0]["existencia"] == 5


def test_si_mysql_corta_la_conexion_la_siguiente_peticion_abre_otra(url: str, bd: Mysql) -> None:
    una = Mysql(url, conexiones=1)
    with una.transaccion() as s:
        yo = s.filas("SELECT CONNECTION_ID() AS n")[0]["n"]
    with bd.transaccion() as s:
        s.hacer(f"KILL {yo}")
    with una.transaccion() as s:
        assert s.filas("SELECT CONNECTION_ID() AS n")[0]["n"] != yo
    with pytest.raises(pymysql.Error), una.transaccion() as s:
        s.hacer(f"KILL {s.filas('SELECT CONNECTION_ID() AS n')[0]['n']}")
        s.filas("SELECT 1")
    with una.transaccion() as s:
        assert s.filas("SELECT 1 AS n") == [{"n": 1}]
    una.cerrar()


def test_personas(t: T) -> None:
    with t.bd.transaccion() as s:
        ll = sv.alta_persona(s, "Ana")
        assert sv.quien_es(s, ll) == "Ana"
        assert sv.quien_es(s, ll + "x") is None
        assert ll not in str(s.filas("SELECT * FROM personas"))
        for malo in ("cliente", "sistema", "", "<b>"):
            with pytest.raises(sv.Problema):
                sv.alta_persona(s, malo)


def test_cuarenta_clientes_aceptan_a_la_vez_y_hay_siete_piezas(t: T) -> None:
    p = t.pieza("bomba", 7)
    ordenes = [t.orden((p, 1)) for _ in range(40)]
    with ThreadPoolExecutor(20) as e:
        list(e.map(t.contesta, ordenes))
    assert t.stock(p) == (7, 7)
    assert sum(t.estado(o) == "por reparar" for o in ordenes) == 7
    t.cuadra()


def test_el_mismo_clic_veinte_veces_a_la_vez(t: T) -> None:
    p = t.pieza("banda", 1)
    o = t.autorizada((p, 1))
    t.empezar(o)

    def intenta(que: str) -> int:
        try:
            if que == "recibir":
                return int(not t.recibir(p, 5, "F-9")["repetida"])
            getattr(t, que)(o)
            return 1
        except sv.Choca:
            return 0

    with ThreadPoolExecutor(20) as e:
        for que in ("terminar", "entregar", "recibir"):
            assert sum(e.map(intenta, [que] * 20)) == 1, que
    assert t.stock(p) == (5, 0)
    t.cuadra()


def test_un_dia_de_taller_al_azar_y_a_la_vez(t: T) -> None:
    """Doce personas hacen cosas al azar al mismo tiempo. Después de cada ronda, las tres cuentas deben coincidir."""
    piezas = [t.pieza(f"P{i}", 4) for i in range(4)]
    azar = random.Random(7)
    ordenes = [t.orden(*[(p, azar.randint(1, 3)) for p in azar.sample(piezas, 2)]) for _ in range(20)]
    hechas: dict[str, int] = {}

    def algo(semilla: int) -> None:
        r = random.Random(semilla)
        o = r.choice(ordenes)
        que = r.choice(["aceptar", "aceptar", "rechazar", "presupuestar", "empezar", "terminar", "cancelar", "llega", "entregar"] if r.random() < 0.9 else ["cancelar"])
        try:
            if que in ("aceptar", "rechazar"):
                t.contesta(o, que == "aceptar")
            elif que == "presupuestar":
                t.presupuestar(o, t.renglones([(p, r.randint(1, 3)) for p in r.sample(piezas, r.randint(1, 3))]))
            elif que == "llega":
                t.recibir(r.choice(piezas), r.randint(1, 3), f"S-{semilla}")
            else:
                getattr(t, que)(o)
            hechas[que] = hechas.get(que, 0) + 1
        except (sv.Problema, TypeError):  # TypeError: contestar cuando no hay propuesta
            pass

    with ThreadPoolExecutor(12) as e:
        for ronda in range(12):
            list(e.map(algo, range(ronda * 100, ronda * 100 + 60)))
            t.cuadra()
            # Nadie se queda esperando si ya hay para completarlo.
            with t.bd.transaccion() as s:
                assert sv._surtir(s, "Ana") == []
    assert min(hechas.get(q, 0) for q in ("aceptar", "rechazar", "presupuestar", "empezar", "terminar", "cancelar", "llega", "entregar")) > 0, hechas
