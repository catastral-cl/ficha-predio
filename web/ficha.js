// Ficha de un predio · lab.catastral.cl/ficha. Vive en un archivo aparte para que la CSP no necesite 'unsafe-inline' en script-src.
const API = '/api/ficha';
const MATERIAL = {A:'Acero',B:'Hormigón armado',C:'Albañilería',E:'Madera',F:'Adobe',G:'Perfiles metálicos',K:'Prefabricado',
  GA:'Acero (galpón)',GB:'Hormigón armado (galpón)',GC:'Albañilería (galpón)',GE:'Madera (galpón)',GL:'Madera laminada (galpón)',GF:'Adobe (galpón)',OA:'Acero',OB:'Hormigón armado',OE:'Madera',SA:'Silo de acero',SB:'Silo de hormigón'};
const CALIDAD = {1:'Superior',2:'Media superior',3:'Media',4:'Media inferior',5:'Inferior'};
const DESTINO = {A:'Agrícola',B:'Agroindustrial',C:'Comercio',D:'Deporte y recreación',E:'Educación y cultura',F:'Forestal',G:'Hotel, motel',H:'Habitacional',I:'Industria',K:'Bien común',L:'Bodega y almacenaje',M:'Minería',O:'Oficina',P:'Administración pública',Q:'Culto',S:'Salud',T:'Transporte y telecomunicaciones',V:'Otros',W:'Sitio eriazo',Y:'Gallineros y otros',Z:'Estacionamiento'};
const NORMA_NOMBRE = {coef_constructibilidad:'Coeficiente de constructibilidad',densidad_max_hab_ha:'Densidad máxima',sistemas_agrupamiento:'Sistema de agrupamiento',superficie_predial_minima_m2:'Superficie predial mínima',altura_maxima:'Altura máxima',coef_ocupacion_suelo:'Coeficiente de ocupación de suelo',antejardines:'Antejardín',distanciamientos:'Distanciamientos',adosamientos:'Adosamientos',cierros:'Cierros',rasantes:'Rasantes',estacionamientos:'Estacionamientos',frente_predial_minimo_m:'Frente predial mínimo'};
const $ = s => document.querySelector(s);
// Todo texto que llega de la API se escapa al entrar (direcciones del SII, nombres de zona y normas leídas de ordenanzas):
// la página arma HTML con plantillas y así ningún dato puede inyectar etiquetas. Lo crudo se conserva solo para el JSON.
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const sanea = o => typeof o === 'string' ? esc(o) : Array.isArray(o) ? o.map(sanea) : (o && typeof o === 'object') ? Object.fromEntries(Object.entries(o).map(([k, v]) => [k, sanea(v)])) : o;
const clp = n => n == null ? '—' : '$' + Math.round(n).toLocaleString('es-CL');
const uf = n => n == null ? '—' : 'UF ' + Number(n).toLocaleString('es-CL',{maximumFractionDigits:0});
const uf2 = n => n == null ? '—' : Number(n).toLocaleString('es-CL',{maximumFractionDigits:1}) + ' UF/m²';
const m2 = n => n == null ? '—' : Number(n).toLocaleString('es-CL',{maximumFractionDigits:0}) + ' m²';
const fecha = s => s ? s.split('-').reverse().join('-') : '—';
const MESES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
const mesAnio = s => s && s.length >= 7 ? `${MESES[+s.slice(5, 7) - 1]} de ${s.slice(0, 4)}` : 'la fecha de corte';
const titulo = s => (s||'').toLowerCase().replace(/(^|\s)\S/g, t => t.toUpperCase());
const pct = (a,b) => (a && b) ? ((b/a-1)*100).toLocaleString('es-CL',{maximumFractionDigits:1,signDisplay:'always'}) + ' %' : '';
let COMUNAS = [], ACTUAL = null, mapa = null;

