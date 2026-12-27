# Ficha de un predio

Parte del [Espacio abierto](https://github.com/catastral-cl/espacio-abierto) de [catastral.cl](https://catastral.cl).
**En línea: https://lab.catastral.cl/ficha** (desde el 24-12-2026). Ejemplo: [Apoquindo 3001, estacionamiento 15](https://lab.catastral.cl/ficha?c=15108&r=206-768).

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
| Ventas cercanas | Compraventas en un radio de 100 m a 1 km, con filtro por superficie y destino similares, o solo las otras unidades del mismo edificio (`edificio=1`) | F.2890 + catastro |
| Norma | Zona del plan regulador y sus parámetros principales | Ordenanzas PRC/PRI/PRM |

## Qué NO muestra, a propósito

- Dueño, RUT, contactos o cualquier dato de personas, de ninguna fuente.
- Valor de mercado estimado (AVM). Se muestran las ventas reales; la estimación queda para quien la quiera hacer.
- Capas de afectación (expropiaciones, zona MOP, DS 68): fuera del alcance de esta ficha.

## Cómo funciona

- `etl/build_ficha_db.py`: arma `ficha.duckdb` (≈15 GB) desde las bases de catastral.cl: catastro 2026S2 con polígonos (10,1 M roles),
  serie 2018S1→2026S2 (155 M filas), líneas de construcción (12,6 M), formularios 2890 (3,1 M, corte marzo 2026), zonas y normas de los
  planes reguladores. Corre en el servidor de datos; los datos masivos no van al repositorio.
  La superficie construida y el número de líneas de cada rol son los **vigentes del semestre** (los mismos de la tabla de
  líneas), no los heredados de capturas anteriores, que en unos 490 mil roles duplicaban la superficie y hundían el UF/m² (corregido el 27-12-2026).
- `api/ficha_api.py`: servicio FastAPI + DuckDB (solo lectura) que responde en `/api/ficha/…`: `comunas`, `buscar`, `rol`, `cerca`. `buscar` devuelve, cuando la dirección cae en un edificio (bien común `dc_bc1`), el edificio completo: bienes comunes, departamentos y oficinas por piso, locales, bodegas y estacionamientos.
  Una ficha completa responde en ~75 ms.
  La API es pública pero con un límite por IP en nginx (90 peticiones por minuto con ráfaga de 30; excedido responde 429), para que el servicio
  siga gratis sin que un barrido masivo lo tumbe. Además, la API cuenta por IP y día: **20 fichas** (`rol`) y 60 consultas de ventas
  cercanas (`cerca`); al pasarse responde 429 con las vías para datos en volumen (licencia académica, comprar comuna/región/país, catastro
  básico gratuito del SII, plan de plataforma). Se ajusta con `--cuota` y `--cuota-cerca`; 0 las desactiva.
- `web/index.html` + `web/ficha.js`: la página, estática, que consume la API (MapLibre con mapa base de OpenFreeMap). MapLibre (`web/lib/`) y las tipografías (`/fonts/`, las sirve la portada) se sirven desde el mismo dominio: el visitante no toca CDN de terceros, salvo las teselas de OpenFreeMap.
- `deploy.sh`: publica web y API; el servidor se pasa por `DEPLOY_HOST`, nunca va en el repositorio.

## Decisiones que conviene conocer

- **Conjuntos de roles.** Cuando varios roles se venden juntos el mismo día por el mismo monto (departamento + estacionamiento + bodega,
  o un paquete de una inmobiliaria), el F.2890 repite el monto en cada rol. La ficha lo marca y en «ventas cerca» muestra el conjunto una sola
  vez y al final de la lista (primero las ventas de un rol solo); las medianas usan solo ventas de un rol solo. Montos bajo 5 UF se tratan como no informados.
- **URL.** `/ficha?c=<comuna>&r=<manzana>-<predio>` abre un rol; `?c=<comuna>&q=<texto>` ejecuta una búsqueda (así llega el buscador de la portada del Lab). Desde la ficha se pasa a la tasación abierta del mismo rol y viceversa.
- **Norma.** La zona sale de un punto en polígono sobre las capas IPT; los parámetros, de la lectura automática de las ordenanzas
  (se cruzan por el código de zona completo y por sus partes uso/edificación). Cuando no hay cruce se muestran igual los usos permitidos y prohibidos.
- **Contribución anual** = 2 × la contribución semestral que informa el SII; si el rol está exento es cero aunque tenga avalúo.

El avalúo fiscal no es un precio de venta: lo fija el SII para cobrar contribuciones.

## Licencia

Código MIT (`LICENSE`). Los datos se muestran con su fuente; revisa las condiciones de cada una antes de redistribuirlos.
