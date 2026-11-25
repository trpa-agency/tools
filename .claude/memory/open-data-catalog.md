---
name: open-data-catalog
description: "qa/data/open-data.html is a proof of concept for replacing the tahoeopendata.org Hub site: scripts/build_open_data_catalog.py expands every item in the AGOL Open Data group (bfbac53a...) into one entry per layer and table; downloads use the Hub download API; weekly workflow opens a PR"
metadata:
  type: project
---

Built Nov. 24, 2026 because Hub search indexes portal items, so a multi-layer map service (Tahoe Monitoring Data has 95 layers and tables) is one search result and its sublayers cannot be found.

- **Source:** AGOL group `bfbac53ad2ff446695f57d48460427e4` ("Open Data", owner TRPA_ADMIN), 28 items on Nov. 24, 2026, mostly maps.trpa.org MapServers. The tahoeopendata.org DCAT feed lists 206 datasets because the Hub site draws on more than this group.
- **Build:** `scripts/build_open_data_catalog.py` (stdlib, imports `theme_for`, `category_for`, and `fetch_json` from build_inventory.py) reads each service's `/layers?f=json` and runs one count plus WGS84 extent query per layer. Writes `qa/data/open-data-catalog.json` and the DCAT-US 1.1 feed `qa/data/open-data-dcat.json`. Entry ids are `{itemId}_{layerId}`, the same as Hub dataset ids. 284 entries, about 40 seconds.
- **Config:** `scripts/open_data_config.json`. `collection_themes` overrides the theme for a whole item; it is needed because the inventory keyword `dem` matches "Demographics" as Imagery & Elevation. That bug also affects the Data Inventory.
- **Downloads:** `hub.arcgis.com/api/download/v1/items/{item}/{fmt}?redirect=true&layers={n}` works for public items without a Hub site in front. It supports csv, shapefile, geojson, and kml (no file geodatabase); tables get CSV only.
- **Preview:** MapServer layers render as a MapImageLayer sublayer, because many maps.trpa.org layers hide the Shape field and a FeatureLayer gets no geometry. maps.trpa.org sends CORS headers for trpa-agency.github.io.
- **Workflow:** `.github/workflows/refresh-open-data.yml` runs Mondays and opens a PR when the catalog changes. The PR body (`open_data_summary.md`, gitignored) lists duplicate items and layers missing descriptions.

**Findings on Nov. 24, 2026:**
- 179 of 271 layers and tables have no layer description in their service.
- "Tahoe Recreation Data" and "Tahoe Recreation" are two items for the same service.
- The Parcels description says the data contains owner names and is not available for public download, but the public layer has no owner fields and Hub serves it.

**Not built yet:** static per-dataset pages for search engines (detail views are hash routes with JSON-LD injected by script), a redirect plan for tahoeopendata.org URLs, and a move to data.trpa.gov.

**How to apply:** change the catalog through the config, not hand edits to the JSON. Fix descriptions in the source map documents, not here. Related: [[trpa-tools-site]], [[qa-gate]], [[internal-cors-issue]].
