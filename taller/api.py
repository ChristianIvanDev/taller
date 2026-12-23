from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import servicio
from .bd import Mysql

SITIO = Path(__file__).with_name("sitio")
LARGO = 64 * 1024


class Datos(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Orden(Datos):
    cliente: str = Field(max_length=200)
    equipo: str = Field(max_length=200)
    falla: str = Field(max_length=1000)


class Renglon(Datos):
    cantidad: int
    pieza_id: int | None = None
    descripcion: str | None = Field(None, max_length=200)
    precio: int | None = None


class Presupuesto(Datos):
    renglones: list[Renglon] = Field(max_length=40)


class Respuesta(Datos):
    version: int
    total: int
    acepta: bool


class Pieza(Datos):
    clave: str = Field(max_length=80)
    nombre: str = Field(max_length=200)
    precio: int


class Entrada(Datos):
    cantidad: int
    remision: str = Field(max_length=80)


def crear_app(bd: Mysql) -> FastAPI:
    app = FastAPI(title="Taller", docs_url=None, redoc_url=None, openapi_url=None)

    def llave(authorization: Annotated[str, Header()] = "") -> str:
        tipo, _, valor = authorization.partition(" ")
        if tipo != "Bearer" or not 16 <= len(valor) <= 100:
            raise HTTPException(401, "Falta tu llave.")
        return valor

    def persona(valor: Annotated[str, Depends(llave)]) -> str:
        with bd.transaccion() as s:
            quien = servicio.quien_es(s, valor)
        if quien is None:
            raise HTTPException(401, "Esa llave no existe.")
        return quien

    Yo = Annotated[str, Depends(persona)]
    Llave = Annotated[str, Depends(llave)]

    @app.exception_handler(servicio.Problema)
    def problema(_: Request, e: servicio.Problema) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, e.codigo)

    @app.middleware("http")
    async def cuidados(r: Request, sigue: Any) -> Any:
        largo = r.headers.get("content-length", "0")
        if r.method == "POST" and (not largo.isdigit() or int(largo) > LARGO or "transfer-encoding" in r.headers):
            return JSONResponse({"detail": "Demasiado grande."}, 413)
        x = await sigue(r)
        x.headers["X-Content-Type-Options"] = "nosniff"
        # El enlace del cliente lleva su llave: ninguna otra página debe recibirlo.
        x.headers["Referrer-Policy"] = "no-referrer"
        x.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        if r.url.path.startswith("/api/"):
            x.headers["Cache-Control"] = "no-store"
        return x

    @app.get("/api/tablero")
    def tablero(yo: Yo) -> Any:
        with bd.transaccion() as s:
            return servicio.tablero(s) | {"yo": yo}

    @app.post("/api/piezas", status_code=201)
    def alta_pieza(yo: Yo, d: Pieza) -> Any:
        with bd.transaccion() as s:
            return {"id": servicio.alta_pieza(s, yo, d.clave, d.nombre, d.precio)}

    @app.post("/api/piezas/{pieza}/entradas")
    def recibir(yo: Yo, pieza: int, d: Entrada) -> Any:
        with bd.transaccion() as s:
            return servicio.recibir(s, yo, pieza, d.cantidad, d.remision)

    @app.post("/api/ordenes", status_code=201)
    def crear(yo: Yo, d: Orden) -> Any:
        with bd.transaccion() as s:
            return servicio.crear_orden(s, yo, d.cliente, d.equipo, d.falla)

    @app.get("/api/ordenes/{orden}")
    def ver(yo: Yo, orden: int) -> Any:
        with bd.transaccion() as s:
            return servicio.ver_orden(s, orden)

    @app.post("/api/ordenes/{orden}/presupuestos", status_code=201)
    def presupuestar(yo: Yo, orden: int, d: Presupuesto) -> Any:
        with bd.transaccion() as s:
            return servicio.presupuestar(s, yo, orden, [r.model_dump() for r in d.renglones])

    @app.post("/api/ordenes/{orden}/{paso}")
    def avanzar(yo: Yo, orden: int, paso: str) -> Any:
        pasos = {"empezar": servicio.empezar, "terminar": servicio.terminar, "entregar": servicio.entregar, "cancelar": servicio.cancelar}
        if paso not in pasos:
            raise HTTPException(404, "No existe ese paso.")
        with bd.transaccion() as s:
            return pasos[paso](s, yo, orden)

    @app.get("/api/cliente/{orden}")
    def ver_cliente(orden: int, valor: Llave) -> Any:
        with bd.transaccion() as s:
            return servicio.ver_cliente(s, orden, valor)

    @app.post("/api/cliente/{orden}")
    def responder(orden: int, valor: Llave, d: Respuesta) -> Any:
        with bd.transaccion() as s:
            return servicio.responder(s, orden, valor, d.version, d.total, d.acepta)

    if SITIO.exists():
        app.mount("/", StaticFiles(directory=SITIO, html=True))
    return app
