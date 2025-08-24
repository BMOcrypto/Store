#!/usr/bin/env python3
import os, json, csv, datetime, urllib.request, urllib.error, io

ROOT = os.path.dirname(os.path.dirname(__file__))
DATA = os.path.join(ROOT, "data")
FEEDS_PATH = os.path.join(DATA, "feeds.json")
OUT_PRODUCTS = os.path.join(DATA, "products.csv")

def fetch_url(url: str) -> bytes:
    if url.startswith("http://") or url.startswith("https://"):
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.read()
    # treat as local path relative to repo root
    path = os.path.join(os.path.dirname(ROOT), url) if url.startswith("site/") else url
    with open(path, "rb") as f:
        return f.read()

def normalize_item(item: dict, mapping: dict) -> dict:
    row = {}
    for out_field, in_field in mapping.items():
        val = item
        for part in in_field.split("."):
            if isinstance(val, dict):
                val = val.get(part, "")
            else:
                val = ""
        if out_field == "price":
            try:
                val = f"{float(val):.2f}"
            except Exception:
                val = "0.00"
        elif out_field == "tags":
            if isinstance(val, list):
                val = ",".join(str(x) for x in val)
            else:
                val = str(val)
        row[out_field] = val
    return row

def main():
    with open(FEEDS_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    today = datetime.date.today().isoformat()
    rows = []
    for src in cfg.get("sources", []):
        if src.get("status","active") != "active":
            continue
        typ = src.get("type","json")
        url = src["url"]
        mapping = src["mapping"]
        raw = fetch_url(url)
        if typ == "json":
            data = json.loads(raw.decode("utf-8"))
            items = data if isinstance(data, list) else data.get("items", [])
        elif typ == "csv":
            text = raw.decode("utf-8", errors="replace")
            import csv as _csv
            reader = _csv.DictReader(io.StringIO(text))
            items = list(reader)
        else:
            print(f"Unknown feed type: {typ}")
            continue
        for it in items:
            row = normalize_item(it, mapping)
            row.setdefault("status","active")
            row.setdefault("publish_date", today if src.get("default_publish_date")=="today" else src.get("default_publish_date","1970-01-01"))
            # ensure required fields exist
            row.setdefault("sku", row.get("title","")[:8].upper().replace(" ","-"))
            rows.append(row)

    # write CSV header consistently
    header = ["sku","title","description","price","thumbnail_url","product_url","tags","status","publish_date"]
    os.makedirs(DATA, exist_ok=True)
    with open(OUT_PRODUCTS, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k,"") for k in header})
    print(f"Wrote {len(rows)} products to data/products.csv")

if __name__ == "__main__":
    main()
