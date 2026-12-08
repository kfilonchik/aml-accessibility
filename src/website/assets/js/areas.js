/* ENHANCE atlas — metropolitan area configurations.
 *
 * One entry per study area. Everything area-specific lives here (terminology,
 * map extent, data files, field names, which indicators exist, methodology
 * text, links); app.js and indicators.js are shared by all areas.
 *
 * To add an area: write its data to data/<name>/ (a 05x script), add an entry
 * below and list its id in ATLAS.AREA_ORDER. Fields:
 *   layers.units              polygon GeoJSON, one feature per geographical unit
 *   layers.municipalities     optional polygon GeoJSON (boundaries)
 *   layers.municipalityLabels optional point GeoJSON (names)
 *   layers.ptInfrastructure   optional point/line GeoJSON (PT network)
 *   color                     fixed colour of the area in comparison charts
 *   fields                    source field names for id/name/population/label point
 *   metrics                   metricId (indicators.js) -> {field, scale?, label?}
 *                             only metrics listed here are offered for the area
 *   info                      per indicator group: description, method, sources
 */
window.ATLAS = window.ATLAS || {};

ATLAS.AREA_ORDER = ["aml", "mra"];

ATLAS.AREAS = {

  /* ---------------------------------------------------------------- Lisbon */
  aml: {
    id: "aml",
    name: "Lisbon Metropolitan Area",
    shortName: "Lisbon",
    country: "Portugal",
    color: "#2f6fb0",        // identifies the area in comparison charts
    units: { singular: "parish", plural: "parishes", typeLabel: "Parish", namesSetting: "Parish names" },
    bounds: [[-9.50052661, 38.40907442], [-8.49097213, 39.06471838]],
    unitLabelMinZoom: 10.5,
    layers: {
      units: "data/lisbon/parishes.geojson",
      municipalities: "data/lisbon/municipalities.geojson",
      municipalityLabels: "data/lisbon/municipality_labels.geojson",
      municipalityLabelField: "Municipality",
      ptInfrastructure: null,
    },
    fields: { id: "Dicofre", name: "Freguesia", municipality: "Municipality", population: "N_INDIVIDUOS", lon: "lon", lat: "lat" },
    metrics: {
      tsi:          { field: "TSI" },
      access_index: { field: "access_raw_normalized" },
      access_raw:   { field: "access_raw", label: "Weighted accessible population (before normalisation)" },
      tt_10:        { field: "time_to_pop_10" },
      tt_25:        { field: "time_to_pop_25" },
      tt_50:        { field: "time_to_pop_50" },
      pct_pt:       { field: "pct_pt" },
      pct_car:      { field: "pct_car", label: "Car share (driver + passenger)" },
      pct_active:   { field: "pct_active" },
      pct_zero_car: { field: "pct_zero_car", label: "Zero-car ownership" },
    },
    sample: null,
    scatter: { x: "access_index", y: "tsi" },
    info: {
      sustain: {
        desc: "Adapted Travel Sustainability Index: active + public transport + zero-car-ownership shares versus car share, min–max normalised 0–100 across AML parishes.",
        method: "Computed per parish from commuting mode shares and car ownership, then min–max normalised to 0–100 across the 2024 AML parishes. Higher values indicate more sustainable travel patterns.",
        sources: "INE Census 2021 journey-to-work/study data; pipeline script 01_sustainability_index.py.",
      },
      access: {
        desc: "Population reachable by public transport and walking, weighted by travel time, then min–max normalised 0–100 across AML BGRI origins and averaged by parish using origin population weights. Destinations include the AML and a 75 km buffer.",
        method: "Transit + walk travel-time matrix between BGRI 2021 cells (r5py, weekday departures from 08:00 within a 120-min window; maximum trip 120 min, walking ≤45 min). Destination population weighted by the decay S(t) = 1 / (1 + (t / 37.72)^3.13). Parish values are population-weighted means of their BGRI cells (2016→2024 parish conversion).",
        sources: "INE BGRI 2021 population; GTFS feeds of Metro, CP, Fertagus, Transtejo/Soflusa, Carris Metropolitana, Carris, MTS, MobiCascais and TCB; OpenStreetMap; pipeline scripts 03_travel_time_matrices.py and 04_accessibility_metric.py.",
      },
      time: {
        desc: "Minutes needed by transit + walk to reach the given share of the total AML + 75 km buffer population, summing destination population in ascending travel-time order.",
        method: "Per BGRI origin (08:00 weekday departure), destination population is accumulated by travel time until 10%, 25% or 50% of the AML + buffer population is reached; parish values are population-weighted means of their BGRI cells. Grey = that share is not reached within the 120-min cap.",
        sources: "Travel-time matrices from 03_travel_time_matrices.py; INE BGRI 2021 population; pipeline script 05_webmap_data.py.",
      },
      mode: {
        desc: "Share of commuters whose main mode is each category, per parish (journey to work/study).",
        method: "Main-mode shares of commuting trips per parish. Car = driver + passenger; active = walking + cycling. Zero-car ownership is the share of households without a car.",
        sources: "INE Census 2021 journey-to-work/study data; pipeline script 01_sustainability_index.py.",
      },
    },
    links: {
      about: "docs/AML_accessibility_methodological_report.pdf",
      github: "https://github.com/kfilonchik/aml-accessibility",
      downloads: [
        { label: "GeoJSON", desc: "Parish layer with all indicators", href: "data/lisbon/parishes.geojson" },
        { label: "CSV", desc: "Parish indicator table", href: "data/lisbon/AML_accessibility_parishes.csv" },
      ],
    },
  },

  /* ------------------------------------------------------------- Amsterdam */
  mra: {
    id: "mra",
    name: "Amsterdam Metropolitan Area",
    shortName: "Amsterdam",
    country: "Netherlands",
    color: "#d0702a",
    units: { singular: "postcode area", plural: "postcode areas", typeLabel: "Postcode area (PC4)", namesSetting: "Postcode labels" },
    bounds: [[4.435139, 52.165929], [5.60587, 52.692186]],
    unitLabelMinZoom: 11.5,
    layers: {
      units: "data/amsterdam/postcodes.geojson",
      municipalities: null,          // not part of the delivered dataset
      municipalityLabels: null,
      ptInfrastructure: null,
    },
    fields: { id: "postcode", name: null, namePrefix: "Postcode ", municipality: null, population: "Total_residence", lon: "lon", lat: "lat" },
    // Total_residence carries a negative code (-99997) instead of a count for
    // some areas; such values are shown as "not available".
    populationValidMin: 0,
    metrics: {
      tsi:          { field: "TSI_index_0_100" },
      access_index: { field: "MRA_access_to_population_index_0_100", label: "Population accessibility index (0–100)" },
      access_raw:   { field: "MRA_access_to_population", label: "Population accessibility (before normalisation)" },
      pct_pt:       { field: "prop_PT_trips", scale: 100 },
      pct_car:      { field: "prop_car_trips", scale: 100 },
      pct_active:   { field: "prop_AT_trips", scale: 100 },
      pct_other:    { field: "prop_others_trips", scale: 100 },
      pct_zero_car: { field: "prop_household_without_car", scale: 100 },
    },
    sample: { participants: "number_of_participants", trips: "number_of_commuting_trips" },
    scatter: { x: "access_index", y: "tsi" },
    info: {
      sustain: {
        desc: "The final Travel Sustainability Index (TSI) per four-digit postcode area, rescaled to a range of 0–100.",
        method: "Field TSI_index_0_100 of the delivered dataset, shown as delivered. The index relates to observed travel behaviour and household car ownership of residents of each postcode area.",
        sources: "TSI_ACCESS_index_MRA_NL dataset (PC4, Amersfoort / RD New).",
      },
      access: {
        desc: "Population accessibility per postcode area: the population accessibility index rescaled to 0–100, and the original calculated value before normalisation.",
        method: "Fields MRA_access_to_population_index_0_100 (rescaled to 0–100) and MRA_access_to_population (original calculated value, before normalisation), shown as delivered.",
        sources: "TSI_ACCESS_index_MRA_NL dataset (PC4, Amersfoort / RD New).",
      },
      mode: {
        desc: "Proportion of commuting trips by car, public transport (bus, tram, metro and train), active travel (walking and cycling) and other modes, made by participants residing in each postcode area; plus the proportion of households without a car.",
        method: "Fields prop_car_trips, prop_PT_trips, prop_AT_trips, prop_others_trips and prop_household_without_car, shown as percentages (proportion × 100). Shares are based on observed commuting trips; the number of participants and trips per area is shown in the area details.",
        sources: "TSI_ACCESS_index_MRA_NL dataset (PC4, Amersfoort / RD New).",
      },
    },
    links: {
      about: null,
      github: null,
      downloads: [
        { label: "GeoJSON", desc: "Original postcode dataset (EPSG:28992)", href: "data/amsterdam/TSI_ACCESS_index_MRA_NL.geojson" },
        { label: "CSV", desc: "Postcode attribute table", href: "data/amsterdam/MRA_TSI_access_postcodes.csv" },
      ],
    },
  },
};
