import '@fontsource-variable/familjen-grotesk';
import { mount } from 'svelte';
import '../src/estilo.css';
import Demo from './Demo.svelte';
mount(Demo, { target: document.querySelector('#app')! });
