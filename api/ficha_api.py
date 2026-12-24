#!/usr/bin/env python3
"""API de la ficha de un predio (lab.catastral.cl/api/ficha). Solo lectura sobre ficha.duckdb; no hay personas en la base.

  GET /api/ficha/comunas                              comunas disponibles (código SII y nombre)
  GET /api/ficha/buscar?comuna=15108&q=apoquindo 3001  predios por dirección dentro de una comuna (máx. 50)
  GET /api/ficha/rol/{comuna}/{manzana}/{predio}      ficha completa: predio, polígono, serie, líneas, compraventas, norma
  GET /api/ficha/cerca/{comuna}/{manzana}/{predio}?radio=500&similar=1   compraventas cercanas (100–1000 m)
  GET /api/ficha/salud
"""
import argparse, json, math, re, threading, time
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
import duckdb

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
ap.add_argument("--puerto", type=int, default=8650)
ap.add_argument("--hilos", type=int, default=2)
ap.add_argument("--extensiones", default=None, help="carpeta de extensiones de DuckDB (spatial); por defecto la del usuario")
args, _ = ap.parse_known_args()

con = duckdb.connect(args.db, read_only=True)
con.execute(f"set threads={args.hilos}; set memory_limit='3GB'")
if args.extensiones: con.execute(f"set extension_directory='{args.extensiones}'")
con.execute("install spatial; load spatial")
lock = threading.Lock()
META = dict(zip([c[0] for c in con.execute("select * from metadata").description], con.execute("select * from metadata").fetchone()))
COMUNAS = con.execute("select comuna, any_value(nombre_comuna) nombre, any_value(region) region, count(*) n from predios where nombre_comuna is not null group by 1 order by 2").fetchall()
COMUNAS = [dict(comuna=c, nombre=n, region=r, n=k) for c, n, r, k in COMUNAS]

app = FastAPI(title="Ficha de un predio · catastral.cl", docs_url=None, redoc_url=None, openapi_url=None)

def q(sql, params=()):
    with lock:
        cur = con.execute(sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

def limpia(d):
    for k, v in list(d.items()):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)): d[k] = None
        elif hasattr(v, "isoformat"): d[k] = v.isoformat()
        elif isinstance(v, bytes): d.pop(k)
    return d

def rol_txt(m, p): return f"{m:05d}-{p:05d}"

def _enc(o):
    if hasattr(o, "isoformat"): return o.isoformat()
    if isinstance(o, bytes): return None
    return str(o)

def J(obj, max_age=300):
    return Response(json.dumps(obj, default=_enc, ensure_ascii=False), media_type="application/json",
                    headers={"Cache-Control": f"public, max-age={max_age}"})

PRED_COLS = """comuna, manzana, predio, rol, nombre_comuna, region, direccion, destino_desc, cod_destino, cod_ubicacion, status, existe_predio,
 avaluo_total, avaluo_afecto, avaluo_exento, contrib_sem, contrib_ag, m2_terreno, has_suelo, m2_const_na, m2_const_ag, total_lineas,
 anio_const_min, anio_const_max, mat_na, cal_na, mat_ag, cal_ag, dest_linea_na, dest_linea_ag, pisos_max, serie, ah,
 dc_bc1_comuna, dc_bc1_manzana, dc_bc1_predio, dc_bc2_comuna, dc_bc2_manzana, dc_bc2_predio, dc_padre_comuna, dc_padre_manzana, dc_padre_predio,
 lat, lon, origen_coordenada, origen_geometria, pol_area_m2, sup_predio_m2, roles_en_predio, poligono_id"""

@app.get("/api/ficha/salud")
def salud():
    return J({"ok": True, "semestre": META.get("semestre"), "comunas": len(COMUNAS)}, 0)

@app.get("/api/ficha/comunas")
def comunas():
    return J(COMUNAS, 86400)

