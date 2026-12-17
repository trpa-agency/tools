#!/usr/bin/env python3
"""Build the Tahoe Open Data catalog from the ArcGIS Online Open Data group.

Hub indexes portal items, so a map service with 40 layers is one search
result. This script expands every map or feature service in the group into
one catalog entry per layer and table, read from the service's own REST
endpoint, so each layer gets its own search hit, page, and downloads.

Outputs (all under qa/data/):
  open-data-catalog.json  entries for the catalog page
  open-data-dcat.json     DCAT-US 1.1 feed, one dataset per entry
And open_data_summary.md at the repo root (PR body: counts, duplicates,
layers missing descriptions).

Downloads point at the Hub download API (csv, shapefile, geojson, kml by
item and layer), which works for public items without a Hub site in front.
Config: scripts/open_data_config.json. Stdlib only, safe for GitHub Actions.
"""
import concurrent.futures
import datetime
import html
import json
import re
import sys
import urllib.parse
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_inventory import category_for, fetch_json, log, theme_for  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "scripts" / "open_data_config.json"
OUT = ROOT / "qa" / "data" / "open-data-catalog.json"
DCAT_OUT = ROOT / "qa" / "data" / "open-data-dcat.json"
SUMMARY = ROOT / "open_data_summary.md"

SEARCH = "https://www.arcgis.com/sharing/rest/content/groups/{gid}/search"
ITEM_PAGE = "https://www.arcgis.com/home/item.html?id={id}"
HUB_DL = "https://hub.arcgis.com/api/download/v1/items/{item}/{fmt}?redirect=true&layers={layer}"
SERVICE_TYPES = {"Map Service", "Feature Service"}
# Hub formats per entry kind. Tables have no geometry, so CSV only.
FORMATS = {"layer": ["csv", "shapefile", "geojson", "kml"], "table": ["csv"]}
MIN_KEEP_RATIO = 0.7  # fail the run if the catalog shrinks this much


def plain(text, limit=None):
    """HTML description to plain text."""
    if not text:
        return ""
    t = re.sub(r"<(br|/p|/div|/li)[^>]*>", "\n", text, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"[ \t ]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t).strip()
    if limit and len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "..."
    return t


def iso(ms):
    if not ms:
        return None
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).date().isoformat()


def group_items(gid):
    items, start = [], 1
    while start > 0:
        q = urllib.parse.urlencode({"f": "json", "q": "*", "num": 100, "start": start, "sortField": "title"})
        d = fetch_json(f"{SEARCH.format(gid=gid)}?{q}")
        items += d.get("results", [])
        start = d.get("nextStart", -1)
    return items


def count_and_extent(layer_url, is_table):
    """One query returns both; tables skip the extent."""
    params = {"where": "1=1", "returnCountOnly": "true", "f": "json"}
    if not is_table:
        params.update(returnExtentOnly="true", outSR="4326")
    try:
        d = fetch_json(f"{layer_url}/query?{urllib.parse.urlencode(params)}", timeout=60, tries=2)
    except Exception as e:  # noqa: BLE001
        log(f"  count failed {layer_url}: {e}")
        return None, None
    ext = d.get("extent") or {}
    bbox = None
    if all(isinstance(ext.get(k), (int, float)) for k in ("xmin", "ymin", "xmax", "ymax")):
        bbox = [round(ext[k], 5) for k in ("xmin", "ymin", "xmax", "ymax")]
    return d.get("count"), bbox


def item_base(item):
    return {
        "collection": {"id": item["id"], "title": item["title"]},
        "tags": item.get("tags") or [],
        "credits": plain(item.get("accessInformation")),
        "license": plain(item.get("licenseInfo")),
        "item": ITEM_PAGE.format(id=item["id"]),
        "modified": iso(item.get("modified")),
    }


COLLECTION_THEMES = {}  # filled from config: item id -> theme for every entry in it


def classify(entry, folder=""):
    """Per-layer override, then collection override, then layer name, then collection title."""
    theme = (entry.pop("_theme", None) or COLLECTION_THEMES.get(entry["collection"]["id"])
             or (lambda t: None if t == "General" else t)(theme_for(entry["title"]))
             or theme_for(entry["collection"]["title"], folder))
    entry["theme"] = theme
    entry["category"] = category_for(theme, entry["title"])
    return entry


