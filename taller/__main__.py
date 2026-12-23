import sys

from . import servicio
from .bd import Mysql


def main(args: list[str]) -> int:
    bd = Mysql()
    match args:
        case ["preparar"]:
            bd.crear()
            print("Las tablas están listas.")
        case ["alta", nombre]:
            with bd.transaccion() as s:
                print(f"Llave de {nombre} (no se vuelve a mostrar): {servicio.alta_persona(s, nombre)}")
        case ["servir", *resto]:
            import uvicorn

            from .api import crear_app

            uvicorn.run(crear_app(bd), host="127.0.0.1", port=int(resto[0]) if resto else 8000, access_log=False, server_header=False)
        case _:
            print("Uso: python -m taller preparar | alta <nombre> | servir [puerto]", file=sys.stderr)
            return 2
    return 0


sys.exit(main(sys.argv[1:]))
