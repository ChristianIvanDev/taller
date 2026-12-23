<script lang="ts">
  import { centavos, pesos } from './dinero';
  import type { NuevoRenglon, Orden, Pieza, Resumen, Taller } from './tipos';
  let { api, cambio = 0, elegida = $bindable(null), alCrear, alCambiar, enlace }: {
    api: Taller; cambio?: number; elegida?: number | null; alCrear?: (o: { id: number; llave: string }) => void; alCambiar?: () => void; enlace?: string;
  } = $props();

  let ordenes = $state<Resumen[]>([]);
  let piezas = $state<Pieza[]>([]);
  let orden = $state<Orden | null>(null);
  let aviso = $state('');
  let error = $state('');
  let ocupado = $state(false);
  let ficha = $state({ cliente: '', equipo: '', falla: '' });
  let mano = $state('');
  let usa = $state<{ pieza: number; cantidad: number }[]>([]);
  let entrada = $state({ pieza: 0, cantidad: 1, remision: '' });
  let nueva = $state({ clave: '', nombre: '', precio: '' });

  const total = $derived((centavos(mano) ?? 0) + usa.reduce((s, u) => s + (piezas.find((p) => p.id === u.pieza)?.precio ?? 0) * u.cantidad, 0));
  const abierta = $derived(!!orden && !['terminada', 'entregada', 'cancelada'].includes(orden.estado));

  async function leer() {
    try {
      const t = await api.tablero();
      [ordenes, piezas] = [t.ordenes, t.piezas];
      if (!entrada.pieza && piezas[0]) entrada.pieza = piezas[0].id;
      const o = elegida === null ? null : await api.orden(elegida);
      // Lo más probable es que llegue lo que falta. Solo se propone al abrir la orden, para no cambiar lo que alguien ya eligió.
      if (o?.falta[0] && (orden?.id !== o.id || !orden.falta.length)) entrada.pieza = o.falta[0].pieza_id;
      orden = o;
    } catch (e) { error = (e as Error).message; }
  }
  $effect(() => { void cambio; void elegida; void leer(); });

  async function hacer(que: () => Promise<string | void>) {
    if (ocupado) return;
    [ocupado, error, aviso] = [true, '', ''];
    try { aviso = (await que()) ?? ''; } catch (e) { error = (e as Error).message; }
    await leer();
    ocupado = false;
    alCambiar?.();
  }
  const crear = () => hacer(async () => {
    const o = await api.crear(ficha.cliente, ficha.equipo, ficha.falla);
    ficha = { cliente: '', equipo: '', falla: '' };
    alCrear?.(o);
    elegir(o.id);
    return `Orden ${o.id} creada.`;
  });
  const enviar = () => hacer(async () => {
    const c = mano.trim() ? centavos(mano) : 0;
    if (c === null) throw new Error('Mano de obra: escribe un importe, por ejemplo 450.');
    const r: NuevoRenglon[] = [...(c ? [{ descripcion: 'Mano de obra', cantidad: 1, precio: c }] : []), ...usa.map((u) => ({ pieza_id: u.pieza, cantidad: u.cantidad }))];
    if (!r.length) throw new Error('Agrega mano de obra o una pieza.');
    await api.presupuestar(orden!.id, r);
    [mano, usa] = ['', []];
    return 'Presupuesto enviado. Falta que conteste.';
  });
  const paso = (p: 'empezar' | 'terminar' | 'entregar' | 'cancelar', dice: string) => hacer(async () => {
    const r = await api.paso(orden!.id, p);
    return p === 'entregar' ? `Entregada. Se cobran ${pesos((r as { cobrar: number }).cobrar)}, lo que autorizó.` : dice;
  });
  const recibir = () => hacer(async () => {
    const r = await api.recibir(entrada.pieza, entrada.cantidad, entrada.remision);
    entrada = { ...entrada, cantidad: 1, remision: '' };
    if (r.repetida) return 'Esa remisión ya estaba capturada. No se sumó otra vez.';
    return r.surtidas.length ? `Se guardó. Con esto ya se puede reparar la orden ${r.surtidas.join(' y la ')}.` : 'Se guardó.';
  });
  const alta = () => hacer(async () => {
    const c = centavos(nueva.precio);
    if (c === null) throw new Error('Precio: escribe un importe, por ejemplo 380.');
    await api.altaPieza(nueva.clave, nueva.nombre, c);
    nueva = { clave: '', nombre: '', precio: '' };
    return 'Pieza agregada.';
  });
  function elegir(id: number) { elegida = id; [mano, usa] = ['', []]; }
  const estado = (o: { estado: string; propuesta: unknown; autorizada: unknown }) => (o.propuesta ? 'falta que conteste' : o.estado === 'recibida' ? 'falta presupuesto' : o.estado);
  const hora = (ms: number) => new Date(ms).toLocaleTimeString('es-MX', { hour: 'numeric', minute: '2-digit' });
</script>

<div class="mensajes"><p class="aviso" role="status">{aviso}</p><p class="error" role="alert">{error}</p></div>

