<script lang="ts">
  import Aviso from './Aviso.svelte';
  import Cliente from './Cliente.svelte';
  import Mostrador from './Mostrador.svelte';
  import { clienteDelServidor, delServidor } from './servidor';
  import type { Taller } from './tipos';

  const m = /^#o=(\d{1,9})\.([\w-]{16,100})$/.exec(location.hash);
  const cliente = m ? clienteDelServidor(Number(m[1]), m[2]!) : null;
  let listo = $state(false);
  let llave = $state('');
  let error = $state('');
  let api = $state.raw<Taller | null>(null);
  let elegida = $state<number | null>(null);
  let creada = $state<{ id: number; llave: string } | null>(null);
  let cambio = $state(0);
  $effect(() => { const t = setInterval(() => { if (!document.hidden) cambio++; }, 5_000); return () => clearInterval(t); });

  async function entrar(e: Event) {
    e.preventDefault();
    error = '';
    const x = delServidor(llave.trim());
    try { await x.tablero(); api = x; } catch (f) { error = (f as Error).message; }
  }
</script>

<Aviso clave="taller:aviso" casilla="Entiendo y acepto usar Taller bajo mi responsabilidad." alAceptar={() => { listo = true; }}
  puntos={[['Aceptar un presupuesto es un acuerdo con el taller.', 'Las garantías y condiciones las pone el taller, no este programa.'], ['Se ofrece tal cual, sin garantía.', 'El autor no responde por reparaciones, cobros ni pérdidas.']]} />
<header><a class="marca" href="/"><img src="./icono.svg" alt="" width="28" height="28" />Taller</a></header>
<main inert={!listo} class="angosta">
  {#if cliente}
    <h1>Tu reparación</h1>
    <Cliente api={cliente} {cambio} />
  {:else if api}
    <h1>Mostrador</h1>
    <h2>Trabajo de hoy</h2>
    <Mostrador {api} {cambio} bind:elegida alCrear={(o) => { creada = o; }} enlace={creada && creada.id === elegida ? `${location.origin}/#o=${creada.id}.${creada.llave}` : undefined} />
  {:else}
    <h1>Entra al taller</h1>
    <form onsubmit={entrar}>
      <label>Tu llave<input type="password" bind:value={llave} required autocomplete="current-password" /></label>
      <button>Entrar</button>
      <p class="error" role="alert">{error}</p>
    </form>
  {/if}
</main>

<style>.angosta { max-width: 48rem; }</style>
