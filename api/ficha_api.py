#!/usr/bin/env python3
"""API de la ficha de un predio (lab.catastral.cl/api/ficha). Solo lectura sobre ficha.duckdb; no hay personas en la base.

  GET /api/ficha/comunas                              comunas disponibles (código SII y nombre)
  GET /api/ficha/buscar?comuna=15108&q=apoquindo 3001  predios por dirección dentro de una comuna; si caen en edificios, el edificio completo clasificado por tipo y piso
  GET /api/ficha/rol/{comuna}/{manzana}/{predio}      ficha completa: predio, polígono, serie, líneas, compraventas, norma
  GET /api/ficha/cerca/{comuna}/{manzana}/{predio}?radio=500&similar=1&edificio=0   compraventas cercanas (100–1000 m); edificio=1 = solo el mismo edificio
  GET /api/ficha/salud
"""
import argparse, datetime, ipaddress, json, math, re, threading, time, unicodedata, zoneinfo
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import Response
import duckdb

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
ap.add_argument("--puerto", type=int, default=8650)
ap.add_argument("--hilos", type=int, default=2)
ap.add_argument("--extensiones", default=None, help="carpeta de extensiones de DuckDB (spatial); por defecto la del usuario")
ap.add_argument("--cuota", type=int, default=20, help="fichas gratuitas por IP y día (hora de Santiago); 0 = sin cuota")
ap.add_argument("--cuota-cerca", type=int, default=60, help="consultas de ventas cerca por IP y día; 0 = sin cuota")
args, _ = ap.parse_known_args()

con = duckdb.connect(args.db, read_only=True)
con.execute(f"set threads={args.hilos}; set memory_limit='3GB'")
if args.extensiones: con.execute(f"set extension_directory='{args.extensiones}'")
con.execute("install spatial; load spatial")
lock = threading.Lock()
META = dict(zip([c[0] for c in con.execute("select * from metadata").description], con.execute("select * from metadata").fetchone()))
META["escrituras_hasta"] = str(con.execute("select max(fecha) from escrituras where fecha <= current_date").fetchone()[0])  # corte del F.2890 cargado (el ZIP trae alguna fecha futura)
COMUNAS = con.execute("select comuna, any_value(nombre_comuna) nombre, any_value(region) region, count(*) n from predios where nombre_comuna is not null group by 1 order by 2").fetchall()
COMUNAS = [dict(comuna=c, nombre=n, region=r, n=k) for c, n, r, k in COMUNAS]

app = FastAPI(title="Ficha de un predio · catastral.cl", docs_url=None, redoc_url=None, openapi_url=None)

# Cuota diaria por IP (decisión de Cris, 25-12-2026): 100 fichas gratuitas al día; para más, las vías de catastral.cl.
# En memoria: se reinicia con el servicio y a medianoche de Santiago. La IP real la pone nginx en X-Real-IP (tras el proxy).
SANTIAGO = zoneinfo.ZoneInfo("America/Santiago")
ALTERNATIVAS = [
    dict(texto="licencia académica gratuita", url="https://catastral.cl/academico"),
    dict(texto="comprar una comuna, una región o el país", url="https://catastral.cl/comprar"),
    dict(texto="descargar el catastro básico gratuito del SII", url="https://www.sii.cl/servicios_online/1048-cartografia_digital-.html"),
    dict(texto="un plan de la plataforma", url="https://catastral.cl/precios"),
]
_cuotas = {}   # (fecha, ip, clase) -> n
_cuota_lock = threading.Lock()
def cuota(req: Request, clase: str, tope: int):
    """Cuenta una consulta de la IP y lanza 429 si pasó el tope del día. Devuelve (usadas, tope)."""
    if not tope: return None
    ip = (req.headers.get("x-real-ip") or (req.client.host if req.client else "?")).strip()
    try:   # en IPv6 la cuota es por prefijo /64 (una conexión suele rotar direcciones dentro de su /64)
        a = ipaddress.ip_address(ip)
        if a.version == 6: ip = str(ipaddress.ip_network(f"{ip}/64", strict=False))
    except ValueError: pass
    hoy = datetime.datetime.now(SANTIAGO).date().isoformat()
    with _cuota_lock:
        for k in [k for k in _cuotas if k[0] != hoy]: del _cuotas[k]
        n = _cuotas.get((hoy, ip, clase), 0) + 1
        _cuotas[(hoy, ip, clase)] = n
    if n > tope:
        raise HTTPException(429, dict(mensaje=f"Llegaste a las {tope} {'fichas' if clase == 'ficha' else 'consultas de ventas cercanas'} gratuitas de hoy desde esta conexión. "
                                              "El espacio abierto es para consultar predios de a uno; si necesitas datos en volumen tienes estas vías:",
                                      alternativas=ALTERNATIVAS, cuota=dict(dia=tope, usadas=n - 1)))
    return dict(dia=tope, usadas=n)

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
    return J({"ok": True, "semestre": META.get("semestre"), "escrituras_hasta": META.get("escrituras_hasta"), "comunas": len(COMUNAS)}, 0)

