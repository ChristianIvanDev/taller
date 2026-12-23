<script lang="ts">
  import Aviso from '../src/Aviso.svelte';
  import Cliente from '../src/Cliente.svelte';
  import Mostrador from '../src/Mostrador.svelte';
  import type { DeCliente, Taller } from '../src/tipos';
  import { cargar, deCliente, type Pedir, taller } from './python';

  let aceptado = $state(false);
  let falla = $state(false);
  let api = $state.raw<Taller | null>(null);
  let elegida = $state<number | null>(null);
  let cambio = $state(0);
  let vuelta = $state(0);
  let telefonos = $state.raw<Record<number, DeCliente>>({});
  let nuevo: (() => Pedir) | null = null;
  let pedir: Pedir;

  async function empezar() {
    aceptado = true;
    try {
      nuevo ??= await cargar();
      pedir = nuevo();
      const t = taller(pedir);
      for (const [clave, nombre, precio, hay] of [['BMB-01', 'Bomba de desagüe', 680_00, 1], ['BND-07', 'Banda', 190_00, 4], ['TRJ-12', 'Tarjeta electrónica', 1450_00, 0]] as const) {
        await t.altaPieza(clave, nombre, precio);
        const id = (await t.tablero()).piezas.find((p) => p.clave === clave)!.id;
        if (hay) await t.recibir(id, hay, 'INICIAL');
      }
      const bomba = (await t.tablero()).piezas.find((p) => p.clave === 'BMB-01')!.id;
      const suyos: Record<number, DeCliente> = {};
      for (const [cliente, equipo, falla] of [['Marta', 'Lavadora', 'No desagua'], ['Luis', 'Lavavajillas', 'Se queda con agua']] as const) {
        const o = await t.crear(cliente, equipo, falla);
        await t.presupuestar(o.id, [{ descripcion: 'Mano de obra', cantidad: 1, precio: 450_00 }, { pieza_id: bomba, cantidad: 1 }]);
        suyos[o.id] = deCliente(pedir, o.id, o.llave);
      }
      [telefonos, elegida, api] = [suyos, 1, t];
      vuelta++;
    } catch (e) { console.warn(e); falla = true; }
  }
</script>

<Aviso clave="taller:demo" casilla="Entiendo que es una demostración con datos ficticios." alAceptar={empezar}
  puntos={[['Nada se repara ni se cobra aquí.', 'Las personas, los equipos y los precios son inventados.'], ['Todo pasa en tu navegador.', 'No se envía ni se guarda nada. La primera vez descarga unos 6.5 MB, porque trae Python completo.'],
    ['Se ofrece tal cual, sin garantía.', 'Si usas el código en un negocio, revísalo antes. El autor no responde por cobros, pérdidas ni decisiones tomadas con esto.']]} />
<header><a class="marca" href="./"><img src="./icono.svg" alt="" width="28" height="28" />Taller</a><a href="https://github.com/ChristianIvanDev/taller">Código</a></header>
<main inert={!aceptado}>
  <h1>Hay una bomba y dos clientes que la necesitan</h1>
  <p class="entrada">Atiendes un taller de electrodomésticos. Marta y Luis ya recibieron su presupuesto. Acepta los dos desde su teléfono, en el orden que quieras, y mira a quién le toca la pieza.</p>

  {#if falla}<p class="error" role="alert">Tu navegador no pudo cargar Python. Prueba con una versión reciente de Chrome, Firefox o Safari.</p>
  {:else if api}
    {#key vuelta}
      <div class="mesa">
        <section aria-label="Mostrador" class="mostrador"><h2>Mostrador</h2><Mostrador {api} {cambio} bind:elegida alCrear={(o) => { telefonos = { ...telefonos, [o.id]: deCliente(pedir, o.id, o.llave) }; }} alCambiar={() => { cambio++; }} /></section>
        <section aria-label="Teléfono del cliente" class="telefono">
          {#if elegida !== null && telefonos[elegida]}{#key elegida}<Cliente api={telefonos[elegida]!} {cambio} alContestar={() => { cambio++; }} />{/key}{:else}<p>Elige una orden para ver lo que ve su cliente.</p>{/if}
        </section>
      </div>
    {/key}
    <button type="button" class="segundo" onclick={empezar}>Empezar de nuevo</button>
  {:else if aceptado}<p role="status">Cargando Python…</p>{/if}

  <h2>Qué puedes comprobar</h2>
  <ul class="pruebas">
    <li><b>La pieza no se promete dos veces.</b> Quien acepta primero se la queda. La otra orden espera y dice qué le falta.</li>
    <li><b>Llega una bomba.</b> Guarda la entrada: la orden que esperaba queda lista sola. Captura otra vez la misma remisión y no se suma.</li>
    <li><b>Encuentra algo más.</b> Empieza a reparar y envía otro presupuesto. No puedes terminar hasta que conteste, y si dice que no, se cobra lo que ya había aceptado.</li>
    <li><b>Cancela.</b> Su pieza pasa a quien lleva más tiempo esperando.</li>
  </ul>
  <p>Las reglas son el mismo archivo de Python que usa el servidor. Aquí corren sobre SQLite y con una sola persona. En el servidor corren sobre MySQL y con muchas a la vez, y así se prueban.</p>
</main>
<footer><p>Demostración con datos ficticios. Hecho por <a href="https://christianivandev.github.io/">Christian Espinoza</a>.</p></footer>