def service_entry(item, kind, url, note=""):
    """One entry for a whole item: imagery, tile services, file links."""
    e = {
        "id": item["id"],
        "title": item["title"],
        "kind": kind,
        "geometry": None,
        "description": plain(item.get("description")) or plain(item.get("snippet")),
        "descSource": "item",
        "url": url,
        "count": None,
        "extent": item.get("extent") and [round(v, 5) for pair in item["extent"] for v in pair] or None,
        "fields": [],
        "downloads": [],
        "note": note,
        **item_base(item),
    }
    return e


def expand_service(item, url, cfg):
    """Every layer and table in a map or feature service becomes an entry."""
    url = url.rstrip("/")
    single = re.search(r"/(MapServer|FeatureServer)/(\d+)$", url)
    svc_url = url[: single.start(2) - 1] if single else url
    svc = fetch_json(f"{svc_url}?f=json", timeout=60)
    caps = (svc.get("capabilities") or "").lower()
    if "query" not in caps:
        return [service_entry(item, "imagery", svc_url, "Tile or image service: view only, no downloads.")]
    detail = fetch_json(f"{svc_url}/layers?f=json", timeout=120)
    layers = [(l, False) for l in detail.get("layers", [])] + [(t, True) for t in detail.get("tables", [])]
    if single:
        layers = [(l, t) for l, t in layers if l["id"] == int(single.group(2))]
    if layers and all(l.get("type") == "Raster Layer" for l, _ in layers):
        return [service_entry(item, "imagery", svc_url, "Imagery service: view in a map or use the REST endpoint.")]
    folder = svc_url.split("/services/")[-1].split("/")[0] if "/services/" in svc_url else ""
    out = []
    for lyr, is_table in layers:
        if lyr.get("subLayerIds") or lyr.get("type") in ("Group Layer", "Raster Layer", "Annotation Layer"):
            continue
        eid = f'{item["id"]}_{lyr["id"]}'
        if eid in cfg["exclude_layers"]:
            continue
        kind = "table" if is_table else "layer"
        desc = plain(lyr.get("description"))
        geom = (lyr.get("geometryType") or "").replace("esriGeometry", "") or None
        e = {
            "id": eid,
            "title": lyr["name"],
            "kind": kind,
            "geometry": geom,
            "description": desc,
            "descSource": "layer" if desc else "none",
            "collectionSummary": plain(item.get("snippet"), 300),
            "url": f'{svc_url}/{lyr["id"]}',
            "count": None,
            "extent": None,
            "fields": [[f["name"], f.get("alias") or f["name"], f["type"].replace("esriFieldType", "")]
                       for f in lyr.get("fields") or []],
            "downloads": FORMATS[kind],
            "copyright": plain(lyr.get("copyrightText")),
            **item_base(item),
        }
        if cfg["theme_overrides"].get(eid):
            e["_theme"] = cfg["theme_overrides"][eid]
        last = (lyr.get("editingInfo") or {}).get("lastEditDate")
        if last:
            e["modified"] = iso(last)
        out.append(classify(e, folder))
    return out