@app.get("/api/ficha/buscar")
def buscar(comuna: int, q_: str = Query(alias="q", min_length=3, max_length=80), limite: int = Query(50, le=100)):
    toks = [t for t in q_.upper().replace(",", " ").split() if t]
    if not toks: raise HTTPException(400, "consulta vacía")
    conds, params = [], [comuna]
    for t in toks:
        if t.isdigit(): conds.append("regexp_matches(direccion, ?)"); params.append(f"(^|[^0-9]){t}([^0-9]|$)")
        else: conds.append("direccion ilike ?"); params.append(f"%{t}%")
    cond = " and ".join(conds)
    seguidos = r"(^|\s)" + r"\s+".join(re.escape(t) for t in toks) + r"([^0-9]|$)"   # los tokens seguidos y en orden van primero
    params += [seguidos, limite]
    rows = q(f"""select comuna, manzana, predio, rol, direccion, destino_desc, avaluo_total, m2_const_na, m2_terreno, anio_const_min, lat, lon
                 from predios where comuna = ? and {cond} order by regexp_matches(direccion, ?) desc, length(direccion), direccion, manzana, predio limit ?""", params)
    return J([limpia(r) for r in rows])

@app.get("/api/ficha/rol/{comuna}/{manzana}/{predio}")
def ficha(comuna: int, manzana: int, predio: int):
    t0 = time.time()
    p = q(f"select {PRED_COLS}, case when geometry is not null then ST_AsGeoJSON(ST_GeomFromWKB(geometry)) end as geojson from predios where comuna=? and manzana=? and predio=?", (comuna, manzana, predio))
    if not p: raise HTTPException(404, "rol no encontrado en el catastro 2026S2")
    p = p[0]; geo = p.pop("geojson", None)
    p = limpia(p); p["geometria"] = json.loads(geo) if geo else None
    serie = [limpia(r) for r in q("""select periodo, anio, semestre, rc_avaluo_total, rc_avaluo_exento, rc_cuota_trimestral, rc_anio_term_exencion,
                                       dc_avaluo_fiscal, dc_avaluo_exento, dc_contribucion_semestral, dc_cod_destino, sup_construida_total, n_lineas_construccion
                                       from serie where comuna=? and manzana=? and predio=? order by periodo""", (comuna, manzana, predio))]
    lineas = [limpia(r) for r in q("select * from lineas where comuna=? and manzana=? and predio=? order by correlativo", (comuna, manzana, predio))]
    ventas = [limpia(r) for r in q("""select fecha, monto_pesos, monto_uf, monto_uf_norm, uf_imputada, es_paquete_calc, es_paquete, n_roles_mismo_monto, uf_m2_const, uf_m2_terreno
                                       from escrituras where comuna=? and manzana=? and predio=? order by fecha desc""", (comuna, manzana, predio))]
    norma = None
    if p.get("lat") and p.get("lon"):
        z = q("""select id, zona, nombre, uperm, uproh, clase, instrumento, comuna_cod from zonas
                 where comuna_cod = ? and bbox_min_lon <= ? and bbox_max_lon >= ? and bbox_min_lat <= ? and bbox_max_lat >= ?
                   and ST_Contains(ST_GeomFromWKB(geometry), ST_Point(?, ?)) limit 3""",
              (comuna, p["lon"], p["lon"], p["lat"], p["lat"], p["lon"], p["lat"]))
        if z:
            z0 = z[0]
            partes = [z0["zona"]] + [x for x in re.split(r"[/+]", z0["zona"] or "") if x]
            claves = []
            for x in partes:
                k = re.sub(r"[^A-Z0-9]", "", x.upper())
                if k and k not in claves: claves.append(k)
            normas = q(f"""select zona, zona_norm, norma, etiqueta, valor, unidad, clase, referencia, confianza from normas
                          where comuna_cod = ? and zona_norm in ({",".join("?"*len(claves))}) order by zona_norm, norma, etiqueta""",
                       [comuna] + claves) if claves else []
            norma = dict(zona=limpia(z0), claves=claves, normas=[limpia(n) for n in normas], otras_zonas=[limpia(x) for x in z[1:]])
    cob = q("select estado, motivo from cobertura_normas where comuna_cod = ?", (comuna,))
    bienes = []
    for pref in ("dc_bc1", "dc_bc2", "dc_padre"):
        c, m, r = p.get(f"{pref}_comuna"), p.get(f"{pref}_manzana"), p.get(f"{pref}_predio")
        if m and r: bienes.append(dict(tipo=pref.replace("dc_", ""), comuna=c or comuna, manzana=m, predio=r, rol=rol_txt(m, r)))
    return J({"predio": p, "serie": serie, "lineas": lineas, "compraventas": ventas, "norma": norma,
                         "cobertura_normas": cob[0] if cob else None, "relacionados": bienes, "vigencia": META, "ms": round((time.time()-t0)*1000)})

