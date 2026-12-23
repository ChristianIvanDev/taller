// Un MySQL de verdad, temporal y sin instalar nada. Escribe su dirección y se apaga cuando se cierra la entrada.
import { createDB } from 'mysql-memory-server';
const bd = await createDB({ dbName: 'taller', logLevel: 'ERROR', version: process.env.MYSQL ?? '8.4.x' });
console.log(JSON.stringify({ url: `mysql://${bd.username}@127.0.0.1:${bd.port}/taller`, version: bd.mysql?.version }));
process.stdin.resume();
process.stdin.on('end', async () => { await bd.stop(); process.exit(0); });
