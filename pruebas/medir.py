"""Cuánto aguanta un solo candado. Uso: python -m pruebas.medir"""

import json
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from taller import servicio as sv
from taller.bd import Mysql

N, A_LA_VEZ = 600, 16


def main() -> None:
    p = subprocess.Popen(["node", "pruebas/mysql.mjs"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout and p.stdin
    bd = Mysql(json.loads(p.stdout.readline())["url"], conexiones=A_LA_VEZ)
    bd.crear()
    with bd.transaccion() as s:
        pieza = sv.alta_pieza(s, "Ana", "bomba", "Bomba", 100_00)
        sv.recibir(s, "Ana", pieza, N // 2, "F-1")
    ordenes = []
    for _ in range(N):
        with bd.transaccion() as s:
            o = sv.crear_orden(s, "Ana", "Luis", "Lavadora", "No desagua")
            sv.presupuestar(s, "Ana", o["id"], [{"pieza_id": pieza, "cantidad": 1}])
        ordenes.append(o)

    def acepta(o: dict) -> float:
        t = time.perf_counter()
        with bd.transaccion() as s:
            sv.responder(s, o["id"], o["llave"], 1, 100_00, True)
        return (time.perf_counter() - t) * 1000

    solas = sorted(acepta(o) for o in ordenes[:100])
    inicio = time.perf_counter()
    with ThreadPoolExecutor(A_LA_VEZ) as e:
        juntas = sorted(e.map(acepta, ordenes[100:]))
    segundos = time.perf_counter() - inicio
    with bd.transaccion() as s:
        assert s.filas("SELECT apartadas FROM piezas")[0]["apartadas"] == N // 2
        esperan = s.filas("SELECT COUNT(*) AS n FROM ordenes WHERE estado = 'esperando'")[0]["n"]
    print(f"Aceptar un presupuesto, de una en una: mediana {statistics.median(solas):.1f} ms, 95 % {solas[95]:.1f} ms")
    print(f"{len(juntas)} aceptaciones, {A_LA_VEZ} a la vez: {len(juntas) / segundos:.0f} por segundo, mediana {statistics.median(juntas):.0f} ms, 95 % {juntas[int(len(juntas) * .95)]:.0f} ms. Quedan {esperan} esperando pieza.")
    bd.cerrar()
    p.stdin.close()
    p.wait(30)


if __name__ == "__main__":
    main()
