<script lang="ts">
  import { onMount } from 'svelte';
  let { clave, puntos, casilla, alAceptar }: { clave: string; puntos: [string, string][]; casilla: string; alAceptar: () => void } = $props();
  let caja: HTMLDialogElement;
  let marcada = $state(false);
  onMount(() => {
    let ya = false;
    try { ya = localStorage.getItem(clave) === '1'; } catch { /* sin almacenamiento, se pide cada vez */ }
    if (ya) alAceptar(); else caja.showModal();
  });
  function aceptar() {
    try { localStorage.setItem(clave, '1'); } catch { /* igual */ }
    caja.close();
    alAceptar();
  }
</script>

<dialog bind:this={caja} {...{ closedby: 'none' }} aria-labelledby="aviso-t" oncancel={(e) => e.preventDefault()}>
  <h2 id="aviso-t">Antes de empezar</h2>
  <ul>{#each puntos as [t, x] (t)}<li><strong>{t}</strong> {x}</li>{/each}</ul>
  <label class="casilla"><input type="checkbox" bind:checked={marcada} /><span>{casilla}</span></label>
  <button type="button" disabled={!marcada} onclick={aceptar}>Acepto y continúo</button>
</dialog>