// Comuna: campo con autocompletado (tildes y mayúsculas indiferentes); #comuna (oculto) guarda el código SII
const norm = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const cTxt = $('#comuna_txt'), cVal = $('#comuna'), cLista = $('#comuna_lista'); let cCand = [], cIdx = -1;
function setComuna(c){ cVal.value = c ? c.comuna : ''; cTxt.value = c ? titulo(c.nombre) : ''; cTxt.dataset.ok = cTxt.value; }
function candidatas(t){ const n = norm(t.trim()); if (!n) return COMUNAS;
  const ini = COMUNAS.filter(c => norm(c.nombre).startsWith(n)), resto = COMUNAS.filter(c => !norm(c.nombre).startsWith(n) && (norm(c.nombre).includes(n) || norm(c.region).includes(n)));
  return ini.concat(resto); }
function pintarLista(){ const t = cTxt.value.trim(), n = norm(t); cCand = candidatas(t); cIdx = cCand.length ? 0 : -1;
  const tope = n ? 60 : cCand.length; cLista.innerHTML = cCand.length ? cCand.slice(0, tope).map((c, i) => { const nom = titulo(c.nombre), k = norm(nom).indexOf(n);
      const html = n && k >= 0 ? nom.slice(0, k) + '<b>' + nom.slice(k, k + n.length) + '</b>' + nom.slice(k + n.length) : nom;
      return `<li data-i="${i}" class="${i === cIdx ? 'on' : ''}" role="option"><span>${html}</span><small>${c.region || ''}</small></li>`; }).join('')
    : '<li class="vacio">Sin comunas con ese nombre</li>';
  cLista.style.display = 'block'; cTxt.setAttribute('aria-expanded', 'true'); }
function cerrarLista(){ cLista.style.display = 'none'; cTxt.setAttribute('aria-expanded', 'false'); }
function elegir(i){ if (i >= 0 && cCand[i]) setComuna(cCand[i]); cerrarLista(); }
function resolverComuna(){ if (cVal.value && cTxt.value === cTxt.dataset.ok) return true;
  const n = norm(cTxt.value.trim()); if (!n) { cVal.value = ''; return false; }
  const exacta = COMUNAS.find(c => norm(c.nombre) === n), cand = candidatas(cTxt.value);
  if (exacta || cand.length === 1) { setComuna(exacta || cand[0]); return true; } cVal.value = ''; return false; }
cTxt.addEventListener('focus', () => { cTxt.select(); pintarLista(); });
cTxt.addEventListener('input', () => { cVal.value = ''; pintarLista(); });
cTxt.addEventListener('blur', () => { setTimeout(() => { cerrarLista(); resolverComuna(); }, 120); });
cTxt.addEventListener('keydown', e => { const abierta = cLista.style.display === 'block';
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (!abierta) return pintarLista(); if (!cCand.length) return;
    const nLi = cLista.querySelectorAll('li[data-i]').length; cIdx = (cIdx + (e.key === 'ArrowDown' ? 1 : -1) + nLi) % nLi;
    cLista.querySelectorAll('li').forEach((li, i) => li.classList.toggle('on', i === cIdx)); const on = cLista.querySelector('li.on'); if (on) on.scrollIntoView({block: 'nearest'}); }
  else if (e.key === 'Enter') { if (abierta && cCand.length) { e.preventDefault(); elegir(cIdx); $('#q').focus(); } else if (!resolverComuna()) e.preventDefault(); }
  else if (e.key === 'Escape') cerrarLista(); });
cLista.addEventListener('mousedown', e => { const li = e.target.closest('li[data-i]'); if (!li) return; e.preventDefault(); elegir(+li.dataset.i); $('#q').focus(); });
fetch(API + '/comunas').then(r=>r.json()).then(cs => {
  COMUNAS = sanea(cs);
  const u = new URLSearchParams(location.search);
  if (u.get('c')) setComuna(COMUNAS.find(c => String(c.comuna) === u.get('c')));
  if (u.get('c') && u.get('r')) { const [m,p] = u.get('r').split('-').map(Number); abrir(+u.get('c'), m, p, false); }
  else if (u.get('c') && u.get('q')) { $('#q').value = u.get('q'); history.replaceState({}, '', `?c=${u.get('c')}`); $('#form').requestSubmit(); }  // búsqueda que llega desde la portada
});

const TIPOS = {comun:['Bienes comunes','Bienes comunes'], depto:['Departamentos','Depto.'], oficina:['Oficinas','Of.'], local:['Locales','Local'], casa:['Casas','Casa'],
               bodega:['Bodegas','Bodega'], estac:['Estacionamientos','Estac.'], sitio:['Sitios y lotes','Sitio'], otro:['Otros','Otro']};