def build(cfg):
    items = group_items(cfg["group_id"])
    log(f"{len(items)} items in group {cfg['group_title']}")
    entries, dupes, skipped, seen = [], [], [], {}
    for item in items:
        if item["id"] in cfg["exclude_items"]:
            continue
        url = item.get("url") or ""
        key = url.lower().rstrip("/")
        if key and key in seen:
            dupes.append((item["title"], item["id"], seen[key]))
            continue
        seen[key] = f'{item["title"]} ({item["id"]})'
        try:
            if item["type"] in SERVICE_TYPES and url:
                got = expand_service(item, url, cfg)
            elif item["type"] == "Document Link" and url:
                got = [classify(service_entry(item, "file", url, "External file download."))]
            elif url:
                got = [classify(service_entry(item, "service", url))]
            else:
                skipped.append((item["title"], item["type"], "no URL"))
                continue
        except Exception as e:  # noqa: BLE001
            skipped.append((item["title"], item["type"], str(e)[:120]))
            log(f"  FAILED {item['title']}: {e}")
            continue
        got = [g if "theme" in g else classify(g) for g in got]
        log(f"  {item['title']}: {len(got)} entries")
        entries += got

    # Record counts and WGS84 extents, in parallel against maps.trpa.org.
    queryable = [e for e in entries if e["kind"] in ("layer", "table")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = {pool.submit(count_and_extent, e["url"], e["kind"] == "table"): e for e in queryable}
        for f in concurrent.futures.as_completed(futs):
            futs[f]["count"], futs[f]["extent"] = f.result()

    for e in entries:
        if e["downloads"]:
            item_id, layer = e["id"].split("_")
            e["downloads"] = {fmt: HUB_DL.format(item=item_id, fmt=fmt, layer=layer) for fmt in e["downloads"]}
        else:
            e["downloads"] = {}
    entries.sort(key=lambda e: (e["collection"]["title"].lower(), e["title"].lower()))
    return items, entries, dupes, skipped


def dcat(entries, cfg, generated):
    def dist(e):
        out = [{"@type": "dcat:Distribution", "title": fmt.upper() if fmt != "shapefile" else "Shapefile",
                "format": fmt, "downloadURL": url} for fmt, url in e["downloads"].items()]
        out.append({"@type": "dcat:Distribution", "title": "ArcGIS REST endpoint",
                    "format": "Esri REST", "accessURL": e["url"]})
        return out

    def ds(e):
        d = {
            "@type": "dcat:Dataset",
            "identifier": f'{cfg["page_url"]}#/d/{e["id"]}',
            "title": e["title"] if e["kind"] in ("imagery", "file", "service")
            else f'{e["title"]} ({e["collection"]["title"]})',
            "description": e["description"] or e.get("collectionSummary") or e["title"],
            "keyword": e["tags"] or [e["theme"]],
            "modified": e["modified"] or generated[:10],
            "publisher": {"@type": "org:Organization", "name": cfg["publisher"]},
            "contactPoint": {"@type": "vcard:Contact", "fn": cfg["contact_name"],
                             "hasEmail": f'mailto:{cfg["contact_email"]}'},
            "accessLevel": "public",
            "landingPage": f'{cfg["page_url"]}#/d/{e["id"]}',
            "theme": [e["category"]],
            "distribution": dist(e),
        }
        if e["extent"]:
            d["spatial"] = ",".join(str(v) for v in e["extent"])
        return d

    return {
        "@context": "https://project-open-data.cio.gov/v1.1/schema/catalog.jsonld",
        "@type": "dcat:Catalog",
        "conformsTo": "https://project-open-data.cio.gov/v1.1/schema",
        "describedBy": "https://project-open-data.cio.gov/v1.1/schema/catalog.json",
        "dataset": [ds(e) for e in entries],
    }


def summary(items, entries, dupes, skipped, prev_n):
    kinds = Counter(e["kind"] for e in entries)
    nodesc = [e for e in entries if e["kind"] in ("layer", "table") and e["descSource"] == "none"]
    lines = [
        "## Tahoe Open Data catalog refresh", "",
        f"- {len(items)} items in the Open Data group expand to **{len(entries)} catalog entries** "
        f"(previous run: {prev_n if prev_n is not None else 'none'}).",
        "- " + ", ".join(f"{n} {k}" for k, n in kinds.most_common()),
        f"- {len(nodesc)} layers and tables have no layer description in the service.", "",
    ]
    if dupes:
        lines += ["### Duplicate items (same service URL, second one skipped)", ""]
        lines += [f"- {t} (`{i}`) duplicates {other}" for t, i, other in dupes] + [""]
    if skipped:
        lines += ["### Items skipped", ""] + [f"- {t} ({ty}): {why}" for t, ty, why in skipped] + [""]
    if nodesc:
        by = Counter(e["collection"]["title"] for e in nodesc)
        lines += ["### Missing layer descriptions by service", ""]
        lines += [f"- {svc}: {n}" for svc, n in by.most_common()] + [""]
    return "\n".join(lines)


def main():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    COLLECTION_THEMES.update(cfg.get("collection_themes", {}))
    prev_n = None
    if OUT.exists():
        prev_n = len(json.loads(OUT.read_text(encoding="utf-8")).get("entries", []))
    items, entries, dupes, skipped = build(cfg)
    if prev_n and len(entries) < prev_n * MIN_KEEP_RATIO:
        log(f"ABORT: {len(entries)} entries vs {prev_n} last run; keeping the previous catalog.")
        sys.exit(1)
    generated = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    payload = {"generated": generated, "group": {"id": cfg["group_id"], "title": cfg["group_title"]},
               "entries": entries}
    # "generated" on its own first line so the workflow's diff can ignore it.
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(body.replace(',"group"', ',\n"group"', 1), encoding="utf-8")
    DCAT_OUT.write_text(json.dumps(dcat(entries, cfg, generated), ensure_ascii=False, indent=1), encoding="utf-8")
    SUMMARY.write_text(summary(items, entries, dupes, skipped, prev_n), encoding="utf-8")
    log(f"Wrote {len(entries)} entries to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