@app.get("/api/ficha/comunas")
def comunas():
    return J(COMUNAS, 86400)

TIPO_TOKEN = {"DP":"depto","DPTO":"depto","DEPTO":"depto","DPA":"depto","DPB":"depto","DEP":"depto",
              "BX":"estac","BXE":"estac","BOX":"estac","EST":"estac","ST":"estac","EX":"estac","ESTAC":"estac",
              "BD":"bodega","BDB":"bodega","BOD":"bodega","SB":"bodega","BODEGA":"bodega",
              "OF":"oficina","OFIC":"oficina","LC":"local","LOC":"local","LOCAL":"local",
              "CS":"casa","CASA":"casa","LT":"sitio","LOTE":"sitio","PC":"sitio","SITIO":"sitio","PARC":"sitio"}
ORDEN_TIPO = {"comun":0, "depto":1, "oficina":2, "local":3, "casa":4, "bodega":5, "estac":6, "sitio":7, "otro":8}
RE_UNIDAD = re.compile(r"\s([A-Z]{2,6})\s+([0-9]+(?:\s*-?\s*[A-Z0-9]{1,2})?|[A-Z]{1,2}[0-9]*)$")   # DP 1203 · DP 4 A · LT 10 -A · DP A

def clasifica(r):
    """tipo de unidad (comun/depto/oficina/local/casa/bodega/estac/sitio/otro), unidad y piso, a partir del destino SII y del sufijo de la dirección."""
    d = (r.get("destino_desc") or "").upper(); dire = (r.get("direccion") or "").upper()
    m = RE_UNIDAD.search(dire); tok, unidad = (m.group(1), m.group(2)) if m else (None, None)
    if d.startswith("BIENES COMUNES") or r["manzana"] >= 90000 and tok is None: tipo = "comun"
    elif tok in TIPO_TOKEN: tipo = TIPO_TOKEN[tok]
    elif d.startswith("ESTACIONAMIENTO"): tipo = "estac"
    elif d.startswith("BODEGA"): tipo = "bodega"
    elif d.startswith("OFICINA"): tipo = "oficina"
    elif d.startswith("COMERCIO"): tipo = "local"
    elif d.startswith("HABITACIONAL"): tipo = "depto" if r.get("edificio") else "casa"
    elif d.startswith("SITIO ERIAZO") or d.startswith("AGRICOLA"): tipo = "sitio"
    else: tipo = "otro"
    piso = None
    if tipo in ("depto", "oficina") and unidad:
        n = re.match(r"\d+", unidad)
        if n:
            n = int(n.group()); piso = n // 100 if 100 <= n < 100000 else None   # 102 → 1, 1203 → 12
    r["tipo"], r["unidad"], r["piso"] = tipo, unidad, piso
    return r

def num_unidad(u):
    m = re.match(r"\d+", u or ""); return int(m.group()) if m else 10**9

def sin_tildes(t: str) -> str:
    """El SII guarda las direcciones en ASCII mayúsculas (IRARRAZAVAL, NUNOA): se normaliza la consulta igual."""
    t = unicodedata.normalize("NFD", t.upper().replace("Ñ", "N"))
    return "".join(ch for ch in t if not unicodedata.combining(ch))

