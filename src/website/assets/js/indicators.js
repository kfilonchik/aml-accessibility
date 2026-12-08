/* ENHANCE atlas — shared indicator registry.
 *
 * Everything here is independent of the metropolitan area: indicator
 * groups, metric definitions, colour palettes and FIXED class thresholds.
 * Because thresholds are fixed (not quantiles computed per area), a given
 * colour always encodes the same numerical range in every area — the
 * precondition for a future side-by-side "Compare cities" view, which can
 * reuse ATLAS.classes() / ATLAS.fillExpression() for both maps and draw a
 * single shared legend.
 *
 * Which metrics an area actually has, and which source field feeds each one,
 * is declared per area in areas.js.
 *
 * Palettes: ColorBrewer (colourblind-safe variants).
 */
window.ATLAS = window.ATLAS || {};

ATLAS.MISSING_COLOR = "#c4c8ce";   // neutral grey, distinct from the lightest class colour

const PAL = {
  RdBu8:   ["#b2182b","#d6604d","#f4a582","#fddbc7","#d1e5f0","#92c5de","#4393c3","#2166ac"],
  BuPu9:   ["#f7fcfd","#e0ecf4","#bfd3e6","#9ebcda","#8c96c6","#8c6bb1","#88419d","#810f7c","#4d004b"],
  BuPu8:   ["#e0ecf4","#bfd3e6","#9ebcda","#8c96c6","#8c6bb1","#88419d","#810f7c","#4d004b"],
  YlOrRd9: ["#ffffcc","#ffeda0","#fed976","#feb24c","#fd8d3c","#fc4e2a","#e31a1c","#bd0026","#800026"],
  OrRd8:   ["#fff7ec","#fee8c8","#fdd49e","#fdbb84","#fc8d59","#ef6548","#d7301f","#990000"],
  Blues8:  ["#f7fbff","#deebf7","#c6dbef","#9ecae1","#6baed6","#4292c6","#2171b5","#084594"],
  Greens8: ["#f7fcf5","#e5f5e0","#c7e9c0","#a1d99b","#74c476","#41ab5d","#238b45","#005a32"],
  Purples6:["#f2f0f7","#dadaeb","#bcbddc","#9e9ac8","#756bb1","#54278f"],
  BuGn8:   ["#f7fcfd","#e5f5f9","#ccece6","#99d8c9","#66c2a4","#41ae76","#238b45","#005824"],
};

// Shared caveat: the user-facing statement of how far values can be compared
// across areas. Kept next to the metric so a compare view can surface it.
const CMP_INDEX = "Both areas use a 0–100 scale and the same classes, but each index is rescaled within its own region and built from different data. Compare positions within a region rather than values between regions.";
const CMP_SHARE = "Same classes in both areas, but the data sources differ, so treat differences between regions as indicative.";
const CMP_REGIONAL = "Defined differently in each region, so not comparable between areas.";

/* Metric definitions.
 *   domain   : [min, max] of the scale the classes are drawn on (max may be
 *              null = open-ended last class)
 *   breaks   : fixed class boundaries (n breaks -> n+1 classes)
 *   palette  : n+1 colours, low -> high value
 *   better   : "high" | "low" — direction of the desirable outcome (for text only)
 */
