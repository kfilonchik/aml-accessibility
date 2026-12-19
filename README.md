# aml-accessibility

## 1. Install Conda without sudo

For a Linux machine, **Miniforge** is a convenient option because it installs into the user home directory and uses `conda-forge`.

Download the installer:

```bash
cd ~

wget https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh
```

Run it:

```bash
bash Miniforge3-Linux-x86_64.sh
```

Use the default installation path, normally:

```text
~/miniforge3
```

Allow the installer to initialize Conda when prompted.

After installation, reload the shell configuration:

```bash
source ~/.bashrc
```

Verify the installation:

```bash
conda --version
```

Optional:

```bash
conda info
```

---

## 2. Create the r5py environment

Create a dedicated Conda environment with Python 3.11:

```bash
conda create -n r5geo python=3.11 -y
```

Activate it:

```bash
conda activate r5geo
```

Verify Python:

```bash
python --version
```

---

## 3. Install Java and geospatial dependencies

Install OpenJDK 21, JPype, and the geospatial/scientific Python stack from `conda-forge`:

```bash
conda install -c conda-forge openjdk=21 r5py jpype1 \
  geopandas pyproj proj proj-data shapely fiona gdal \
  pandas numpy pyarrow scikit-learn -y
```

This installs:

- `openjdk=21` — Java runtime required by R5/r5py
- `r5py` — Python interface to the R5 routing engine
- `jpype1` — Python-to-Java bridge
- `geopandas` — geospatial DataFrame support
- `pyproj`, `proj`, `proj-data` — coordinate reference system transformations
- `shapely` — geometric operations
- `fiona`, `gdal` — geospatial file access
- `pandas`, `numpy` — general data processing
- `pyarrow` — Parquet/Arrow support
- `scikit-learn` — clustering and other analysis utilities

---

## 4. Verify Java

Check the Java installation inside the environment:

```bash
java -version
```

Check where Java is coming from:

```bash
which java
```

It should normally point somewhere inside the Conda environment, for example:

```text
~/miniforge3/envs/r5geo/bin/java
```

You can also inspect `JAVA_HOME`:

```bash
echo $JAVA_HOME
```

If required, derive it from the Conda environment:

```bash
export JAVA_HOME="$CONDA_PREFIX"
```

---

## 5. Verify r5py

Start Python:

```bash
python
```

Then test the import:

```python
import r5py

print(r5py.__version__)
```

You can also test the main geospatial packages:

```python
import geopandas as gpd
import pandas as pd
import numpy as np
import shapely
import pyproj
import jpype

print("Environment OK")
```

Exit Python with:

```python
exit()
```

---

## 6. Check installed packages

List the packages installed in the environment:

```bash
conda list
```

To inspect only some relevant packages:

```bash
conda list | grep -E "r5py|openjdk|jpype|geopandas|gdal|pyproj"
```

---

## 7. Reusing the environment

Whenever you log in to the Linux machine, activate the environment before running the routing scripts:

```bash
conda activate r5geo
```

To leave the environment:

```bash
conda deactivate
```

---

## 8. Export the environment

To make the setup reproducible for any other person:

```bash
conda env export --no-builds > r5geo_environment.yml
```

A colleague can then recreate it with:

```bash
conda env create -f r5geo_environment.yml
```

and activate it with:

```bash
conda activate r5geo
```

For a cleaner, more portable dependency file, you can also export only explicitly requested packages:

```bash
conda env export --from-history > r5geo_environment_minimal.yml
```

---

## 9. Impedance calibration

`src/03_impedance_calibration.py` fits the sigmoid decay `f(t) = 1 / (1 + (t / x0)^k)` per mode and
mode group (walking, bicycle, bus, metro, rail, ferry, car, public transport, public transport + walking,
bus + walking, walking + bicycle) to the Census 2021 commuting durations of AML residents (INE 0012233):

```bash
conda activate r5geo
cd src
python 03_impedance_calibration.py
```

Outputs: `output/statistics/impedance_parameters.csv` (x0, k, fit statistics),
`impedance_values.csv` (f(t) per group, 0–120 min), `impedance_observed.csv` (observed vs fitted at the
census band limits) and the figures in `output/figures/`. `IMPEDANCE_X0` and `IMPEDANCE_K` in
`src/config.py` are the "Public transport" row.

### Paper maps

`src/08_paper_maps.py` draws the publication maps in the atlas style (base map, colour classes,
labels and legend box of the website) into `output/figures/`: transport networks of the AML and of
the 75 km buffer, the accessibility index (parishes and BGRI), TSI next to accessibility, and the TSI
components. Run it after 05 and 06a. The first run caches Portugal's land outline in `output/cache/`.

---

## 10. How to build and publish the website

The atlas is built as a self-contained static site in `output/website/`:

```bash
conda activate r5geo
cd src
python 06a_map_data_lisbon.py      # Lisbon data    -> output/website/data/lisbon/
python 06b_map_data_amsterdam.py   # Amsterdam data -> output/website/data/amsterdam/
python 07_map_site.py              # page, assets, docs, file check
```

Preview it locally:

```bash
cd output/website && python3 -m http.server 8000
```

Then open http://localhost:8000/aml_transit_atlas.html.

To publish it, copy the contents of `output/website/` into another repository and deploy it
as a static site (for example with Cloudflare Pages). `output/website/README.md` explains the details.

The front end source is in `src/website/`. Area-specific settings (extent, data files, field names,
available indicators, texts, downloads) are in `src/website/assets/js/areas.js`. Shared indicator
definitions and fixed class thresholds are in `src/website/assets/js/indicators.js`.
