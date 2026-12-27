#!/usr/bin/env python3
"""Arma `ficha.duckdb`, la base que sirve lab.catastral.cl/ficha, a partir de las bases de origen.

Corre en el servidor de datos (solo lectura sobre las fuentes) y produce un archivo autocontenido:
  predios     ficha SII 2026S2 de cada rol (10,1 M) con su polígono (WKB) y punto
              (m2_const_na = superficie construida vigente 2026S2, no la heredada)
  serie       avalúo y contribución por semestre, 2018S1 → 2026S2, por rol
  lineas      líneas de construcción del semestre vigente
  escrituras  compraventas F.2890 con el punto del predio (para "ventas cerca")
  zonas       zonas de los planes reguladores (polígonos) y sus normas
  normas      parámetros por (comuna, zona)
  metadata    vigencia del catastro

Uso: python3 build_ficha_db.py --datos <carpeta de bases> --salida ficha.duckdb   (o DATOS_DIR en el entorno)
"""
import argparse, os, sys, time
import duckdb

ap = argparse.ArgumentParser()
ap.add_argument("--datos", default=os.environ.get("DATOS_DIR", "data"))
ap.add_argument("--salida", required=True)
ap.add_argument("--memoria", default="10GB")
ap.add_argument("--hilos", type=int, default=4)
a = ap.parse_args()
D = a.datos
if os.path.exists(a.salida):
    sys.exit(f"ya existe {a.salida}: bórralo o cambia --salida")

t0 = time.time()
def log(m): print(f"[{time.time()-t0:7.0f}s] {m}", flush=True)

con = duckdb.connect(a.salida)
con.execute(f"set memory_limit='{a.memoria}'; set threads={a.hilos}; set preserve_insertion_order=false")
con.execute("install spatial; load spatial")
con.execute(f"set temp_directory='{os.path.dirname(a.salida)}/tmp_duck'")

COMPLETA = f"read_parquet('{D}/predios_2026s2/chile_predios_2026s2_completa.parquet')"

log("metadata")
con.execute(f"create table metadata as select * from read_parquet('{D}/predios_2026s2/metadata.parquet')")

log("predios (ficha 2026S2 + polígono)")
con.execute(f"""
create table predios as
select comuna, manzana, predio, rol, nombre_comuna, region,
       coalesce(dc_direccion, direccion_sii, direccion) as direccion,
       destino_desc, dc_cod_destino as cod_destino, dc_cod_ubicacion as cod_ubicacion,
       status, existe_predio,
       avaluo_total, avaluo_afecto, avaluo_exento, contrib_sem, contrib_ag,
       m2_terreno, has_suelo,
       -- superficie y número de líneas VIGENTES (2026S2, las mismas de la tabla `lineas`): las columnas heredadas
       -- m2_const_na/total_lineas mezclan períodos y en ~490 mil roles duplican la superficie (27-12-2026)
       sup_construida_total as m2_const_na, m2_const_ag, n_lineas_construccion as total_lineas,
       anio_const_min, anio_const_max, mat_na, cal_na, mat_ag, cal_ag, dest_linea_na, dest_linea_ag,
       pisos_max, serie, ah,
       dc_bc1_comuna, dc_bc1_manzana, dc_bc1_predio, dc_bc2_comuna, dc_bc2_manzana, dc_bc2_predio,
       dc_padre_comuna, dc_padre_manzana, dc_padre_predio,
       lat, lon, origen_coordenada, origen_geometria, pol_area_m2, sup_predio_m2, roles_en_predio, poligono_id,
       bbox_min_lon, bbox_min_lat, bbox_max_lon, bbox_max_lat,
       geometry
from {COMPLETA}
order by comuna, manzana, predio
""")
log(f"predios: {con.execute('select count(*) from predios').fetchone()[0]:,}")

