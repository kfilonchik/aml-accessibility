"""
06_map_site.py

Builds the ENHANCE atlas website in output/website/: a self-contained static
site that can be copied as-is into another repository and published (GitHub
Pages, Netlify, any static web server). Run after the data scripts:

  05a_map_data_lisbon.py      -> output/website/data/lisbon/
  05b_map_data_amsterdam.py   -> output/website/data/amsterdam/
  06_map_site.py              -> page, assets, docs (this script)

Steps
  1. copies the front end from src/website/ (aml_transit_atlas.html, index.html redirect, assets/, README.md);
  2. copies the methodological report linked by ABOUT into docs/;
  3. adds .nojekyll (GitHub Pages serves the folder unchanged);
  4. checks that every data file the area configuration
     (assets/js/areas.js) refers to exists, so the published site has no
     dead layers or download links.

Resulting layout:
  output/website/
    aml_transit_atlas.html    the atlas
    index.html                redirect to the atlas
    README.md
    .nojekyll
    assets/css/atlas.css
    assets/js/indicators.js   shared indicators, palettes, thresholds
    assets/js/areas.js        one configuration per metropolitan area
    assets/js/app.js          shared application (single + compare view)
    data/lisbon/...           from 05a
    data/amsterdam/...        from 05b
    docs/AML_accessibility_methodological_report.pdf
"""

from __future__ import annotations

import re
from pathlib import Path
from shutil import copyfile, copytree

from config import REPORT_PDF, WEBSITE_DIR

SITE_SRC = Path(__file__).parent / "website"


def referenced_files(areas_js: Path) -> list[str]:
    """Relative paths quoted in areas.js that point into data/ or docs/."""
    text = areas_js.read_text(encoding="utf-8")
    return sorted(set(re.findall(r'"((?:data|docs)/[^"]+)"', text)))


def main() -> None:
    print("=" * 78)
    print("06  Build the ENHANCE atlas website")
    print("=" * 78)

    print(f"\n[1] Front end: {SITE_SRC} -> {WEBSITE_DIR}")
    copytree(SITE_SRC, WEBSITE_DIR, dirs_exist_ok=True)

    print("\n[2] Docs")
    docs = WEBSITE_DIR / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    if REPORT_PDF.is_file():
        copyfile(REPORT_PDF, docs / REPORT_PDF.name)
        print(f"  Saved {docs / REPORT_PDF.name}")
    else:
        print(f"  WARNING: {REPORT_PDF} not found")

    (WEBSITE_DIR / ".nojekyll").touch()

    print("\n[3] Checking files referenced by assets/js/areas.js …")
    missing = [rel for rel in referenced_files(WEBSITE_DIR / "assets" / "js" / "areas.js")
               if not (WEBSITE_DIR / rel).is_file()]
    for rel in referenced_files(WEBSITE_DIR / "assets" / "js" / "areas.js"):
        print(f"  {'MISSING' if rel in missing else 'ok     '} {rel}")
    if missing:
        print("\n  WARNING: run 05a_map_data_lisbon.py / 05b_map_data_amsterdam.py to create the missing files.")

    print(f"\nWebsite ready: {WEBSITE_DIR}")
    print(f"Preview:  cd {WEBSITE_DIR} && python3 -m http.server 8000  ->  http://localhost:8000/aml_transit_atlas.html")


if __name__ == "__main__":
    main()
