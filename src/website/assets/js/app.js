/* ENHANCE atlas — application.
 *
 *   indicators.js  shared metric definitions, palettes, fixed thresholds
 *   areas.js       one configuration per metropolitan area
 *   app.js         this file: data loading, map panes, sidebar, compare view
 *
 * loadArea(id) fetches an area's layers once and normalise() adds canonical
 * properties to every unit (_uid, _name, _muni, _pop, m_<metricId>), so
 * everything below works on those and never on source field names.
 *
 * The map area holds one Pane per visible area: one in the single view, two
 * in the compare view. Both panes always show the same metric with the same
 * (shared) classes, so the sidebar legend applies to both.
 */
(() => {
"use strict";

const { AREAS, AREA_ORDER, INDICATORS, METRICS } = ATLAS;
const BASEMAP = "https://tiles.openfreemap.org/styles/positron";
const EMPTY = { type: "FeatureCollection", features: [] };
const SINGLE_DOT = "#3d6f9e";   // scatter dots when not coloured by a measure

/* ------------------------------------------------------------------ utils */
const $ = (sel, el = document) => el.querySelector(sel);
const isNum = v => typeof v === "number" && Number.isFinite(v);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 0) => isNum(v) ? v.toLocaleString("en-GB", { maximumFractionDigits: d }) : "n/a";
const compact = (v, sig = 3) => new Intl.NumberFormat("en-US", { notation: "compact", maximumSignificantDigits: sig }).format(v);
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);

function fmtMetric(id, v) {
  const m = METRICS[id];
  if (!isNum(v)) return m.missingLabel ? "> 120 min" : "n/a";
  return (m.compact ? compact(v) : fmt(v, m.digits)) + m.unit;
}
const fmtTick = (id, v) => METRICS[id].compact ? compact(v) : fmt(v, Number.isInteger(v) ? 0 : 1);
const metricLabel = (area, id) => area.metrics[id]?.label || METRICS[id].label;
const unitSuffix = id => METRICS[id].unit.trim() ? ` (${METRICS[id].unit.trim()})` : "";

const ICONS = {
  leaf:    '<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/>',
  tram:    '<rect x="5" y="3" width="14" height="14" rx="3"/><path d="M5 10h14M12 3v7"/><path d="M8.5 21 10 17M15.5 21 14 17"/>',
  clock:   '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  pie:     '<path d="M21 12a9 9 0 1 1-9-9v9z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15z"/>',
  plus:    '<path d="M12 5v14M5 12h14"/>',
  minus:   '<path d="M5 12h14"/>',
  home:    '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9v11h5v-6h4v6h5V9"/>',
  maximize:'<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>',
  panel:   '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/>',
  x:       '<path d="M18 6 6 18M6 6l12 12"/>',
  github:  '<path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.4 5.4 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65S8.93 17.38 9 18v4"/><path d="M9 18c-4.51 2-5-2-7-2"/>',
  columns: '<rect x="3" y="4" width="18" height="16" rx="1.5"/><path d="M12 4v16"/>',
};
const icon = name => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;

/* ------------------------------------------------------------- data layer */
function normalise(area, fc) {
  const f = area.fields;
  for (const ft of fc.features) {
    const p = ft.properties;
    const pop = Number(p[f.population]);
    const popOk = p[f.population] != null && Number.isFinite(pop) && (area.populationValidMin == null || pop >= area.populationValidMin);
    p._uid = String(p[f.id]);
    p._label = f.name ? String(p[f.name]) : String(p[f.id]);
    p._name = f.name ? String(p[f.name]) : (f.namePrefix || "") + p[f.id];
    p._muni = f.municipality ? (p[f.municipality] ?? null) : null;
    p._pop = popOk ? pop : null;
    for (const [id, spec] of Object.entries(area.metrics)) {
      const raw = p[spec.field];
      const v = typeof raw === "number" ? raw : (raw == null || raw === "" || raw === "NA") ? NaN : Number(raw);
      p["m_" + id] = Number.isFinite(v) ? v * (spec.scale || 1) : null;
    }
  }
}

function weightedQuantile(sorted, total, q) {
  let acc = 0;
  for (const [v, w] of sorted) { acc += w; if (acc >= q * total) return v; }
  return null;
}

/* Residents per class of a metric (shared thresholds), plus residents in
 * units without a value. Basis of the compare view's distribution chart. */
function residentsByClass(data, metricId) {
  const { breaks } = ATLAS.classes(metricId);
  const counts = new Array(breaks.length + 1).fill(0);
  let missing = 0;
  for (const f of data.units.features) {
    const p = f.properties, v = p["m_" + metricId];
    if (!(p._pop > 0)) continue;
    if (!isNum(v)) { missing += p._pop; continue; }
    let i = 0; while (i < breaks.length && v >= breaks[i]) i++;
    counts[i] += p._pop;
  }
  return { counts, missing, total: counts.reduce((a, b) => a + b, missing) };
}

function computeStats(area, fc) {
  const ps = fc.features.map(f => f.properties);
  const known = ps.filter(p => p._pop != null);
  const stats = { n: ps.length, pop: known.reduce((a, p) => a + p._pop, 0), popMissing: ps.length - known.length, metrics: {} };
  for (const id of Object.keys(area.metrics)) {
    const key = "m_" + id;
    const vals = ps.map(p => p[key]).filter(isNum);
    const weighted = ps.filter(p => isNum(p[key]) && p._pop > 0).map(p => [p[key], p._pop]).sort((a, b) => a[0] - b[0]);
    const wTotal = weighted.reduce((a, x) => a + x[1], 0);
    stats.metrics[id] = {
      n: vals.length, missing: ps.length - vals.length,
      min: vals.length ? Math.min(...vals) : null, max: vals.length ? Math.max(...vals) : null,
      median: wTotal ? weightedQuantile(weighted, wTotal, 0.5) : null,
    };
  }
  return stats;
}