ATLAS.METRICS = {
  tsi: {
    label: "Travel Sustainability Index", short: "TSI", unit: "", digits: 1,
    domain: [0, 100], breaks: [12.5, 25, 37.5, 50, 62.5, 75, 87.5], palette: PAL.RdBu8,
    better: "high", comparability: CMP_INDEX,
  },
  access_index: {
    label: "Accessibility index (0–100)", short: "Accessibility index", unit: "", digits: 1,
    domain: [0, 100], breaks: [10, 20, 30, 40, 50, 60, 70, 80], palette: PAL.BuPu9,
    better: "high", comparability: CMP_INDEX,
  },
  access_raw: {
    label: "Accessible population (before normalisation)", short: "Accessible population", unit: "", digits: 0, compact: true,
    domain: [0, null], breaks: [50000, 100000, 200000, 300000, 400000, 500000, 600000], palette: PAL.BuPu8,
    better: "high", comparability: CMP_REGIONAL,
  },
  tt_10: {
    label: "Time to reach 10% of the population", short: "Time to 10% of pop.", unit: " min", digits: 0,
    domain: [0, 120], breaks: [40, 50, 60, 70, 80, 90, 100, 110], palette: PAL.YlOrRd9,
    better: "low", missingLabel: "Not reached within 120 min", comparability: CMP_REGIONAL,
  },
  tt_25: {
    label: "Time to reach 25% of the population", short: "Time to 25% of pop.", unit: " min", digits: 0,
    domain: [0, 120], breaks: [40, 50, 60, 70, 80, 90, 100, 110], palette: PAL.YlOrRd9,
    better: "low", missingLabel: "Not reached within 120 min", comparability: CMP_REGIONAL,
  },
  tt_50: {
    label: "Time to reach 50% of the population", short: "Time to 50% of pop.", unit: " min", digits: 0,
    domain: [0, 120], breaks: [40, 50, 60, 70, 80, 90, 100, 110], palette: PAL.YlOrRd9,
    better: "low", missingLabel: "Not reached within 120 min", comparability: CMP_REGIONAL,
  },
  pct_pt: {
    label: "Public transport share", short: "PT share", unit: "%", digits: 1,
    domain: [0, 100], breaks: [5, 10, 15, 20, 25, 30, 40], palette: PAL.Blues8,
    better: "high", comparability: CMP_SHARE, modeColor: "#2171b5",
  },
  pct_car: {
    label: "Car share (car dependency)", short: "Car share", unit: "%", digits: 1,
    domain: [0, 100], breaks: [20, 30, 40, 50, 60, 70, 80], palette: PAL.OrRd8,
    better: "low", comparability: CMP_SHARE, modeColor: "#d7301f",
  },
  pct_active: {
    label: "Active travel share (walk + bike)", short: "Active share", unit: "%", digits: 1,
    domain: [0, 100], breaks: [5, 10, 15, 20, 30, 40, 50], palette: PAL.Greens8,
    better: "high", comparability: CMP_SHARE, modeColor: "#238b45",
  },
  pct_other: {
    label: "Other modes share", short: "Other modes", unit: "%", digits: 1,
    domain: [0, 100], breaks: [2.5, 5, 10, 15, 20], palette: PAL.Purples6,
    better: null, comparability: CMP_SHARE, modeColor: "#8c8fa3",
  },
  pct_zero_car: {
    label: "Households without a car", short: "No-car households", unit: "%", digits: 1,
    domain: [0, 100], breaks: [10, 20, 30, 40, 50, 60, 70], palette: PAL.BuGn8,
    better: "high", comparability: CMP_SHARE,
  },
};

/* Indicator groups shown under "Explore indicators". An area offers a group
 * when it provides at least one of its metrics. */
ATLAS.INDICATORS = [
  { id: "sustain", label: "Sustainability",                 icon: "leaf",  metrics: ["tsi"] },
  { id: "access",  label: "Public Transport Accessibility", icon: "tram",  metrics: ["access_index", "access_raw"] },
  { id: "time",    label: "Travel Time",                    icon: "clock", metrics: ["tt_10", "tt_25", "tt_50"] },
  { id: "mode",    label: "Modal Split",                    icon: "pie",   metrics: ["pct_pt", "pct_car", "pct_active", "pct_other", "pct_zero_car"] },
];

/* Modes drawn in the stacked mode-share bar of the detail panel. */
ATLAS.MODE_METRICS = ["pct_pt", "pct_car", "pct_active", "pct_other"];

/* Classes of a metric: shared by map fill, legend and scatter colours. */
ATLAS.classes = function (metricId) {
  const m = ATLAS.METRICS[metricId];
  return { breaks: m.breaks, colors: m.palette, domain: m.domain };
};

ATLAS.colorFor = function (metricId, v) {
  if (typeof v !== "number" || !Number.isFinite(v)) return ATLAS.MISSING_COLOR;
  const { breaks, colors } = ATLAS.classes(metricId);
  let i = 0;
  while (i < breaks.length && v >= breaks[i]) i++;
  return colors[i];
};

/* MapLibre fill-color expression. Features carry normalised values as
 * properties "m_<metricId>" (see app.js normalise()). */
ATLAS.fillExpression = function (metricId) {
  const prop = "m_" + metricId;
  const { breaks, colors } = ATLAS.classes(metricId);
  const step = ["step", ["get", prop], colors[0]];
  breaks.forEach((b, i) => step.push(b, colors[i + 1]));
  return ["case", ["==", ["typeof", ["get", prop]], "number"], step, ATLAS.MISSING_COLOR];
};
