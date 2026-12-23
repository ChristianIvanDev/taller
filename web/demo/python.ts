import esquema from '../../taller/esquema.sql?raw';
import servicio from '../../taller/servicio.py?raw';
import type { DeCliente, Taller } from '../src/tipos';
import puente from './puente.py?raw';

export type Pedir = <T>(que: string, ...datos: unknown[]) => Promise<T>;

/** Carga Python y corre el mismo servicio.py que usa el servidor. */
export async function cargar(): Promise<() => Pedir> {
  const base = new URL('./python/', document.baseURI).href;
  const { loadPyodide } = await import(/* @vite-ignore */ `${base}pyodide.mjs`);
  const py = await loadPyodide({ indexURL: base });
  py.FS.mkdirTree('/app/taller');
  py.FS.writeFile('/app/taller/__init__.py', '');
  py.FS.writeFile('/app/taller/servicio.py', servicio);
  py.FS.writeFile('/app/puente.py', puente);
  py.runPython("import sys; sys.path.insert(0, '/app')");
  const crear = py.pyimport('puente').crear;
  return () => {
    const atender = crear(esquema);
    return async (que, ...datos) => {
      const r = JSON.parse(atender(que, JSON.stringify(datos)));
      if ('error' in r) throw new Error(r.error);
      return r.bien;
    };
  };
}

export const taller = (pedir: Pedir): Taller => ({
  tablero: () => pedir('tablero'), orden: (id) => pedir('ver_orden', id), crear: (...d) => pedir('crear_orden', ...d),
  presupuestar: (...d) => pedir('presupuestar', ...d), paso: (id, paso) => pedir(paso, id), altaPieza: (...d) => pedir('alta_pieza', ...d), recibir: (...d) => pedir('recibir', ...d),
});
export const deCliente = (pedir: Pedir, id: number, llave: string): DeCliente => ({
  ver: () => pedir('ver_cliente', id, llave), responder: (...d) => pedir('responder', id, llave, ...d),
});