const cache = {};
function loadArea(id) {
  if (cache[id]) return cache[id];
  const area = AREAS[id], L = area.layers;
  const get = url => url
    ? fetch(url).then(r => { if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`); return r.json(); })
    : Promise.resolve(null);
  cache[id] = Promise.all([get(L.units), get(L.municipalities), get(L.municipalityLabels), get(L.ptInfrastructure)])
    .then(([units, munis, muniLabels, pt]) => {
      normalise(area, units);
      const { lon, lat } = area.fields;
      const unitLabels = {
        type: "FeatureCollection",
        features: units.features.filter(f => isNum(f.properties[lon]) && isNum(f.properties[lat])).map(f => ({
          type: "Feature",
          properties: { _uid: f.properties._uid, _label: f.properties._label, _pop: f.properties._pop ?? 0 },
          geometry: { type: "Point", coordinates: [f.properties[lon], f.properties[lat]] },
        })),
      };
      if (muniLabels) muniLabels.features.forEach(f => { f.properties._label = f.properties[L.municipalityLabelField]; });
      return {
        units, unitLabels, munis, muniLabels, pt,
        stats: computeStats(area, units),
        byUid: new Map(units.features.map(f => [f.properties._uid, f.properties])),
      };
    })
    .catch(err => { delete cache[id]; throw err; });
  return cache[id];
}

/* ---------------------------------------------------------- map component */
class AtlasMap {
  constructor(container, handlers = {}) {
    this.handlers = handlers;
    this.hoverId = null;
    this.selectedId = null;
    this.area = null;
    this.map = new maplibregl.Map({
      container, style: BASEMAP,
      bounds: AREAS[AREA_ORDER[0]].bounds, fitBoundsOptions: { padding: 30 },
      attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false,
    });
    this.map.touchZoomRotate.disableRotation();
    this.ready = new Promise(resolve => this.map.on("load", () => { this._setup(); resolve(); }));
  }

  _setup() {
    const m = this.map;
    this._tuneBasemap();
    const below = m.getStyle().layers.find(l => l.type === "symbol")?.id;

    ["units", "munis", "unit-labels", "muni-labels", "pt"].forEach(id =>
      m.addSource(id, { type: "geojson", data: EMPTY, ...(id === "units" ? { promoteId: "_uid" } : {}) }));

    m.addLayer({ id: "units-fill", type: "fill", source: "units",
      paint: { "fill-color": ATLAS.MISSING_COLOR, "fill-opacity": 0.88 } }, below);
    m.addLayer({ id: "units-line", type: "line", source: "units",
      paint: { "line-color": "#ffffff", "line-opacity": 0.7,
               "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.2, 12, 0.7, 15, 1.2] } }, below);
    m.addLayer({ id: "munis-line", type: "line", source: "munis",
      paint: { "line-color": "#27303a", "line-opacity": 0.6,
               "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.8, 13, 1.6] } }, below);
    m.addLayer({ id: "pt-line", type: "line", source: "pt", filter: ["==", ["geometry-type"], "LineString"],
      paint: { "line-color": "#1d232b", "line-width": 1.4, "line-opacity": 0.8 } });
    m.addLayer({ id: "pt-point", type: "circle", source: "pt", filter: ["==", ["geometry-type"], "Point"],
      paint: { "circle-radius": 3, "circle-color": "#ffffff", "circle-stroke-color": "#1d232b", "circle-stroke-width": 1.2 } });
    m.addLayer({ id: "units-highlight", type: "line", source: "units",
      paint: { "line-color": "#111827",
               "line-width": ["case", ["boolean", ["feature-state", "selected"], false], 2.6,
                                      ["boolean", ["feature-state", "hover"], false], 1.6, 0] } });
    // One label point per unit (no per-tile duplicates); municipality labels
    // are added last so they win label collisions.
    m.addLayer({ id: "unit-labels", type: "symbol", source: "unit-labels", minzoom: 10.5,
      layout: { "text-field": ["get", "_label"], "text-font": ["Noto Sans Regular"],
                "text-size": ["interpolate", ["linear"], ["zoom"], 10, 10, 14, 12],
                "text-max-width": 8, "text-padding": 3,
                "symbol-sort-key": ["*", -1, ["coalesce", ["get", "_pop"], 0]] },
      paint: { "text-color": "#27303a", "text-halo-color": "rgba(255,255,255,0.9)", "text-halo-width": 1.3 } });
    m.addLayer({ id: "muni-labels", type: "symbol", source: "muni-labels",
      layout: { "text-field": ["get", "_label"], "text-font": ["Noto Sans Bold"],
                "text-size": ["interpolate", ["linear"], ["zoom"], 8, 10.5, 12, 13],
                "text-transform": "uppercase", "text-letter-spacing": 0.06, "text-padding": 6, "text-max-width": 9 },
      paint: { "text-color": "#1f2933", "text-halo-color": "rgba(255,255,255,0.92)", "text-halo-width": 1.6 } });

    m.on("mousemove", "units-fill", e => {
      const f = e.features?.[0]; if (!f) return;
      this._setHover(f.properties._uid);
      m.getCanvas().style.cursor = "pointer";
      this.handlers.hover?.(f.properties._uid, e.point);
    });
    m.on("mouseleave", "units-fill", () => {
      this._setHover(null);
      m.getCanvas().style.cursor = "";
      this.handlers.hover?.(null);
    });
    m.on("click", "units-fill", e => { const f = e.features?.[0]; if (f) this.handlers.select?.(f.properties._uid); });
  }

  /* Quieter Positron: roads, land use and buildings recede; road names only
   * at street level; village names hidden (unit labels replace them). */
  _tuneBasemap() {
    const m = this.map;
    for (const l of m.getStyle().layers) {
      const id = l.id;
      try {
        if (id === "background") m.setPaintProperty(id, "background-color", "#f4f5f3");
        else if (id === "water") m.setPaintProperty(id, "fill-color", "#dfe6ec");
        else if (id === "building") m.setPaintProperty(id, "fill-opacity", 0.3);
        else if (l.type === "fill" && /^(park|landuse|landcover)/.test(id)) m.setPaintProperty(id, "fill-opacity", 0.35);
        else if (l.type === "line" && /^(highway|tunnel|road|railway|aeroway|waterway)/.test(id)) m.setPaintProperty(id, "line-opacity", 0.45);
        else if (l.type === "symbol" && /^(highway-|road_)/.test(id)) m.setLayerZoomRange(id, 14, 24);
        else if (l.type === "symbol" && /^water/.test(id)) m.setPaintProperty(id, "text-color", "#94a3b2");
        else if (id === "label_village" || id === "label_other") m.setLayoutProperty(id, "visibility", "none");
      } catch (err) { /* layer without that property */ }
    }
  }

  /* Basemap city/town names only where the area has no municipality labels
   * of its own, so names never appear twice. */
  _basemapPlaces(visible) {
    ["label_city", "label_city_capital", "label_town"].forEach(id => {
      if (this.map.getLayer(id)) this.map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
    });
  }

  _setHover(uid) {
    if (uid === this.hoverId) return;
    if (this.hoverId != null) this.map.setFeatureState({ source: "units", id: this.hoverId }, { hover: false });
    this.hoverId = uid;
    if (uid != null) this.map.setFeatureState({ source: "units", id: uid }, { hover: true });
  }

  setSelected(uid) {
    if (this.selectedId != null) this.map.setFeatureState({ source: "units", id: this.selectedId }, { selected: false });
    this.selectedId = uid;
    if (uid != null) this.map.setFeatureState({ source: "units", id: uid }, { selected: true });
  }

  setArea(area, data, animate = true) {
    const m = this.map;
    this.hoverId = null; this.selectedId = null;
    this.area = area;
    m.getSource("units").setData(data.units);
    m.getSource("unit-labels").setData(data.unitLabels);
    m.getSource("munis").setData(data.munis || EMPTY);
    m.getSource("muni-labels").setData(data.muniLabels || EMPTY);
    m.getSource("pt").setData(data.pt || EMPTY);
    m.setLayerZoomRange("unit-labels", area.unitLabelMinZoom ?? 10.5, 24);
    this._basemapPlaces(!data.muniLabels);
    this.fitArea(animate);
  }

  fitArea(animate = true) {
    if (this.area) this.map.fitBounds(this.area.bounds, { padding: 30, duration: animate ? 900 : 0 });
  }

  setMetric(metricId) { this.map.setPaintProperty("units-fill", "fill-color", ATLAS.fillExpression(metricId)); }

  setVisible(layerIds, visible) {
    layerIds.forEach(id => this.map.getLayer(id) && this.map.setLayoutProperty(id, "visibility", visible ? "visible" : "none"));
  }
}

class AtlasControls {
  constructor(atlas) { this.atlas = atlas; }
  onAdd() {
    const el = document.createElement("div");
    el.className = "maplibregl-ctrl";
    el.innerHTML = `
      <div class="atlas-ctrl">
        <button type="button" data-a="in" title="Zoom in" aria-label="Zoom in">${icon("plus")}</button>
        <button type="button" data-a="out" title="Zoom out" aria-label="Zoom out">${icon("minus")}</button>
        <button type="button" data-a="reset" title="Reset view" aria-label="Reset view">${icon("home")}</button>
        <button type="button" data-a="fs" title="Full screen" aria-label="Toggle full screen">${icon("maximize")}</button>
      </div>`;
    el.addEventListener("click", e => {
      const a = e.target.closest("button")?.dataset.a, map = this.atlas.map;
      if (a === "in") map.zoomIn();
      else if (a === "out") map.zoomOut();
      else if (a === "reset") this.atlas.fitArea(true);
      else if (a === "fs") {
        if (document.fullscreenElement) document.exitFullscreen();
        else $("#map-wrap").requestFullscreen?.();
      }
    });
    return el;
  }
  onRemove() {}
}

/* One map plus its own label, tooltip and detail panel. */
class Pane {
  constructor(index) {
    this.index = index;
    this.areaId = null;
    this.data = null;
    this.selected = null;
    this.el = document.createElement("div");
    this.el.className = "pane";
    this.el.innerHTML = `
      <div class="pane-map"></div>
      <label class="pane-label"><span class="sr-only">Area shown in this map</span><select></select></label>
      <aside class="detail" aria-label="Selected area"></aside>
      <div class="tooltip" hidden></div>`;
    $("#maps").appendChild(this.el);
    this.atlas = new AtlasMap(this.el.querySelector(".pane-map"), {
      hover: (uid, pt) => this.hover(uid, pt),
      select: uid => this.select(uid),
    });
    this.atlas.map.addControl(new AtlasControls(this.atlas), "top-right");
    $("select", this.el).addEventListener("change", e => changeCompareArea(this.index, e.target.value));
  }
  get area() { return AREAS[this.areaId]; }

  hover(uid, point) {
    const tt = $(".tooltip", this.el);
    if (uid == null) { tt.hidden = true; return; }
    const p = this.data.byUid.get(uid); if (!p) return;
    const v = p["m_" + state.metric];
    tt.innerHTML = `<b>${esc(p._name)}</b>${p._muni ? `<span class="t-sub">${esc(p._muni)}</span>` : ""}
      <span class="t-val"><i style="background:${ATLAS.colorFor(state.metric, v)}"></i>${esc(METRICS[state.metric].short)} ${fmtMetric(state.metric, v)}</span>`;
    tt.hidden = false;
    const r = this.el.getBoundingClientRect();
    const flipX = point.x > r.width - 240, flipY = point.y > r.height - 80;
    tt.style.left = point.x + "px";
    tt.style.top = point.y + "px";
    tt.style.transform = `translate(${flipX ? "calc(-100% - 12px)" : "12px"}, ${flipY ? "calc(-100% - 12px)" : "12px"})`;
  }

  select(uid, { fly = false } = {}) {
    const p = this.data.byUid.get(uid); if (!p) return;
    this.selected = uid;
    this.atlas.setSelected(uid);
    this.renderDetail();
    markScatterSelection();
    const f = this.area.fields;
    if (fly && isNum(p[f.lon])) {
      this.atlas.map.flyTo({ center: [p[f.lon], p[f.lat]], zoom: Math.max(this.atlas.map.getZoom(), 11.5), duration: 800 });
    }
  }

  closeDetail() {
    this.selected = null;
    this.atlas.setSelected(null);
    const d = $(".detail", this.el);
    d.classList.remove("open");
    d.innerHTML = "";
    markScatterSelection();
  }

  renderDetail() {
    const area = this.area, p = this.data.byUid.get(this.selected);
    if (!p) return this.closeDetail();
    let rows = "";
    for (const g of INDICATORS) {
      const ids = g.metrics.filter(id => area.metrics[id]);
      if (!ids.length) continue;
      rows += `<tr class="grp"><th colspan="2">${esc(g.label)}</th></tr>`;
      if (g.id === "mode") {
        rows += `<tr><td colspan="2">${this.modeBlock(p)}</td></tr>`;
        if (area.metrics.pct_zero_car) rows += this.metricRow(p, "pct_zero_car");
      } else {
        rows += ids.map(id => this.metricRow(p, id)).join("");
      }
    }
    const d = $(".detail", this.el);
    d.innerHTML = `
      <div class="dt-head">
        <div><h3>${esc(p._name)}</h3><div class="sub">${esc(area.units.typeLabel)}${p._muni ? ", " + esc(p._muni) : ""}</div></div>
        <button type="button" class="icon-btn dt-close" title="Close" aria-label="Close">${icon("x")}</button>
      </div>
      <table class="dt-table">
        <tr><td>Residents</td><td class="num">${p._pop != null ? fmt(p._pop) : "n/a"}</td></tr>
        ${rows}
      </table>
      <p class="dt-foot">Bars show the value on the measure's scale; the tick is the ${esc(area.shortName)} median, weighted by residents.</p>`;
    d.classList.add("open");
    $(".dt-close", d).addEventListener("click", () => this.closeDetail());
  }

  metricRow(p, id) {
    const area = this.area, m = METRICS[id], st = this.data.stats.metrics[id], v = p["m_" + id];
    const lo = m.domain[0], hi = m.domain[1] ?? niceTicks(0, st.max).slice(-1)[0];
    const pos = x => Math.max(0, Math.min(100, 100 * (x - lo) / (hi - lo)));
    return `
      <tr class="${id === state.metric ? "cur" : ""}">
        <td>${esc(metricLabel(area, id))}
          <div class="dt-track">${isNum(v) ? `<span class="fill" style="width:${pos(v).toFixed(1)}%;background:${ATLAS.colorFor(id, v)}"></span>` : ""}${
            isNum(st.median) ? `<span class="med" style="left:${pos(st.median).toFixed(1)}%" title="Median ${fmtMetric(id, st.median)}"></span>` : ""}</div></td>
        <td class="num">${fmtMetric(id, v)}</td>
      </tr>`;
  }

  modeBlock(p) {
    const area = this.area;
    const vals = ATLAS.MODE_METRICS.filter(id => area.metrics[id]).map(id => [id, p["m_" + id]]).filter(([, v]) => isNum(v));
    let html = "";
    if (vals.length) {
      const segs = vals.map(([id, v]) => ({ label: METRICS[id].short.replace(" share", ""), v, color: METRICS[id].modeColor }));
      const sum = vals.reduce((a, [, v]) => a + v, 0);
      if (!area.metrics.pct_other && sum < 99.95) segs.push({ label: "Not specified", v: 100 - sum, color: "#d5d9de" });
      html += `<div class="mode-bar">${segs.map(s => `<span style="width:${Math.max(0, s.v)}%;background:${s.color}" title="${esc(s.label)} ${fmt(s.v, 1)}%"></span>`).join("")}</div>
        <div class="mode-legend">${segs.map(s => `<span><i style="background:${s.color}"></i>${esc(s.label)} <b class="num">${fmt(s.v, 1)}%</b></span>`).join("")}</div>`;
    } else {
      html += `<div class="dt-note">No mode shares for this ${esc(area.units.singular)}.</div>`;
    }
    if (area.sample) {
      const trips = p[area.sample.trips], parts = p[area.sample.participants];
      html += `<div class="dt-note">${isNum(trips) ? fmt(trips) : "No"} observed commuting trips, ${isNum(parts) ? fmt(parts) : "n/a"} participants</div>`;
    }
    return html;
  }
}

/* ---------------------------------------------------------------- state */
const state = {
  mode: "single",                // "single" | "compare"
  areas: [AREA_ORDER[0]],         // area ids, one per visible pane
  indicator: "sustain", metric: "tsi",
  settings: { unitLabels: true, muniLabels: true, muniLines: true, pt: true },
  scatter: { x: "access_index", y: "tsi", color: "" },   // color "" = area colour / single colour
};
const panes = [];
let switchToken = 0;

const activePanes = () => panes.slice(0, state.areas.length);
const activeAreas = () => state.areas.map(id => AREAS[id]);
/* Metrics of a group offered by every visible area. */
const sharedMetrics = g => g.metrics.filter(id => activeAreas().every(a => a.metrics[id]));

function showLoading(msg) {
  const el = $("#loading");
  el.hidden = !msg;
  if (msg) el.textContent = msg === true ? "Loading…" : msg;
}

/* --- hash: #aml/sustain/tsi  or  #compare/aml,mra/sustain/tsi --------- */
function parseHash() {
  const parts = location.hash.replace(/^#/, "").split("/");
  if (parts[0] === "compare") {
    const areas = (parts[1] || "").split(",").filter(id => AREAS[id]);
    return { mode: "compare", areas: areas.length === 2 && areas[0] !== areas[1] ? areas : defaultPair(), indicator: parts[2], metric: parts[3] };
  }
  return { mode: "single", areas: [AREAS[parts[0]] ? parts[0] : AREA_ORDER[0]], indicator: parts[1], metric: parts[2] };
}
function updateHash() {
  const head = state.mode === "compare" ? `compare/${state.areas.join(",")}` : state.areas[0];
  history.replaceState(null, "", `#${head}/${state.indicator}/${state.metric}`);
}
function defaultPair() {
  return AREA_ORDER.slice(0, 2);
}

/* --- view switching ---------------------------------------------------- */
async function setView({ mode, areas, indicator, metric, animate = true }) {
  const token = ++switchToken;
  state.mode = mode;
  state.areas = areas;
  while (panes.length < areas.length) panes.push(new Pane(panes.length));
  panes.forEach((p, i) => { p.el.hidden = i >= areas.length; });
  $("#maps").classList.toggle("compare", mode === "compare");
  document.body.classList.toggle("is-compare", mode === "compare");
  renderHeader();
  showLoading(true);

  let datas;
  try {
    datas = await Promise.all(areas.map(loadArea));
    await Promise.all(activePanes().map(p => p.atlas.ready));
  } catch (err) {
    if (token === switchToken) showLoading(`Could not load the data (${err.message}).`);
    return;
  }
  if (token !== switchToken) return;

  const groups = INDICATORS.filter(g => sharedMetrics(g).length);
  const g = groups.find(x => x.id === (indicator || state.indicator)) || groups[0];
  const ms = sharedMetrics(g);
  const wanted = metric || state.metric;
  state.indicator = g.id;
  state.metric = ms.includes(wanted) ? wanted : ms[0];
  const shared = Object.keys(METRICS).filter(id => activeAreas().every(a => a.metrics[id]));
  if (!shared.includes(state.scatter.x)) state.scatter.x = shared[0];
  if (!shared.includes(state.scatter.y)) state.scatter.y = shared[Math.min(1, shared.length - 1)];
  if (state.scatter.color && !shared.includes(state.scatter.color)) state.scatter.color = "";

  activePanes().forEach((p, i) => {
    p.areaId = areas[i];
    p.data = datas[i];
    p.closeDetail();
    p.atlas.map.resize();
    p.atlas.setArea(p.area, p.data, animate);
    p.atlas.setMetric(state.metric);
  });
  applySettings();
  renderSidebar();
  updateHash();
  showLoading(false);
}

function setIndicator(id, metric) {
  const g = INDICATORS.find(x => x.id === id);
  const ms = g ? sharedMetrics(g) : [];
  if (!ms.length) return;
  state.indicator = id;
  state.metric = ms.includes(metric) ? metric : ms[0];
  activePanes().forEach(p => { p.atlas.setMetric(state.metric); if (p.selected) p.renderDetail(); });
  renderIndicatorNav();
  renderIndicatorInfo();
  renderDistribution();
  updateHash();
}

function changeCompareArea(index, id) {
  const areas = state.areas.slice();
  const other = 1 - index;
  if (areas[other] === id) areas[other] = areas[index];   // picking the other side's area swaps them
  areas[index] = id;
  setView({ mode: "compare", areas });
}

/* --- header ------------------------------------------------------------ */
function renderHeader() {
  const compare = state.mode === "compare";
  $("#area-switch").innerHTML = AREA_ORDER.map(id => {
    const a = AREAS[id], on = !compare && state.areas[0] === id;
    return `<button type="button" class="area-tab" data-area="${id}" aria-pressed="${on}" title="${esc(a.name)}, ${esc(a.country)}">
      <span class="full">${esc(a.name)}</span><span class="short">${esc(a.shortName)}</span></button>`;
  }).join("") + (AREA_ORDER.length > 1
    ? `<button type="button" class="area-tab compare-tab" id="compare-btn" aria-pressed="${compare}" title="Show two areas side by side">${icon("columns")}<span>Compare</span></button>`
    : "");

  const areas = activeAreas();
  const about = areas.find(a => a.links.about)?.links.about;
  const github = areas.find(a => a.links.github)?.links.github;
  $("#act-about").hidden = !about; if (about) $("#act-about").href = about;
  $("#act-github").hidden = !github; if (github) $("#act-github").href = github;
  $("#act-data").hidden = !areas.some(a => a.links.downloads?.length);

  panes.forEach(p => {
    $("select", p.el).innerHTML = AREA_ORDER.map(id =>
      `<option value="${id}" ${id === state.areas[p.index] ? "selected" : ""}>${esc(AREAS[id].name)}</option>`).join("");
  });
}

function openDataDialog() {
  $("#dlg-list").innerHTML = activeAreas().filter(a => a.links.downloads?.length).map(a => `
    <h3>${esc(a.name)}</h3>
    <ul>${a.links.downloads.map(d => `<li><a href="${esc(d.href)}" download>${esc(d.label)}</a> ${esc(d.desc || "")}</li>`).join("")}</ul>`).join("");
  $("#data-dialog").showModal();
}

/* --- sidebar ----------------------------------------------------------- */
function renderSidebar() {
  renderOverview();
  renderIndicatorNav();
  renderIndicatorInfo();
  renderDistribution();
  renderSettings();
  renderScatter();
}

function renderOverview() {
  const el = $("#overview");
  if (state.mode === "single") {
    const a = activeAreas()[0], st = panes[0].data.stats;
    el.innerHTML = `
      <h2>${esc(a.name)}</h2>
      <p class="facts">${esc(a.country)}</p>
      <div class="stats">
        <div class="stat"><span class="v num">${st.n.toLocaleString("en-GB")}</span><span class="l">${esc(cap(a.units.plural))}</span></div>
        <div class="stat"><span class="v num" title="${fmt(st.pop)} residents${st.popMissing ? ` (${st.popMissing} ${esc(a.units.plural)} without a population value not included)` : ""}">${compact(st.pop)}</span><span class="l">Population</span></div>
      </div>`;
  } else {
    const rows = activePanes().map(p => {
      const st = p.data.stats, a = p.area;
      return `<tr><td><i class="key" style="background:${a.color}"></i>${esc(a.shortName)}</td>
        <td class="num">${st.n.toLocaleString("en-GB")} <span class="dim">${esc(a.units.plural)}</span></td>
        <td class="num" title="${fmt(st.pop)} residents">${compact(st.pop)}</td></tr>`;
    }).join("");
    el.innerHTML = `
      <h2>Comparing two areas</h2>
      <table class="ov-table"><thead><tr><th></th><th>Units</th><th>Population</th></tr></thead><tbody>${rows}</tbody></table>`;
  }
}

function renderIndicatorNav() {
  $("#ind-nav").innerHTML = INDICATORS.map(g => {
    const ok = sharedMetrics(g).length > 0;
    const missing = activeAreas().filter(a => !g.metrics.some(id => a.metrics[id])).map(a => a.shortName);
    const why = state.mode === "compare" && !ok ? `Not available for ${missing.join(" and ") || "both areas"}` : `Not available for ${activeAreas()[0].shortName}`;
    return `<li><button type="button" class="ind-btn" data-ind="${g.id}" aria-pressed="${g.id === state.indicator}" ${ok ? "" : `disabled title="${esc(why)}"`}>
      ${icon(g.icon)}<span>${esc(g.label)}</span>${ok ? "" : `<em>${state.mode === "compare" ? "not in both" : "n/a"}</em>`}</button></li>`;
  }).join("");
}

function legendHTML(metricId) {
  const m = METRICS[metricId];
  const { breaks, colors, domain } = ATLAS.classes(metricId);
  const n = colors.length;
  const ticks = [domain[0], ...breaks, domain[1]];
  const tickHTML = ticks.map((v, i) => v == null ? "" : `<span style="left:${(100 * i / n).toFixed(3)}%">${fmtTick(metricId, v)}</span>`).join("");
  const missingTotal = activePanes().reduce((a, p) => a + p.data.stats.metrics[metricId].missing, 0);
  const observed = activePanes().map(p => {
    const st = p.data.stats.metrics[metricId];
    return `${state.mode === "compare" ? esc(p.area.shortName) + ": " : "Range "}${fmtMetric(metricId, st.min)}–${fmtMetric(metricId, st.max)}, median ${fmtMetric(metricId, st.median)}`;
  }).join("<br>");
  return `
    <div class="legend">
      <div class="lg-title">${esc(metricLabel(activeAreas()[0], metricId))}${esc(unitSuffix(metricId))}</div>
      <div class="lg-bar">${colors.map(c => `<span style="background:${c}"></span>`).join("")}</div>
      <div class="lg-ticks num">${tickHTML}</div>
      ${missingTotal ? `<div class="lg-missing"><i style="background:${ATLAS.MISSING_COLOR}"></i>${esc(m.missingLabel || "No data")}</div>` : ""}
      <div class="lg-observed num">${observed}</div>
    </div>`;
}

function renderIndicatorInfo() {
  const g = INDICATORS.find(x => x.id === state.indicator);
  const areas = activeAreas(), m = METRICS[state.metric];
  const ms = sharedMetrics(g);
  const measures = ms.length > 1 ? `<fieldset class="measures"><legend class="sr-only">Measure</legend>${ms.map(id =>
    `<label><input type="radio" name="measure" value="${id}" ${id === state.metric ? "checked" : ""}> ${esc(METRICS[id].short)}</label>`).join("")}</fieldset>` : "";
  const methods = areas.map(a => {
    const info = a.info[g.id] || {};
    return `${areas.length > 1 ? `<h4>${esc(a.name)}</h4>` : ""}
      ${info.desc ? `<p>${esc(info.desc)}</p>` : ""}
      ${info.method ? `<p>${esc(info.method)}</p>` : ""}
      ${info.sources ? `<p class="src">Source: ${esc(info.sources)}</p>` : ""}`;
  }).join("");
  const thresholds = m.breaks.map(b => fmtTick(state.metric, b)).join(", ");
  $("#ind-info").innerHTML = `
    <h3>${esc(g.label)}</h3>
    ${measures}
    ${legendHTML(state.metric)}
    <details class="method">
      <summary>Method and sources</summary>
      ${methods}
      <p>${esc(m.comparability)}</p>
      <p class="src">Classes: fixed breaks at ${esc(thresholds)}${esc(m.unit)}, the same in every area. Grey: ${esc((m.missingLabel || "no data").toLowerCase())}.</p>
    </details>`;
  $("#map-legend").innerHTML = legendHTML(state.metric);
}

/* Compare view: share of each area's residents in every class. */
function renderDistribution() {
  const sec = $("#dist-sec");
  sec.hidden = state.mode !== "compare";
  if (sec.hidden) return;
  const id = state.metric, { colors } = ATLAS.classes(id);
  const bars = activePanes().map(p => {
    const d = residentsByClass(p.data, id);
    const segs = d.counts.map((c, i) => c ? `<span style="width:${(100 * c / d.total).toFixed(2)}%;background:${colors[i]}" title="${fmt(100 * c / d.total, 1)}% of residents"></span>` : "").join("") +
      (d.missing ? `<span style="width:${(100 * d.missing / d.total).toFixed(2)}%;background:${ATLAS.MISSING_COLOR}" title="${fmt(100 * d.missing / d.total, 1)}% of residents: ${esc((METRICS[id].missingLabel || "no data").toLowerCase())}"></span>` : "");
    return `<div class="dist-row"><span class="dist-name">${esc(p.area.shortName)}</span><div class="dist-bar">${segs}</div></div>`;
  }).join("");
  $("#dist").innerHTML = `${bars}<p class="dim small">Share of residents living in areas of each class (colours as on the map). Hover a segment for its share.</p>`;
}

const SETTINGS = [
  { key: "unitLabels", layers: ["unit-labels"], available: () => true, label: a => a.units.namesSetting },
  { key: "muniLabels", layers: ["muni-labels"], available: d => !!d.muniLabels, label: () => "Municipality names" },
  { key: "muniLines",  layers: ["munis-line"],  available: d => !!d.munis,      label: () => "Municipality boundaries" },
  { key: "pt",         layers: ["pt-line", "pt-point"], available: d => !!d.pt, label: () => "Public transport network" },
];

function renderSettings() {
  const ps = activePanes();
  const items = SETTINGS.filter(s => ps.some(p => s.available(p.data)));
  const unitLabel = state.mode === "compare" ? "Unit names" : ps[0].area.units.namesSetting;
  $("#settings").innerHTML = items.map(s => {
    const onlyIn = ps.filter(p => s.available(p.data));
    const note = state.mode === "compare" && onlyIn.length < ps.length ? ` <span class="dim">(${esc(onlyIn.map(p => p.area.shortName).join(", "))} only)</span>` : "";
    return `<label><input type="checkbox" data-setting="${s.key}" ${state.settings[s.key] ? "checked" : ""}> ${esc(s.key === "unitLabels" ? unitLabel : s.label(ps[0].area))}${note}</label>`;
  }).join("");
}

function applySettings() {
  activePanes().forEach(p => SETTINGS.forEach(s => p.atlas.setVisible(s.layers, state.settings[s.key] && s.available(p.data))));
}

/* --- scatter ----------------------------------------------------------- */
function niceTicks(min, max, count = 4) {
  if (!isNum(min) || !isNum(max)) return [0, 1];
  if (min === max) { min -= 1; max += 1; }
  const raw = (max - min) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(s => s * mag).find(s => s >= raw);
  const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(+v.toFixed(10));
  return ticks;
}

function renderScatter() {
  const ids = Object.keys(METRICS).filter(id => activeAreas().every(a => a.metrics[id]));
  const opt = sel => ids.map(id => `<option value="${id}" ${id === sel ? "selected" : ""}>${esc(METRICS[id].short)}</option>`).join("");
  $("#sc-x").innerHTML = opt(state.scatter.x);
  $("#sc-y").innerHTML = opt(state.scatter.y);
  $("#sc-c").innerHTML = `<option value="">${state.mode === "compare" ? "By area" : "Default"}</option>` + opt(state.scatter.color);
  drawScatter();
}

function drawScatter() {
  const { x, y, color: cm } = state.scatter, compare = state.mode === "compare";
  const sets = activePanes().map(p => ({
    pane: p, color: compare ? p.area.color : SINGLE_DOT,
    ps: p.data.units.features.map(f => f.properties).filter(q => isNum(q["m_" + x]) && isNum(q["m_" + y])),
  }));
  const all = sets.flatMap(s => s.ps);
  const W = 300, H = 232, M = { l: 38, r: 8, t: 8, b: 30 };
  const ext = k => [Math.min(...all.map(q => q["m_" + k])), Math.max(...all.map(q => q["m_" + k]))];
  const tx = niceTicks(...ext(x)), ty = niceTicks(...ext(y));
  const [x0, x1] = [tx[0], tx[tx.length - 1]], [y0, y1] = [ty[0], ty[ty.length - 1]];
  const X = v => M.l + (v - x0) / (x1 - x0) * (W - M.l - M.r);
  const Y = v => H - M.b - (v - y0) / (y1 - y0) * (H - M.t - M.b);
  const popMax = Math.max(1, ...all.map(q => q._pop || 0));
  const R = pop => Math.max(1.6, 8 * Math.sqrt((pop || 0) / popMax));

  const grid =
    tx.map(v => `<line x1="${X(v)}" x2="${X(v)}" y1="${M.t}" y2="${H - M.b}" stroke="#e8ebef" stroke-width=".6"/>
      <text x="${X(v)}" y="${H - M.b + 11}" font-size="8.5" text-anchor="middle" fill="#77818e">${fmtTick(x, v)}</text>`).join("") +
    ty.map(v => `<line x1="${M.l}" x2="${W - M.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="#e8ebef" stroke-width=".6"/>
      <text x="${M.l - 4}" y="${Y(v) + 3}" font-size="8.5" text-anchor="end" fill="#77818e">${fmtTick(y, v)}</text>`).join("");

  const dots = sets.flatMap(s => s.ps.map(q => ({ q, s }))).sort((a, b) => (b.q._pop || 0) - (a.q._pop || 0)).map(({ q, s }) => `
    <circle class="dot" data-pane="${s.pane.index}" data-uid="${esc(q._uid)}" cx="${X(q["m_" + x]).toFixed(1)}" cy="${Y(q["m_" + y]).toFixed(1)}"
      r="${R(q._pop).toFixed(2)}" ${cm
        ? `fill="${ATLAS.colorFor(cm, q["m_" + cm])}" fill-opacity=".9" stroke="${compare ? s.color : "#1f2328"}" stroke-opacity="${compare ? 1 : .35}" stroke-width="${compare ? 1.1 : .5}"`
        : `fill="${s.color}" fill-opacity=".45" stroke="${s.color}" stroke-opacity=".9" stroke-width=".6"`}>
      <title>${esc(q._name)}${q._muni ? ", " + esc(q._muni) : ""}</title></circle>`).join("");

  $("#scatter-svg").innerHTML = `${grid}
    <text x="${(M.l + W - M.r) / 2}" y="${H - 3}" font-size="9" text-anchor="middle" fill="#4a5462">${esc(METRICS[x].short + unitSuffix(x))}</text>
    <text x="9" y="${(M.t + H - M.b) / 2}" font-size="9" text-anchor="middle" fill="#4a5462" transform="rotate(-90 9 ${(M.t + H - M.b) / 2})">${esc(METRICS[y].short + unitSuffix(y))}</text>
    ${dots}`;
  const key = compare ? sets.map(s => `<span><i class="key" style="background:${s.color}"></i>${esc(s.pane.area.shortName)}</span>`).join(" ") + (cm ? " (outline)" : "") + " · " : "";
  const colourNote = cm ? `Fill: ${esc(METRICS[cm].short)}, same classes as the map${compare ? " for both areas" : ""}. ` : "";
  $("#scatter-note").innerHTML = `${key}${colourNote}Dot size: number of residents. ${sets.map(s => s.ps.length).reduce((a, b) => a + b, 0)} ${
    compare ? "units" : esc(sets[0].pane.area.units.plural)} with both values.`;
  markScatterSelection();
}

function markScatterSelection() {
  document.querySelectorAll("#scatter-svg .dot").forEach(el =>
    el.classList.toggle("sel", panes[+el.dataset.pane]?.selected === el.dataset.uid));
}

/* --- sidebar collapse -------------------------------------------------- */
function setCollapsed(collapsed) {
  $("#shell").classList.toggle("collapsed", collapsed);
  $("#collapse-btn").setAttribute("aria-expanded", String(!collapsed));
  requestAnimationFrame(() => activePanes().forEach(p => p.atlas.map.resize()));
}

/* --- wiring ------------------------------------------------------------ */
function init() {
  document.querySelectorAll("[data-icon]").forEach(el => { el.outerHTML = icon(el.dataset.icon); });

  $("#area-switch").addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.id === "compare-btn") {
      if (state.mode === "compare") setView({ mode: "single", areas: [state.areas[0]] });
      else setView({ mode: "compare", areas: defaultPair() });
    } else if (state.mode === "compare" || b.dataset.area !== state.areas[0]) {
      setView({ mode: "single", areas: [b.dataset.area] });
    }
  });
  $("#ind-nav").addEventListener("click", e => {
    const b = e.target.closest(".ind-btn");
    if (b && !b.disabled) setIndicator(b.dataset.ind);
  });
  $("#ind-info").addEventListener("change", e => {
    if (e.target.name === "measure") setIndicator(state.indicator, e.target.value);
  });
  $("#settings").addEventListener("change", e => {
    const key = e.target.dataset.setting; if (!key) return;
    state.settings[key] = e.target.checked;
    applySettings();
  });
  [["x", "x"], ["y", "y"], ["c", "color"]].forEach(([k, key]) => $("#sc-" + k).addEventListener("change", e => { state.scatter[key] = e.target.value; drawScatter(); }));
  $("#scatter-svg").addEventListener("click", e => {
    const d = e.target.closest(".dot");
    if (d) panes[+d.dataset.pane].select(d.dataset.uid, { fly: true });
  });
  $("#act-data").addEventListener("click", openDataDialog);
  $("#collapse-btn").addEventListener("click", () => setCollapsed(true));
  $("#expand-btn").addEventListener("click", () => setCollapsed(false));
  document.addEventListener("fullscreenchange", () => activePanes().forEach(p => p.atlas.map.resize()));
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !$("#data-dialog").open) activePanes().forEach(p => p.selected && p.closeDetail());
  });
  window.addEventListener("hashchange", () => {
    const h = parseHash();
    if (h.mode !== state.mode || h.areas.join() !== state.areas.join()) setView(h);
    else if (h.indicator !== state.indicator || h.metric !== state.metric) setIndicator(h.indicator, h.metric);
  });

  if (window.matchMedia("(max-width: 860px)").matches) setCollapsed(true);
  setView({ ...parseHash(), animate: false });
}

// For debugging from the console.
ATLAS.app = { state, panes, loadArea, setView, setIndicator, residentsByClass };

init();
})();