@app.get("/api/ficha/cerca/{comuna}/{manzana}/{predio}")
def cerca(comuna: int, manzana: int, predio: int, radio: int = Query(500, ge=100, le=1000), similar: int = 0,
          desde: int = Query(2015, ge=1990), limite: int = Query(600, le=1000)):
    p = q("select lat, lon, destino_desc, m2_const_na, m2_terreno from predios where comuna=? and manzana=? and predio=?", (comuna, manzana, predio))
    if not p or not p[0]["lat"]: raise HTTPException(404, "rol sin coordenada")
    p = p[0]; lat, lon = p["lat"], p["lon"]
    dlat = radio / 111320.0; dlon = radio / (111320.0 * math.cos(math.radians(lat)))
    cond, params = "", []
    if similar and p["destino_desc"]:
        cond += " and destino_desc = ?"; params.append(p["destino_desc"])
        m2 = p["m2_const_na"] or 0
        if m2 > 0: cond += " and m2_const_na between ? and ?"; params += [m2 * 0.7, m2 * 1.3]
    # Un conjunto (varios roles vendidos juntos el mismo día por el mismo monto) se entrega como UNA fila: el monto es del conjunto.
    rows = q(f"""select fecha, monto_pesos, n_roles_mismo_monto, es_paquete_calc,
                        count(*) as roles_en_radio, min(manzana) manzana, arg_min(predio, dist_m) predio,
                        arg_min(direccion, dist_m) direccion, arg_min(destino_desc, dist_m) destino_desc,
                        arg_min(m2_const_na, dist_m) m2_const_na, arg_min(m2_terreno, dist_m) m2_terreno, arg_min(anio_const_min, dist_m) anio_const_min,
                        any_value(monto_uf_norm) monto_uf_norm, any_value(uf_imputada) uf_imputada,
                        case when not es_paquete_calc then any_value(uf_m2_const) end uf_m2_const,
                        case when not es_paquete_calc then any_value(uf_m2_terreno) end uf_m2_terreno,
                        min(dist_m) dist_m, arg_min(lat, dist_m) lat, arg_min(lon, dist_m) lon
                 from (
                 select manzana, predio, fecha, monto_uf_norm, monto_pesos, uf_imputada, es_paquete_calc, n_roles_mismo_monto,
                        destino_desc, direccion, m2_const_na, m2_terreno, anio_const_min, uf_m2_const, uf_m2_terreno, lat, lon,
                        2*6371000*asin(sqrt(pow(sin(radians(lat-?)/2),2)+cos(radians(?))*cos(radians(lat))*pow(sin(radians(lon-?)/2),2))) as dist_m
                 from escrituras
                 where comuna = ? and lat between ? and ? and lon between ? and ? and fecha >= make_date(?,1,1)
                   and not (manzana = ? and predio = ?) and coalesce(monto_uf_norm, 0) >= 5 {cond})
                 where dist_m <= ?
                 group by fecha, monto_pesos, n_roles_mismo_monto, es_paquete_calc, case when es_paquete_calc then 0 else manzana*100000+predio end
                 order by fecha desc limit ?""",
             [lat, lat, lon, comuna, lat-dlat, lat+dlat, lon-dlon, lon+dlon, desde, manzana, predio] + params + [radio, limite])
    out = [limpia(r) for r in rows]
    return J({"centro": dict(lat=lat, lon=lon), "radio": radio, "similar": bool(similar), "n": len(out), "ventas": out})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=args.puerto, log_level="warning")
