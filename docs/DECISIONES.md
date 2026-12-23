# Decisiones

## Un solo candado

Todo lo que cambia existencias u órdenes empieza por bloquear la misma fila. Bloquear pieza por pieza permitiría más operaciones a la vez, pero repartir mercancía toca piezas y órdenes ajenas, y dos operaciones que las toman en distinto orden se bloquean entre sí. Con un candado no hay ese riesgo y las reglas se leen de corrido.

Lo que cuesta se midió: 140 aceptaciones por segundo. Un taller no se acerca a ese ritmo.

## Leer lo último, no una foto

MySQL usa por omisión `REPEATABLE READ`: una transacción sigue viendo los datos como estaban en su primera lectura. Si esa lectura ocurre antes de esperar el candado, después se decide con existencias viejas. Las conexiones usan `READ COMMITTED` y el candado es lo primero que se pide.

## Todo o nada

Si cada orden apartara lo que va llegando, dos podrían quedar a medias, cada una con la pieza que le falta a la otra, y ninguna avanzaría. Por eso una orden recibe todo lo que le falta o nada. Se recorre la fila desde quien lleva más tiempo y se surte a quien se pueda completar.

El precio: una orden que pide mucho puede ver pasar a otras. Quien ya esperaba conserva su lugar aunque cambie su presupuesto.

## Un presupuesto enviado no se cambia

Cada cambio es una versión nueva, y un disparador en la base impide tocar sus renglones. El precio y el nombre de la pieza se copian, de modo que subir un precio mañana no altera lo ya enviado.

El cliente acepta mandando la versión y el total que vio. Si mientras leía se envió otro presupuesto, se le pide revisarlo. Si rechaza un cambio, lo que ya había aceptado sigue en pie. El trabajo no se puede terminar mientras haya un cambio sin contestar.

## La base también se defiende

Un `CHECK` impide apartar más de lo que hay, y dos disparadores impiden cambiar o borrar la bitácora. Las reglas ya lo evitan; esto es para el día en que alguien escriba directo en la base.

## El enlace del cliente

La llave va después del `#`, la parte de la dirección que el navegador no manda al servidor, así que no queda en ninguna bitácora de accesos. En la base se guarda solo su huella. Una orden ajena y una que no existe responden lo mismo.

## SQL escrito a mano

Son pocas consultas y lo importante de ellas es qué bloquean y en qué orden. A la vista se revisan mejor. Los datos siempre van como parámetros.

## La demostración corre el mismo Python

`servicio.py` recibe un objeto con dos operaciones: leer filas y hacer un cambio. En el servidor es MySQL. En la demostración es SQLite dentro de Pyodide, sin candados porque solo hay una persona. Pesa 6.5 MB, y a cambio no hay una segunda versión de las reglas que pueda decir otra cosa. Una prueba corre ese mismo puente.