BUSCA_COLS = "comuna, manzana, predio, rol, direccion, destino_desc, avaluo_total, m2_const_na, m2_terreno, anio_const_min, lat, lon, dc_bc1_manzana, dc_bc1_predio, roles_en_predio"

@app.get("/api/ficha/buscar")
def buscar(comuna: int, q_: str = Query(alias="q", min_length=3, max_length=80), limite: int = Query(1500, le=3000)):
    """Predios cuya dirección contiene todos los tokens. Si los resultados pertenecen a edificios (bien común dc_bc1), se devuelve
    el edificio COMPLETO (bienes comunes, deptos, oficinas, locales, bodegas y estacionamientos) aunque las otras unidades no cumplan la búsqueda."""
    # comodines de ILIKE fuera (un «%» solo devolvía la comuna entera) y al menos un token con letra o número
    toks = [t for t in (re.sub(r"[%_]", "", x) for x in sin_tildes(q_).replace(",", " ").split()) if t]
    if not any(re.search(r"[A-Z0-9]", t) for t in toks): raise HTTPException(400, "escribe al menos una palabra o un número")
    if not toks: raise HTTPException(400, "consulta vacía")
    conds, params = [], [comuna]
    for t in toks:
        if t.isdigit(): conds.append("regexp_matches(direccion, ?)"); params.append(f"(^|[^0-9]){t}([^0-9]|$)")
        else: conds.append("direccion ilike ?"); params.append(f"%{t}%")
    cond = " and ".join(conds)
    seguidos = r"(^|\s)" + r"\s+".join(re.escape(t) for t in toks) + r"([^0-9]|$)"   # los tokens seguidos y en orden van primero
    directos = q(f"""select {BUSCA_COLS}, regexp_matches(direccion, ?) as exacto from predios where comuna = ? and {cond}
                     order by exacto desc, length(direccion), direccion, manzana, predio limit ?""", [seguidos] + params + [limite + 1])
    truncado = len(directos) > limite; directos = directos[:limite]
    # edificios: el bien común al que apunta cada resultado, o el propio rol cuando el resultado ES el bien común
    if any(r["exacto"] for r in directos): directos = [r for r in directos if r["exacto"]]   # con coincidencia exacta, fuera los parecidos (BX 3001 de otro edificio)
    llaves = []
    for r in directos:
        k = (r["dc_bc1_manzana"], r["dc_bc1_predio"]) if r.get("dc_bc1_predio") else ((r["manzana"], r["predio"]) if (r["manzana"] >= 90000 or (r.get("destino_desc") or "").startswith("BIENES COMUNES")) else None)
        if k and k not in llaves: llaves.append(k)
    filas = {(r["manzana"], r["predio"]): r for r in directos}
    expandido = False
    if 0 < len(llaves) <= 12:
        ph = ",".join("(?,?)" for _ in llaves); flat = [x for k in llaves for x in k]
        for r in q(f"""select {BUSCA_COLS}, false as exacto from predios where comuna = ? and
                       ((manzana, predio) in ({ph}) or (dc_bc1_manzana, dc_bc1_predio) in ({ph}))""", [comuna] + flat + flat):
            filas.setdefault((r["manzana"], r["predio"]), r)
        expandido = True
    out = []
    for r in filas.values():
        r = limpia(r)
        if r.get("dc_bc1_predio"): r["edificio"] = rol_txt(r["dc_bc1_manzana"], r["dc_bc1_predio"])
        elif (r["manzana"], r["predio"]) in llaves: r["edificio"] = r["rol"]
        else: r["edificio"] = None
        out.append(clasifica(r))
    edificios = {}
    for r in out:
        if r["edificio"]:
            e = edificios.setdefault(r["edificio"], dict(rol=r["edificio"], direccion=None, n=0, por_tipo={}))
            e["n"] += 1; e["por_tipo"][r["tipo"]] = e["por_tipo"].get(r["tipo"], 0) + 1
            if r["tipo"] == "comun" and (r["direccion"] or "").strip(): e["direccion"] = r["direccion"].strip()
    for e in edificios.values():
        if not e["direccion"]:
            dirs = [re.sub(RE_UNIDAD, "", r["direccion"]) for r in out if r["edificio"] == e["rol"] and r["direccion"]]
            e["direccion"] = max(set(dirs), key=dirs.count) if dirs else e["rol"]
    for k in edificios:
        dos = [(r, num_unidad(r["unidad"])) for r in out if r["edificio"] == k and r["tipo"] == "depto" and r["piso"] is None and r["unidad"] and re.match(r"\d{2}(?!\d)", r["unidad"])]
        if len(dos) >= 2 and all(11 <= n and n % 10 != 0 for _, n in dos):
            for r, n in dos: r["piso"] = n // 10
    orden_edif = {k: i for i, k in enumerate(sorted(edificios, key=lambda k: (-sum(1 for r in out if r["edificio"] == k and r.get("exacto")), edificios[k]["direccion"] or "")))}
    out.sort(key=lambda r: (0 if r["edificio"] else 1, orden_edif.get(r["edificio"], 0), ORDEN_TIPO.get(r["tipo"], 9),
                            r["piso"] if r["piso"] is not None else 10**6, num_unidad(r["unidad"]), r["unidad"] or "", not r.get("exacto"), r["direccion"] or ""))
    for r in out:
        r["coincide"] = bool(r.pop("exacto", False)); r.pop("dc_bc1_manzana", None); r.pop("dc_bc1_predio", None)
    return J({"n": len(out), "truncado": truncado, "expandido": expandido, "edificios": list(edificios.values()), "predios": out})

