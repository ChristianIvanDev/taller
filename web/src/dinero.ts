export const pesos = (centavos: number) => (centavos / 100).toLocaleString('es-MX', { style: 'currency', currency: 'MXN', trailingZeroDisplay: 'stripIfInteger' } as Intl.NumberFormatOptions);
/** «1,250.50» a centavos, o null si no es un importe. Sin pasar por decimales, que pierden centavos. */
export function centavos(texto: string): number | null {
  const m = /^\$?\s*(\d{1,3}(?:,\d{3})+|\d{1,9})(?:\.(\d{1,2}))?$/.exec(texto.trim());
  return m ? Number(m[1]!.replaceAll(',', '')) * 100 + Number((m[2] ?? '').padEnd(2, '0')) : null;
}
