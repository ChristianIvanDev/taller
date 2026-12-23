<script lang="ts">
  import { pesos } from './dinero';
  import type { DeCliente, Estado, Presupuesto, VistaCliente } from './tipos';
  let { api, cambio = 0, alContestar }: { api: DeCliente; cambio?: number; alContestar?: () => void } = $props();
  let v = $state<VistaCliente | null>(null);
  let error = $state('');
  let ocupado = $state(false);
  const DICE: Record<Estado, string> = {
    recibida: 'Estamos revisando tu equipo.', esperando: 'Autorizaste la reparación. Esperamos una refacción.', 'por reparar': 'Ya tenemos todo. Sigue en turno.',
    'en reparación': 'Lo estamos reparando.', terminada: 'Está listo. Puedes pasar por él.', entregada: 'Entregado.', cancelada: 'La orden se canceló.',
  };
  async function leer() { try { v = await api.ver(); } catch (e) { error = (e as Error).message; } }
  $effect(() => { void cambio; void api; void leer(); });
  async function contestar(acepta: boolean) {
    ocupado = true;
    error = '';
    try { await api.responder(v!.propuesta!.version, v!.propuesta!.total, acepta); alContestar?.(); } catch (e) { error = (e as Error).message; }
    await leer();
    ocupado = false;
  }
</script>

{#snippet detalle(p: Presupuesto)}
  <table><tbody>
    {#each p.renglones as r, i (i)}<tr><td>{r.cantidad > 1 ? `${r.cantidad} × ` : ''}{r.descripcion}</td><td>{pesos(r.cantidad * r.precio)}</td></tr>{/each}
    <tr class="total"><td>Total</td><td>{pesos(p.total)}</td></tr>
  </tbody></table>
{/snippet}

{#if v}
  <h2>{v.equipo}</h2>
  <p class="nota">Orden {v.id}. {v.falla}</p>
  <p class="estado" role="status">{v.propuesta && !v.autorizada ? 'Tu presupuesto está listo.' : DICE[v.estado]}</p>
  {#if v.propuesta}
    <h3>{v.autorizada ? 'Encontramos algo más' : 'Presupuesto'}</h3>
    {@render detalle(v.propuesta)}
    {#if v.autorizada}<p>Ya habías autorizado {pesos(v.autorizada.total)}. Si no aceptas el cambio, seguimos con eso.</p>{/if}
    <div class="fila">
      <button type="button" disabled={ocupado} onclick={() => contestar(true)}>Aceptar {pesos(v.propuesta.total)}</button>
      <button type="button" class="segundo" disabled={ocupado} onclick={() => contestar(false)}>No acepto</button>
    </div>
  {:else if v.autorizada}
    <h3>Lo que autorizaste</h3>
    {@render detalle(v.autorizada)}
    <p>Es lo que vas a pagar. Si algo cambia, te preguntamos antes.</p>
  {/if}
{:else if !error}<p>Cargando…</p>{/if}
<p class="error" role="alert">{error}</p>