@app.get("/api/ficha/rol/{comuna}/{manzana}/{predio}")
def ficha(req: Request, comuna: int, manzana: int, predio: int):
    t0 = time.time(); c_ = cuota(req, "ficha", args.cuota)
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
                         "cobertura_normas": cob[0] if cob else None, "relacionados": bienes, "vigencia": META, "cuota": c_, "ms": round((time.time()-t0)*1000)})

@app.get("/api/ficha/cerca/{comuna}/{manzana}/{predio}")
def cerca(req: Request, comuna: int, manzana: int, predio: int, radio: int = Query(500, ge=100, le=1000), similar: int = 0, edificio: int = 0,
          desde: int = Query(2015, ge=1990), limite: int = Query(600, le=1000)):
    """edificio=1: solo las compraventas de las unidades del mismo edificio (mismo bien común dc_bc1), sin límite de radio."""
    cuota(req, "cerca", args.cuota_cerca)
    p = q("select lat, lon, destino_desc, m2_const_na, m2_terreno, dc_bc1_manzana, dc_bc1_predio from predios where comuna=? and manzana=? and predio=?", (comuna, manzana, predio))
    if not p or not p[0]["lat"]: raise HTTPException(404, "rol sin coordenada")
    p = p[0]; lat, lon = p["lat"], p["lon"]
    dlat = radio / 111320.0; dlon = radio / (111320.0 * math.cos(math.radians(lat)))
    cond, params = "", []
    bc = (p["dc_bc1_manzana"], p["dc_bc1_predio"]) if p.get("dc_bc1_predio") else (manzana, predio)
    if edificio:
        cond += """ and (manzana, predio) in (select manzana, predio from predios where comuna = ?
                                               and ((dc_bc1_manzana = ? and dc_bc1_predio = ?) or (manzana = ? and predio = ?)))"""
        params += [comuna, bc[0], bc[1], bc[0], bc[1]]
        dlat = dlon = 180.0; radio_f = 1e9   # sin filtro espacial: el edificio manda
    else: radio_f = radio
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
             [lat, lat, lon, comuna, lat-dlat, lat+dlat, lon-dlon, lon+dlon, desde, manzana, predio] + params + [radio_f, limite])
    out = [limpia(r) for r in rows]
    return J({"centro": dict(lat=lat, lon=lon), "radio": radio, "similar": bool(similar), "edificio": rol_txt(*bc) if edificio else None, "n": len(out), "ventas": out})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=args.puerto, log_level="warning")