function resumenTipos(e){ return Object.entries(TIPOS).filter(([k]) => e.por_tipo[k]).map(([k,[n]]) => `${e.por_tipo[k]} ${k==='comun' ? 'bienes comunes' : n.toLowerCase()}`).join(' · '); }
$('#form').addEventListener('submit', async e => {
  e.preventDefault(); resolverComuna(); const c = $('#comuna').value, q = $('#q').value.trim(); if (!c) { cTxt.focus(); return error('Elige una comuna de la lista.'); }
  const ul = $('#resultados'); ul.innerHTML = '<li class="aviso">buscando…</li>'; ul.style.display = 'block'; error('');
  const r = await fetch(`${API}/buscar?comuna=${c}&q=${encodeURIComponent(q)}`); if (r.status === 429) { ul.style.display = 'none'; return limite(r); } const d = sanea(await r.json());
  if (!r.ok) return error(d.detail || 'error'); ul.innerHTML = '';
  if (!d.n) return ul.innerHTML = '<li class="aviso">sin resultados en esta comuna; prueba con menos palabras</li>';
  const li = (cls, html, p) => { const el = document.createElement('li'); el.className = cls; el.innerHTML = html;
    if (p) el.onclick = () => { ul.style.display = 'none'; abrir(p.comuna, p.manzana, p.predio, true); }; ul.appendChild(el); return el; };
  const item = (p, base) => { let t = p.direccion || ''; if (base && t.startsWith(base)) t = t.slice(base.length).trim() || TIPOS[p.tipo][1];
    li('unidad' + (p.coincide ? ' coincide' : ''), `<div>${t} <small style="color:var(--t3)">· ${titulo(p.destino_desc)}${p.m2_const_na?' · '+m2(p.m2_const_na):''}${p.m2_terreno&&!base?' · terreno '+m2(p.m2_terreno):''}${p.avaluo_total?' · '+clp(p.avaluo_total):''}</small></div><span>${p.rol}</span>`, p); };
  if (d.truncado) li('aviso', `Más de ${d.n} resultados: se muestran los primeros. Agrega el número para afinar.`);
  const edifs = d.edificios.map(e => ({...e, predios: d.predios.filter(p => p.edificio === e.rol)}));
  edifs.forEach(e => { if (e.predios.filter(p => p.coincide).length >= e.n - 1) e.predios.forEach(p => p.coincide = false); });   // si coincide todo el edificio, no resaltar
  edifs.sort((a, b) => d.predios.indexOf(a.predios[0]) - d.predios.indexOf(b.predios[0]));
  edifs.forEach(e => {
    const comun = e.predios.find(p => p.tipo === 'comun');
    li('edif', `<div>${e.direccion || e.rol}<small>${e.n} roles en el edificio · ${resumenTipos(e)}${comun ? ' · clic para abrir los bienes comunes' : ''}</small></div><span>${e.rol}</span>`, comun);
    Object.keys(TIPOS).forEach(t => { const ps = e.predios.filter(p => p.tipo === t); if (!ps.length || t === 'comun') return;
      li('sec', `<div>${TIPOS[t][0]}</div><span>${ps.length}</span>`);
      let piso = undefined;
      ps.forEach(p => { if ((t === 'depto' || t === 'oficina') && p.piso !== piso) { piso = p.piso; li('piso', piso === null ? 'Sin piso en la dirección' : `Piso ${piso}`); } item(p, e.direccion); });
    });
  });
  const sueltos = d.predios.filter(p => !p.edificio);
  if (sueltos.length) { if (edifs.length) li('sec', `<div>Otros predios</div><span>${sueltos.length}</span>`); sueltos.forEach(p => item(p, null)); }
  const cab = ul.querySelector('li.edif'); if (cab) ul.querySelectorAll('li.sec').forEach(x => x.style.top = cab.offsetHeight + 'px');
  const primero = ul.querySelector('li.coincide'); if (primero && edifs.length) primero.scrollIntoView({block: 'center'});
});
// sección activa en las pestañas y alto de la barra para las cabeceras de tabla
const tabsEl = document.querySelector('.tabs'); const setTabsH = () => document.documentElement.style.setProperty('--tabs-h', tabsEl.offsetHeight + 'px');
setTabsH(); addEventListener('resize', setTabsH);
const io = new IntersectionObserver(es => { es.forEach(en => { if (en.isIntersecting) tabsEl.querySelectorAll('a').forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + en.target.id)); }); }, {rootMargin: '-20% 0px -70% 0px'});
document.querySelectorAll('#ficha section[id]').forEach(sx => io.observe(sx));
$('#irrol').onclick = () => { resolverComuna(); const c = $('#comuna').value, v = $('#rolin').value.trim().match(/^(\d+)\s*[-\/. ]\s*(\d+)$/);
  if (!c || !v) return error('Elige la comuna y escribe el rol como manzana-predio.'); abrir(+c, +v[1], +v[2], true); };
