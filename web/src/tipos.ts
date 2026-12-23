export type Pieza = { id: number; clave: string; nombre: string; precio: number; existencia: number; apartadas: number };
export type Estado = 'recibida' | 'esperando' | 'por reparar' | 'en reparación' | 'terminada' | 'entregada' | 'cancelada';
export type Resumen = { id: number; cliente: string; equipo: string; falla: string; estado: Estado; propuesta: number | null; autorizada: number | null; total: number | null };
export type Renglon = { descripcion: string; cantidad: number; precio: number; pieza_id?: number | null };
export type Presupuesto = { version: number; total: number; renglones: Renglon[] };
export type Anotacion = { cuando: number; quien: string; que: string; cantidad: number | null; version: number | null; pieza: string | null };
export type Orden = Omit<Resumen, 'propuesta' | 'autorizada' | 'total'> & { propuesta: Presupuesto | null; autorizada: Presupuesto | null; falta: { pieza_id: number; pieza: string; faltan: number }[]; historia: Anotacion[] };
export type VistaCliente = { id: number; equipo: string; falla: string; estado: Estado; propuesta: Presupuesto | null; autorizada: Presupuesto | null };
export type NuevoRenglon = { pieza_id: number; cantidad: number } | { descripcion: string; cantidad: number; precio: number };

/** Lo que puede hacer quien atiende. Hay dos: uno habla con el servidor y otro corre el mismo Python en esta página. */
export interface Taller {
  tablero(): Promise<{ ordenes: Resumen[]; piezas: Pieza[] }>;
  orden(id: number): Promise<Orden>;
  crear(cliente: string, equipo: string, falla: string): Promise<{ id: number; llave: string }>;
  presupuestar(id: number, renglones: NuevoRenglon[]): Promise<{ version: number; total: number }>;
  paso(id: number, paso: 'empezar' | 'terminar' | 'entregar' | 'cancelar'): Promise<unknown>;
  altaPieza(clave: string, nombre: string, precio: number): Promise<unknown>;
  recibir(pieza: number, cantidad: number, remision: string): Promise<{ repetida: boolean; surtidas: number[] }>;
}
export interface DeCliente {
  ver(): Promise<VistaCliente>;
  responder(version: number, total: number, acepta: boolean): Promise<unknown>;
}
