import type { DeCliente, Taller } from './tipos';

export class SinPermiso extends Error {}

async function pedir(llave: string, ruta: string, cuerpo?: unknown): Promise<any> {
  const r = await fetch(`/api/${ruta}`, { method: cuerpo === undefined ? 'GET' : 'POST', headers: { authorization: `Bearer ${llave}`, ...(cuerpo !== undefined && { 'content-type': 'application/json' }) }, ...(cuerpo !== undefined && { body: JSON.stringify(cuerpo) }) })
    .catch(() => { throw new Error('No hay conexión con el taller. Intenta de nuevo.'); });
  const x = await r.json().catch(() => null);
  if (r.status === 401) throw new SinPermiso('Esa llave no existe.');
  if (!r.ok) throw new Error(typeof x?.detail === 'string' ? x.detail : 'Algo salió mal. Intenta de nuevo.');
  return x;
}

export const delServidor = (llave: string): Taller => ({
  tablero: () => pedir(llave, 'tablero'),
  orden: (id) => pedir(llave, `ordenes/${id}`),
  crear: (cliente, equipo, falla) => pedir(llave, 'ordenes', { cliente, equipo, falla }),
  presupuestar: (id, renglones) => pedir(llave, `ordenes/${id}/presupuestos`, { renglones }),
  paso: (id, paso) => pedir(llave, `ordenes/${id}/${paso}`, {}),
  altaPieza: (clave, nombre, precio) => pedir(llave, 'piezas', { clave, nombre, precio }),
  recibir: (pieza, cantidad, remision) => pedir(llave, `piezas/${pieza}/entradas`, { cantidad, remision }),
});
export const clienteDelServidor = (id: number, llave: string): DeCliente => ({
  ver: () => pedir(llave, `cliente/${id}`),
  responder: (version, total, acepta) => pedir(llave, `cliente/${id}`, { version, total, acepta }),
});