<h3>Órdenes abiertas</h3>
{#if ordenes.length}
  <ul class="ordenes">
    {#each ordenes as o (o.id)}
      <li><button type="button" class="ficha" aria-pressed={elegida === o.id} onclick={() => elegir(o.id)}>
        <span><b>{o.id}. {o.equipo}</b> de {o.cliente}</span><span class="marca-estado" data-e={o.propuesta ? 'contestar' : o.estado}>{estado(o)}</span>
      </button></li>
    {/each}
  </ul>
{:else}<p class="nota">No hay órdenes abiertas.</p>{/if}

{#if orden}
  <section class="detalle" aria-label={`Orden ${orden.id}`}>
    <h3>Orden {orden.id}: {orden.equipo}</h3>
    <p>{orden.falla}. {orden.autorizada ? `${orden.cliente} autorizó ${pesos(orden.autorizada.total)}.` : `${orden.cliente} todavía no autoriza nada.`}{orden.propuesta ? ` Tiene un presupuesto de ${pesos(orden.propuesta.total)} sin contestar.` : ''}</p>
    {#if orden.falta.length}<p class="falta">Falta: {orden.falta.map((f) => `${f.faltan} de ${f.pieza}`).join(', ')}.</p>{/if}
    {#if enlace}<p class="nota">Enlace para {orden.cliente}, no se vuelve a mostrar: <a href={enlace}>{enlace}</a></p>{/if}
    <div class="fila">
      {#if orden.estado === 'por reparar'}<button type="button" disabled={ocupado} onclick={() => paso('empezar', 'En reparación.')}>Empezar a reparar</button>{/if}
      {#if orden.estado === 'en reparación'}<button type="button" disabled={ocupado} onclick={() => paso('terminar', 'Terminada. Las piezas salieron de la existencia.')}>Terminar</button>{/if}
      {#if orden.estado === 'terminada'}<button type="button" disabled={ocupado} onclick={() => paso('entregar', '')}>Entregar y cobrar</button>{/if}
      {#if abierta}<button type="button" class="segundo" disabled={ocupado} onclick={() => paso('cancelar', 'Cancelada. Sus piezas quedaron libres.')}>Cancelar la orden</button>{/if}
    </div>

    {#if abierta}
      <form onsubmit={(e) => { e.preventDefault(); void enviar(); }}>
        <h4>{orden.autorizada ? 'Encontré algo más' : 'Presupuesto'}</h4>
        <label>Mano de obra<input bind:value={mano} inputmode="decimal" placeholder="450" autocomplete="off" /></label>
        {#each usa as u, i (i)}
          <div class="renglon">
            <label>Pieza<select bind:value={u.pieza}>{#each piezas as p (p.id)}<option value={p.id}>{p.nombre}, {pesos(p.precio)}</option>{/each}</select></label>
            <label class="corta">Cantidad<input type="number" min="1" max="1000" bind:value={u.cantidad} required /></label>
            <button type="button" class="segundo" aria-label="Quitar esta pieza" onclick={() => { usa = usa.filter((_, j) => j !== i); }}>Quitar</button>
          </div>
        {/each}
        <div class="fila">
          <button type="button" class="segundo" disabled={!piezas.length} onclick={() => { usa = [...usa, { pieza: piezas[0]!.id, cantidad: 1 }]; }}>Agregar pieza</button>
          <button disabled={ocupado}>Enviar presupuesto{total ? ` de ${pesos(total)}` : ''}</button>
        </div>
      </form>
    {/if}
    <details><summary>Quién hizo qué</summary>
      <ol class="historia">{#each orden.historia as h, i (i)}<li><time>{hora(h.cuando)}</time> {h.quien} {h.que}{h.pieza ? ` ${h.cantidad} de ${h.pieza}` : h.version ? ` la versión ${h.version}` : ''}</li>{/each}</ol>
    </details>
  </section>
{/if}

<h3>Refacciones</h3>
{#if piezas.length}
  <div class="ancha"><table>
    <thead><tr><th scope="col">Pieza</th><th scope="col">Hay</th><th scope="col">Apartadas</th><th scope="col">Libres</th></tr></thead>
    <tbody>{#each piezas as p (p.id)}<tr><td>{p.nombre}</td><td>{p.existencia}</td><td>{p.apartadas}</td><td class={{ cero: p.existencia === p.apartadas }}>{p.existencia - p.apartadas}</td></tr>{/each}</tbody>
  </table></div>
  <form class="corrida" onsubmit={(e) => { e.preventDefault(); void recibir(); }}>
    <label>Llegó<select bind:value={entrada.pieza}>{#each piezas as p (p.id)}<option value={p.id}>{p.nombre}</option>{/each}</select></label>
    <label class="corta">Cuántas<input type="number" min="1" max="100000" bind:value={entrada.cantidad} required /></label>
    <label>Número de remisión<input bind:value={entrada.remision} required maxlength="40" autocomplete="off" /></label>
    <button disabled={ocupado}>Guardar entrada</button>
  </form>
{/if}

<details><summary>Agregar una orden o una pieza nueva</summary>
  <form onsubmit={(e) => { e.preventDefault(); void crear(); }}>
    <h4>Orden nueva</h4>
    <label>Cliente<input bind:value={ficha.cliente} required maxlength="80" autocomplete="off" /></label>
    <label>Equipo<input bind:value={ficha.equipo} required maxlength="120" autocomplete="off" /></label>
    <label>Qué le pasa<input bind:value={ficha.falla} required maxlength="500" autocomplete="off" /></label>
    <button disabled={ocupado}>Recibir el equipo</button>
  </form>
  <form onsubmit={(e) => { e.preventDefault(); void alta(); }}>
    <h4>Pieza nueva</h4>
    <label>Clave<input bind:value={nueva.clave} required maxlength="40" autocomplete="off" /></label>
    <label>Nombre<input bind:value={nueva.nombre} required maxlength="120" autocomplete="off" /></label>
    <label>Precio<input bind:value={nueva.precio} required inputmode="decimal" autocomplete="off" /></label>
    <button class="segundo" disabled={ocupado}>Agregar pieza</button>
  </form>
</details>