const LIMITE = 'Demasiadas consultas seguidas desde esta conexión. Espera unos segundos y vuelve a intentar.';
function error(m){ const e = $('#error'); e.textContent = m; e.style.display = m ? 'block' : 'none'; }
// 429: de nginx (ráfaga, sin JSON) o de la API (cuota del día, con mensaje y alternativas)
async function limite(r){ const j = sanea(await r.json().catch(() => null)); const d = j && j.detail;
  if (!d || !d.mensaje) return error(LIMITE);
  const e = $('#error'); e.innerHTML = `${d.mensaje}<ul style="margin:.5rem 0 0 1.1rem">${(d.alternativas || []).map(a => `<li><a href="${a.url}" target="_blank" rel="noopener">${a.texto}</a></li>`).join('')}</ul>`; e.style.display = 'block'; }
let avisoT; function aviso(m){ const a = $('#aviso'); a.textContent = m; a.classList.add('ver'); clearTimeout(avisoT); avisoT = setTimeout(() => a.classList.remove('ver'), 2200); }
let CERCA = null;
document.querySelectorAll('.ejemplo a[data-q]').forEach(a => a.onclick = e => { e.preventDefault(); setComuna(COMUNAS.find(c => String(c.comuna) === a.dataset.c)); $('#q').value = a.dataset.q; $('#form').requestSubmit(); });
$('#nueva').onclick = () => { $('#ficha').style.display = 'none'; ACTUAL = null; document.body.classList.remove('con-ficha'); $('#q').value = ''; history.pushState({}, '', location.pathname + ($('#comuna').value ? `?c=${$('#comuna').value}` : ''));
  document.title = 'Ficha de un predio · Espacio abierto · catastral.cl'; window.scrollTo({top: 0, behavior: 'smooth'}); $('#q').focus(); };
