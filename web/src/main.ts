import '@fontsource-variable/familjen-grotesk';
import { mount } from 'svelte';
import App from './App.svelte';
import './estilo.css';
// El enlace del cliente cambia solo lo que va después de «#», y eso no recarga la página.
addEventListener('hashchange', () => location.reload());
mount(App, { target: document.querySelector('#app')! });
