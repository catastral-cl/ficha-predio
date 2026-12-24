# Ficha de un predio

Parte del [Espacio abierto](https://github.com/catastral-cl/espacio-abierto) de [catastral.cl](https://catastral.cl).
**Estado: en construcción.** Se servirá en `lab.catastral.cl/ficha`.

Todo lo público de un rol del SII en una sola página, gratis y sin registro. La unidad es el predio; la ficha
no publica personas.

## Qué muestra

| Bloque | Contenido | Fuente |
|---|---|---|
| Identificación | Dirección, comuna, rol de avalúo, destino, año de construcción, superficies de terreno y construcción | Catastro SII (semestre vigente) |
| Avalúo y contribuciones | Avalúo fiscal, exención, contribución semestral y anual; serie desde 2018 por semestre con su variación | Catastro SII (serie), TGR |
| Construcciones | Líneas de construcción: materialidad, calidad, año, superficie | Catastro SII |
| Polígono | Huella del predio o del edificio sobre el mapa | Catastro SII (cartografía) |
| Compraventas del predio | Cada inscripción con fecha, monto en UF y UF/m² | F.2890 (lo que los Conservadores informan al SII) |
| Ventas cercanas | Compraventas en un radio de 100 m a 1 km, con filtro por superficie y destino similares | F.2890 + catastro |
| Norma | Zona del plan regulador y sus parámetros principales | Ordenanzas PRC/PRI/PRM |

## Qué NO muestra, a propósito

- Dueño, RUT, contactos o cualquier dato de personas, de ninguna fuente.
- Valor de mercado estimado (AVM). Se muestran las ventas reales; la estimación queda para quien la quiera hacer.
- Capas de afectación (expropiaciones, zona MOP, DS 68): fuera del alcance de esta ficha.

## Cómo funciona

- `web/`: la página estática que se publica en `lab.catastral.cl/ficha`.
- `api/`: el servicio que responde la ficha por rol a partir de las bases de catastral.cl (en construcción).
- `METODOLOGIA.md`: definiciones, fuentes y salvedades de cada bloque (en construcción).

El avalúo fiscal no es un precio de venta: lo fija el SII para cobrar contribuciones.

## Licencia

Código MIT (`LICENSE`). Los datos se muestran con su fuente; revisa las condiciones de cada una antes de redistribuirlos.