$('#compartir').onclick = async () => { if (window.medir) medir('ficha_compartir'); const url = location.href, P = ACTUAL && ACTUAL.predio; const titulo_ = P ? `${titulo(P.direccion || '')} · rol ${P.manzana}-${P.predio} · ${titulo(P.nombre_comuna)}` : document.title;
  if (navigator.share && /Mobi|Android/i.test(navigator.userAgent)) { try { await navigator.share({title: titulo_, url}); return; } catch (e) { if (e.name === 'AbortError') return; } }
  try { await navigator.clipboard.writeText(url); aviso('Enlace copiado: ' + url.replace(/^https?:\/\//, '')); } catch (e) { aviso('Copia el enlace de la barra del navegador: ' + url); } };
$('#pdf').onclick = () => { if (window.medir) medir('ficha_pdf'); window.print(); };
$('#json').onclick = () => { if (!ACTUAL) return; if (window.medir) medir('ficha_json'); const P = ACTUAL.predio; const datos = {...ACTUAL, ventas_cerca: CERCA, fuente: 'lab.catastral.cl/ficha · catastro SII, F.2890, ordenanzas PRC', url: location.href};
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(datos, null, 1)], {type: 'application/json'}));
  a.download = `ficha_${P.comuna}_${P.manzana}-${P.predio}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };

async function abrir(c, m, p, pushUrl){
  error(''); document.body.classList.add('ocupado'); $('#ficha').classList.add('cargando');
  const r = await fetch(`${API}/rol/${c}/${m}/${p}`).finally(() => { document.body.classList.remove('ocupado'); $('#ficha').classList.remove('cargando'); });
  if (r.status === 429) return limite(r);
  if (r.status === 404) { const cn = (COMUNAS.find(x => String(x.comuna) === String(c)) || {}).nombre; return error(`No encontramos el rol ${m}-${p}${cn ? ' en ' + titulo(cn) : ''} en el catastro 2026S2. Revisa la manzana y el predio (los ceros a la izquierda no importan), o busca por dirección.`); }
  if (!r.ok) { const j = await r.json().catch(()=>({})); return error(j.detail || 'No se pudo abrir el rol. Inténtalo de nuevo en unos segundos.'); }
  const crudo = await r.json(); ACTUAL = crudo; const d = sanea(crudo); const P = d.predio;
  if (window.medir) medir('ficha_vista', {comuna: titulo(P.nombre_comuna || ''), destino: (P.destino_desc || '').split(' ')[0]});
  if (pushUrl) history.pushState({}, '', `?c=${c}&r=${m}-${p}`);
  $('#ficha').style.display = 'block'; document.body.classList.add('con-ficha');
  // «solo este edificio» solo tiene sentido si el rol es una unidad de un edificio (o su bien común)
  const enEdif = !!P.dc_bc1_predio || P.manzana >= 90000 || (P.destino_desc || '').toUpperCase().startsWith('BIENES COMUNES');
  soloEdif = false; $('#soloedif').style.display = enEdif ? '' : 'none'; $('#soloedif').classList.remove('on'); $('#ctrl_cerca').querySelectorAll('[data-r]').forEach(x => x.disabled = false);
  $('#dir').textContent = titulo(P.direccion || 'Sin dirección en el SII');
  document.title = `${titulo(P.direccion || 'Rol ' + m + '-' + p)} · ${titulo(P.nombre_comuna)} · ficha catastral.cl`;
  $('#com').textContent = titulo(P.nombre_comuna) + (P.region ? ' · ' + P.region : '');
  $('#rol').textContent = `${m}-${p}`; $('#ir_tasacion').href = `/tasacion?c=${c}&r=${m}-${p}`; $('#tasar').href = `/tasacion?c=${c}&r=${m}-${p}`;
  $('#tasar').style.display = (P.destino_desc || '').toUpperCase().startsWith('HABITACIONAL') ? '' : 'none';
  const chips = [titulo(P.destino_desc), P.m2_const_na ? m2(P.m2_const_na) + ' construidos' : null, P.m2_terreno ? m2(P.m2_terreno) + ' de terreno' : null,
    P.anio_const_min ? 'Año ' + P.anio_const_min + (P.anio_const_max && P.anio_const_max !== P.anio_const_min ? '–' + P.anio_const_max : '') : null,
    P.pisos_max ? P.pisos_max + ' pisos' : null, P.status === 'PRE_ROL_SII' ? 'Pre-rol SII' : null, P.roles_en_predio > 1 ? P.roles_en_predio + ' roles en el predio' : null].filter(Boolean);
  $('#chips').innerHTML = chips.map(x => `<span>${x}</span>`).join('');
  $('#vig').textContent = (d.vigencia.leyenda_ficha || d.vigencia.vigencia_texto || '') + (d.cuota && d.cuota.dia - d.cuota.usadas <= 5 ? ` · te quedan ${d.cuota.dia - d.cuota.usadas} fichas gratuitas hoy` : '');
  try { pintarMapa(P); } catch (e) { console.warn('mapa no disponible', e); $('#mapa').innerHTML = '<p class="vacio" style="padding:1rem">Mapa no disponible en este navegador.</p>'; }
  // contribuciones
  const anual = P.contrib_sem != null ? P.contrib_sem * 2 : null;
  const s0 = d.serie[0], sN = d.serie[d.serie.length-1];
  $('#kpis').innerHTML = `
    <div class="kpi"><small>Contribuciones · ${d.vigencia.semestre}</small><b>${anual == null ? '—' : clp(anual) + ' al año'}</b><i>${anual ? clp(P.contrib_sem) + ' por semestre' : (P.avaluo_exento ? 'exento' : '')}</i></div>
    <div class="kpi"><small>Avalúo fiscal</small><b>${clp(P.avaluo_total)}</b><i>${s0 && s0.dc_avaluo_fiscal ? pct(s0.dc_avaluo_fiscal, P.avaluo_total) + ' desde ' + s0.periodo : ''}</i></div>
    <div class="kpi"><small>Avalúo afecto</small><b>${clp(P.avaluo_afecto)}</b><i>${P.avaluo_exento ? 'exento ' + clp(P.avaluo_exento) : (P.avaluo_afecto != null ? 'sin parte exenta' : '')}</i></div>`;
  barras('#s_av', '#e_av', d.serie, s => s.dc_avaluo_fiscal ?? s.rc_avaluo_total, clp);
  barras('#s_co', '#e_co', d.serie, s => s.dc_contribucion_semestral != null ? s.dc_contribucion_semestral * 2 : (s.rc_cuota_trimestral != null ? s.rc_cuota_trimestral * 4 : null), clp);
  // construcciones
  $('#lineas').innerHTML = d.lineas.length ? tabla(['#','Material','Calidad','Año','Superficie','Destino','Pisos','Condición'],
    d.lineas.map(l => [l.correlativo, (MATERIAL[l.material] || l.material || '—') + ` <span class="tag">${l.material||''}</span>`, (CALIDAD[l.calidad] || l.calidad || '—') + (l.calidad ? ` <span class="tag">${l.calidad}</span>` : ''),
      l.anio_construccion || '—', m2(l.sup_construida), DESTINO[l.destino_linea] || l.destino_linea || '—', l.n_pisos || '—', l.condicion_especial || '']), [4])
    : '<p class="vacio">Sin líneas de construcción en el SII (terreno sin edificación declarada).</p>';
  // compraventas del rol
  const V = d.compraventas;
  $('#compraventas').innerHTML = V.length ? `<p class="nota">Este rol tiene <b>${V.length}</b> compraventa${V.length>1?'s':''} inscrita${V.length>1?'s':''} en nuestra base.</p>` +
    tabla(['Fecha','Monto','UF/m² construido','Detalle'], V.map(v => [fecha(v.fecha), uf(v.monto_uf_norm) + (v.uf_imputada ? ' <span class="tag">UF imputada</span>' : ''), v.es_paquete_calc ? '—' : uf2(v.uf_m2_const),
      v.es_paquete_calc ? `<span class="tag">conjunto de ${v.n_roles_mismo_monto} roles</span>` : '<span class="tag ok">rol solo</span>']), [1,2])
    : `<p class="vacio">Sin compraventas inscritas para este rol en nuestra base (formularios 2890 hasta ${mesAnio(d.vigencia && d.vigencia.escrituras_hasta)}).</p>`;
  // relacionados
  const R = d.relacionados; $('#relacionados').style.display = R.length ? 'block' : 'none';
  $('#rel').innerHTML = R.map(x => `<span class="tag" style="margin-right:.4rem"><a href="?c=${x.comuna}&r=${x.manzana}-${x.predio}" data-abrir="${x.comuna},${x.manzana},${x.predio}">${x.rol}</a> · ${x.tipo === 'padre' ? 'rol matriz' : 'bien común'}</span>`).join('');
  // norma
  const N = d.norma;
  if (!N) { $('#normas').innerHTML = `<p class="vacio">${d.cobertura_normas && d.cobertura_normas.estado !== 'con_normas' ? 'Esta comuna no tiene ordenanza cargada (' + d.cobertura_normas.estado.replace(/_/g,' ') + ').' : 'El punto del predio no cae en ninguna zona cargada del plan regulador.'}</p>`; }
  else {
    const z = N.zona;
    $('#normas').innerHTML = `<div class="kpi" style="margin-top:.5rem"><small>${z.instrumento || 'Plan regulador'} · zona</small><b style="font-size:1.3rem">${z.zona}</b><i>${z.nombre && z.nombre !== z.zona ? z.nombre.replace(z.zona,'').trim() : ''}</i></div>
      <div class="usos"><div><small>Usos permitidos</small>${z.uperm || '—'}</div><div><small>Usos prohibidos</small>${z.uproh || '—'}</div></div>` +
      (N.normas.length ? tabla(['Zona','Parámetro','Valor','Referencia'], N.normas.map(n => [n.zona, NORMA_NOMBRE[n.norma] || n.norma, (n.valor||'—') + (n.unidad && /^[\d.,]+$/.test(String(n.valor||'')) ? ' ' + n.unidad : ''), n.referencia || (n.etiqueta !== n.norma ? n.etiqueta : '')]))
        : '<p class="vacio">Parámetros de esta zona todavía no leídos de la ordenanza.</p>');
  }
  cerca(); if (pushUrl) window.scrollTo({top: $('#ficha').offsetTop - 20, behavior: 'smooth'});
}

function tabla(cols, filas, numericas=[]){ return `<div class="tabla"><table><thead><tr>${cols.map((c,i)=>`<th${numericas.includes(i)?' class="n"':''}>${c}</th>`).join('')}</tr></thead><tbody>${filas.map(f=>`<tr>${f.map((v,i)=>`<td${numericas.includes(i)?' class="n"':''}>${v ?? '—'}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`; }
function barras(sel, ejes, serie, f, fmt){
  const vals = serie.map(f); const max = Math.max(...vals.filter(v => v != null), 1);
  $(sel).innerHTML = serie.map((s,i) => `<div style="height:${vals[i] == null ? 0 : Math.max(2, vals[i]/max*100)}%" title="${s.periodo}: ${fmt(vals[i])}"><span>${fmt(vals[i])}</span></div>`).join('');
  $(ejes).innerHTML = serie.map(s => `<div>${s.periodo.replace('S',' S')}</div>`).join('');
}

let radio = 500, similar = true, soloEdif = false;
$('#ctrl_cerca').addEventListener('click', e => { const b = e.target.closest('button'); if (!b || b.disabled) return;
  if (b.id === 'similar') { similar = !similar; b.classList.toggle('on', similar); }
  else if (b.id === 'soloedif') { soloEdif = !soloEdif; b.classList.toggle('on', soloEdif); $('#ctrl_cerca').querySelectorAll('[data-r]').forEach(x => x.disabled = soloEdif); }
  else { radio = +b.dataset.r; $('#ctrl_cerca').querySelectorAll('[data-r]').forEach(x => x.classList.toggle('on', x === b)); }
  cerca(); });
async function cerca(){
  if (!ACTUAL) return; const P = ACTUAL.predio;
  const r = await fetch(`${API}/cerca/${P.comuna}/${P.manzana}/${P.predio}?radio=${radio}&similar=${similar?1:0}&edificio=${soloEdif?1:0}`);
  if (!r.ok) { $('#kpis_cerca').innerHTML = ''; if (r.status === 429) { const j = sanea(await r.json().catch(() => null)); const d = j && j.detail;
      $('#lista_cerca').innerHTML = `<p class="vacio">${d && d.mensaje ? d.mensaje + ' ' + d.alternativas.map(a => `<a href="${a.url}" target="_blank" rel="noopener">${a.texto}</a>`).join(' · ') : LIMITE}</p>`; return; }
    $('#lista_cerca').innerHTML = '<p class="vacio">Este rol no tiene coordenada; no se pueden buscar ventas cercanas.</p>'; return; }
  const crudo = await r.json(); CERCA = {radio, similar, solo_edificio: soloEdif, ...crudo}; const d = sanea(crudo); const solos = d.ventas.filter(v => !v.es_paquete_calc && v.uf_m2_const);
  const med = a => { if (!a.length) return null; const s = [...a].sort((x,y)=>x-y); return s[Math.floor(s.length/2)]; };
  $('#kpis_cerca').innerHTML = `<div class="kpi"><small>${soloEdif ? 'Operaciones en el edificio' : 'Operaciones a ' + radio + ' m'}</small><b>${d.n}${d.n >= 600 ? '+' : ''}</b><i>${soloEdif ? 'otras unidades, ' : ''}${similar ? 'mismo destino y superficie parecida' : 'todos los destinos'}</i></div>
    <div class="kpi"><small>Mediana UF/m² construido</small><b>${solos.length ? uf2(med(solos.map(v=>v.uf_m2_const))).replace(' UF/m²','') : '—'}</b><i>${solos.length} ventas de un rol solo</i></div>
    <div class="kpi"><small>Mediana del monto</small><b>${solos.length ? uf(med(solos.map(v=>v.monto_uf_norm))) : '—'}</b><i>sin conjuntos de roles</i></div>`;
  const cols = ['Fecha','Dirección','Destino','Const.','Año','Monto','UF/m²'].concat(soloEdif ? [] : ['Dist.']);
  const ordenadas = [...d.ventas].sort((a, b) => (a.es_paquete_calc ? 1 : 0) - (b.es_paquete_calc ? 1 : 0));
  $('#lista_cerca').innerHTML = d.n ? tabla(cols, ordenadas.slice(0,150).map(v => [fecha(v.fecha),
      `<a href="?c=${P.comuna}&r=${v.manzana}-${v.predio}" data-abrir="${P.comuna},${v.manzana},${v.predio}" style="text-decoration:none">${titulo(v.direccion||'—')}</a>`,
      titulo(v.destino_desc), m2(v.m2_const_na), v.anio_const_min || '—', uf(v.monto_uf_norm),
      v.es_paquete_calc ? `<span class="tag" title="monto del conjunto de ${v.n_roles_mismo_monto} roles vendidos juntos; ${v.roles_en_radio} de ellos en este radio">conjunto de ${v.n_roles_mismo_monto} roles</span>` : uf2(v.uf_m2_const).replace(' UF/m²','')].concat(soloEdif ? [] : [v.dist_m < 1 ? '<span class="tag ok">este edificio</span>' : Math.round(v.dist_m) + ' m'])), [3,5,6,7]) + (d.n > 150 ? `<p class="nota" style="margin-top:.5rem">Se muestran las 150 más recientes de ${d.n}.</p>` : '')
    : `<p class="vacio">${soloEdif ? 'Sin compraventas de otras unidades de este edificio con estos filtros.' : 'Sin compraventas en este radio con estos filtros.'}</p>`;
}

function pintarMapa(P){
  const centro = P.lon && P.lat ? [P.lon, P.lat] : [-70.65, -33.45];
  if (!mapa) { mapa = new maplibregl.Map({container: 'mapa', style: 'https://tiles.openfreemap.org/styles/positron', center: centro, zoom: 17, attributionControl: {compact: true}, preserveDrawingBuffer: true});
    mapa.addControl(new maplibregl.NavigationControl({showCompass:false}), 'top-left');
    mapa.on('load', () => { mapa.addSource('p', {type:'geojson', data: {type:'FeatureCollection', features: []}});
      mapa.addLayer({id:'pf', type:'fill', source:'p', paint:{'fill-color':'#a3e635','fill-opacity':.45}});
      mapa.addLayer({id:'pl', type:'line', source:'p', paint:{'line-color':'#0f172a','line-width':2}});
      mapa.addSource('pt', {type:'geojson', data: {type:'FeatureCollection', features: []}});
      mapa.addLayer({id:'ptc', type:'circle', source:'pt', paint:{'circle-radius':6,'circle-color':'#0f172a','circle-stroke-color':'#fff','circle-stroke-width':2}});
      pintarMapa(P); }); return; }
  if (!mapa.getSource('p')) return;
  mapa.getSource('p').setData(P.geometria ? {type:'Feature', geometry: P.geometria, properties:{}} : {type:'FeatureCollection', features: []});
  mapa.getSource('pt').setData(P.lat ? {type:'Feature', geometry:{type:'Point', coordinates:[P.lon, P.lat]}, properties:{}} : {type:'FeatureCollection', features: []});
  if (P.geometria) { const b = new maplibregl.LngLatBounds(); JSON.stringify(P.geometria.coordinates).match(/\[-?\d+\.?\d*,-?\d+\.?\d*\]/g).forEach(s => b.extend(JSON.parse(s))); mapa.fitBounds(b, {padding: 40, maxZoom: 18, duration: 0}); }
  else mapa.jumpTo({center: centro, zoom: 17});
}

// enlaces internos a otra ficha (relacionados, ventas cercanas): un solo listener en vez de onclick inline
document.addEventListener('click', e => {
  const a = e.target.closest('a[data-abrir]'); if (!a) return;
  e.preventDefault(); const [c, m, p] = a.dataset.abrir.split(',').map(Number); abrir(c, m, p, true);
});
