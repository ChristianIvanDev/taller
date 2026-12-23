# Taller

En un taller de reparación, la misma refacción se le promete a dos clientes y al entregar se cobra algo distinto de lo que se habló. Taller aparta la pieza cuando el cliente acepta el presupuesto, forma a quien tiene que esperar y cobra solo lo que se autorizó.

**[Pruébalo en tu navegador](https://christianivandev.github.io/taller/)**: hay una bomba y dos clientes que la necesitan. Atiende el mostrador y contesta desde el teléfono de cada uno.

![El mostrador y el teléfono del cliente](docs/demo.png)

Python con FastAPI, MySQL y Svelte.

## Qué resuelve

| Problema | Aquí |
| --- | --- |
| Dos clientes aceptan a la vez y queda una pieza | Se la lleva el primero. El otro se forma y su orden dice qué falta |
| Llega mercancía y nadie recuerda quién la esperaba | Se reparte sola, primero a quien lleva más tiempo |
| Dos órdenes a medias, cada una con la pieza que le falta a la otra | Una orden recibe todo lo que necesita o nada |
| «Yo no autoricé eso» | El cliente acepta una versión con su total exacto. Un cambio es otra versión y se pregunta otra vez |
| Se cobra de más | Al entregar no hay dónde escribir una cantidad: se cobra lo autorizado |
| La misma remisión se captura dos veces | Cuenta una |

El cliente no necesita cuenta: recibe un enlace que solo abre su orden.

## Cómo se prueba

- **Contra MySQL 8.4 de verdad**, temporal y sin instalar nada.
- **Cuarenta clientes aceptan a la vez** y hay siete piezas: siete órdenes las reciben.
- **Un día de taller al azar**, con doce personas al mismo tiempo. En cada ronda deben coincidir tres cuentas hechas por separado: existencias, apartados y bitácora.
- **Se mata el servidor tres veces** mientras se captura mercancía. Todo lo confirmado sigue ahí y nada se cuenta doble.
- **56 defensas quitadas, una por una.** Las pruebas notan todas. Seis pasaban sin verse al principio, y una revisión resultó sobrar y se quitó.

```sh
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # en Windows, .venv\Scripts\pip
npm ci
.venv/bin/python -m pytest pruebas
```

## Medido

En una computadora de escritorio con Windows y MySQL en la misma máquina:

- Aceptar un presupuesto y apartar sus piezas tarda **6 ms** (95 %: 7 ms).
- Con 16 personas a la vez y hasta 300 órdenes en espera, se atienden **140 por segundo**.

La primera versión atendía 15: revisaba las órdenes en espera de una en una con el candado puesto. Se repite con `python -m pruebas.medir`.

## Usarlo

Hace falta Python 3.12 o más reciente, MySQL 8 y Node 22 para armar la pantalla.

```sh
npm ci && npm run sitio
export TALLER_BD='mysql://usuario:clave@127.0.0.1:3306/taller'   # una base vacía
python -m taller preparar
python -m taller alta Ana      # muestra su llave una sola vez
python -m taller servir
```

En producción va detrás de HTTPS.

## Límites

- Un taller, con un solo tipo de permiso: quien tiene llave puede hacer todo. La bitácora dice quién fue.
- Una orden que necesita muchas piezas puede ver pasar a otras que piden menos. Es el precio de no dejar piezas detenidas en órdenes a medias.
- No limita intentos de entrada: las llaves son largas y al azar, pero si queda abierto a internet conviene un tope en el proxy.
- No cobra, no factura y no manda mensajes: el enlace lo envías tú.
- Perder el enlace del cliente obliga a cancelar y hacer otra orden. Se guarda solo su huella.
- En la demostración las reglas son el mismo archivo de Python, pero sobre SQLite, con una sola persona y sin guardar nada.

Las razones de cada elección están en [docs/DECISIONES.md](docs/DECISIONES.md).

## In English

Taller manages service orders and spare parts for repair shops. Parts are reserved when the customer accepts a quote, orders that lack parts queue up and are served oldest first (all or nothing), and customers approve an exact quote version from a private link, so the shop can only charge what was approved. Built with Python, FastAPI, MySQL and Svelte. Tests run against a real temporary MySQL: 40 simultaneous acceptances for 7 parts, random concurrent shop days with cross-checked ledgers, and a server killed three times. The browser demo runs the same Python rules on Pyodide and SQLite.

## Licencia

MIT. La demostración incluye [Pyodide](https://pyodide.org), con licencia MPL 2.0.