log("serie 2018S1→2026S2 (catastro.duckdb)")
con.execute(f"attach '{D}/catastro.duckdb' as cat (read_only)")
con.execute("""
create table serie as
select periodo, anio, semestre, comuna, manzana, predio,
       rc_avaluo_total, rc_avaluo_exento, rc_cuota_trimestral, rc_anio_term_exencion, rc_cod_destino,
       dc_avaluo_fiscal, dc_avaluo_exento, dc_contribucion_semestral, dc_cod_destino,
       sup_construida_total, n_lineas_construccion, anio_construccion_min, pisos_max
from cat.predios
order by comuna, manzana, predio, periodo
""")
log(f"serie: {con.execute('select count(*) from serie').fetchone()[0]:,}")

log("lineas 2026S2")
con.execute("""
create table lineas as
select comuna, manzana, predio, correlativo, cod_suelo, sup_suelo, material, calidad, anio_construccion,
       sup_construida, destino_linea, condicion_especial, n_pisos
from cat.lineas where periodo = '2026S2'
order by comuna, manzana, predio, correlativo
""")
log(f"lineas: {con.execute('select count(*) from lineas').fetchone()[0]:,}")
con.execute("detach cat")

log("escrituras F.2890 + punto del predio")
con.execute(f"attach '{D}/escrituras.duckdb' as esc (read_only)")
con.execute("""
create table escrituras as
with e as (
  select comuna::int comuna, manzana::int manzana, predio::int predio, fecha, monto_pesos, monto_uf, monto_uf_norm, uf_imputada,
         count(*) over (partition by comuna, fecha, monto_pesos) as n_roles_mismo_monto
  from esc.escrituras where fecha is not null
), z as (
  select comuna::int comuna, manzana::int manzana, predio::int predio, fecha, monto_pesos, es_paquete, rango_ok, limpia
  from esc.transacciones_z
)
select e.*, (e.n_roles_mismo_monto > 1) as es_paquete_calc, z.es_paquete, z.rango_ok, z.limpia,
       p.lat, p.lon, p.destino_desc, p.direccion, p.m2_const_na, p.m2_terreno, p.anio_const_min,
       case when p.m2_const_na > 0 then e.monto_uf_norm / p.m2_const_na end as uf_m2_const,
       case when p.m2_terreno > 0 then e.monto_uf_norm / p.m2_terreno end as uf_m2_terreno
from e
left join z using (comuna, manzana, predio, fecha, monto_pesos)
left join predios p using (comuna, manzana, predio)
order by comuna, lat, lon
""")
log(f"escrituras: {con.execute('select count(*), count(lat) from escrituras').fetchone()}")
con.execute("detach esc")

log("zonas PRC + normas")
con.execute(f"attach '{D}/ipt_zonas.duckdb' as ipt (read_only)")
con.execute(f"attach '{D}/ordenanzas.duckdb' as ord (read_only)")
con.execute("""
create table normas as select * from ord.ordenanza_normas;
create table ordenanza_zonas as select * from ord.ordenanza_zonas;
create table cobertura_normas as select * from ord.cobertura;
create table zonas as
with nombres as (
  select distinct comuna_cod, comuna_nombre from ord.ordenanza_zonas
)
select z.id, z.comuna as comuna_nombre, n.comuna_cod, z.zona, z.nombre, z.uperm, z.uproh, z.clase, z.instrumento,
       z.bbox_min_lon, z.bbox_min_lat, z.bbox_max_lon, z.bbox_max_lat, z.geometry
from ipt.zonas z
left join nombres n on strip_accents(upper(trim(z.comuna))) = strip_accents(upper(trim(n.comuna_nombre)))
order by comuna_cod, bbox_min_lat, bbox_min_lon
""")
log(f"zonas: {con.execute('select count(*), count(comuna_cod) from zonas').fetchone()}  normas: {con.execute('select count(*) from normas').fetchone()[0]:,}")
con.execute("detach ipt; detach ord")

log("índices")
con.execute("create index predios_rol on predios(comuna, manzana, predio)")
con.execute("create index serie_rol on serie(comuna, manzana, predio)")
con.execute("create index lineas_rol on lineas(comuna, manzana, predio)")
con.execute("create index esc_rol on escrituras(comuna, manzana, predio)")
con.execute("checkpoint")
con.close()
log(f"listo: {a.salida} ({os.path.getsize(a.salida)/1e9:.2f} GB)")
