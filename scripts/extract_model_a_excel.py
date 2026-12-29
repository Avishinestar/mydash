"""
Extracts and normalizes India_300_Custom_Indices_ModelA_NSE_Production_v2.xlsx
into data/custom_indices_model_a.json using Python stdlib only (no openpyxl needed).
"""

import argparse
import json
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

DEFAULT_XLSX = r"C:\Users\COPA1\Downloads\India_300_Custom_Indices_ModelA_NSE_Production_v2.xlsx"
DEFAULT_OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "custom_indices_model_a.json")

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _to_float(val, default=0.0):
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _to_int(val, default=0):
    if val is None or val == "":
        return default
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return default


def load_xlsx_sheets(path: str) -> dict:
    with zipfile.ZipFile(path) as z:
        sst = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                sst.append("".join(t.text or "" for t in si.findall(".//m:t", NS)))

        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rmap = {r.attrib["Id"]: r.attrib["Target"] for r in rels}

        sheets = {}
        for s in wb.findall(".//m:sheet", NS):
            name = s.attrib["name"]
            rid = s.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = rmap[rid].lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target
            root = ET.fromstring(z.read(target))
            rows = []
            for row in root.findall(".//m:sheetData/m:row", NS):
                rvals = {}
                for c in row.findall("m:c", NS):
                    col = re.sub(r"[0-9]", "", c.attrib.get("r", ""))
                    ct = c.attrib.get("t", "")
                    v = c.find("m:v", NS)
                    is_el = c.find("m:is", NS)
                    val = None
                    if ct == "s" and v is not None:
                        val = sst[int(v.text)]
                    elif ct == "inlineStr" and is_el is not None:
                        val = "".join(x.text or "" for x in is_el.findall(".//m:t", NS))
                    elif ct == "b" and v is not None:
                        val = v.text == "1"
                    elif v is not None:
                        val = v.text
                    rvals[col] = val
                rows.append(rvals)
            sheets[name] = rows
        return sheets


def extract(xlsx_path: str, out_path: str) -> dict:
    sheets = load_xlsx_sheets(xlsx_path)

    # 1. Methodology & Guide
    methodology = []
    for r in sheets["Methodology & Guide"][3:]:
        pillar = (r.get("A") or "").strip()
        if pillar:
            methodology.append({
                "pillar": pillar,
                "formula": (r.get("B") or "").strip(),
                "note": (r.get("C") or "").strip(),
            })

    # 2. 300 Indices Summary
    indices = []
    by_name = {}
    for r in sheets["300 Indices Summary"][1:]:
        name = (r.get("E") or "").strip()
        if not name:
            continue
        item = {
            "sr_no": _to_int(r.get("A")),
            "wave": (r.get("B") or "").strip(),
            "sector": (r.get("C") or "").strip(),
            "industry": (r.get("D") or "").strip(),
            "name": name,
            "ref_total_stocks": _to_int(r.get("F")),
            "ref_fo_stocks": _to_int(r.get("G")),
            "ref_fo_weight": round(_to_float(r.get("H")), 6),
            "ref_total_ff_mcap": round(_to_float(r.get("I")), 4),
            "ref_top1_raw": round(_to_float(r.get("J")), 6),
            "ref_top1_capped": round(_to_float(r.get("K")), 6),
            "ref_top3_capped": round(_to_float(r.get("L")), 6),
            "ref_capping_status": (r.get("M") or "").strip(),
            "ref_derivatives_tier": (r.get("N") or "").strip(),
            "base_index_value": _to_float(r.get("O"), 1000.0),
            "ref_base_divisor": round(_to_float(r.get("P")), 6),
            "constituents": [],
        }
        indices.append(item)
        by_name[name] = item

    # 3. Model A Constituents
    for r in sheets["Model A Constituents"][1:]:
        idx_name = (r.get("B") or "").strip()
        ticker = (r.get("F") or "").strip().upper()
        if not idx_name or not ticker:
            continue
        if idx_name not in by_name:
            raise ValueError(f"Constituent references unknown index: {idx_name!r}")
        full_mcap = round(_to_float(r.get("H")), 4)
        iwf = round(_to_float(r.get("I")), 6)
        ff_mcap = round(full_mcap * iwf, 4)
        capping_factor = min(1.0, round(_to_float(r.get("L"), 1.0), 6))
        by_name[idx_name]["constituents"].append({
            "sr_no": _to_int(r.get("A")),
            "rank": _to_int(r.get("E")),
            "ticker": ticker,
            "fo_eligible": (r.get("G") or "").strip() == "F&O Eligible",
            "fo_status": (r.get("G") or "").strip(),
            "est_full_mcap": full_mcap,
            "iwf": iwf,
            "ref_ff_mcap": ff_mcap,
            "ref_raw_weight": round(_to_float(r.get("K")), 6),
            "ref_capping_factor": capping_factor,
            "ref_capped_ff_mcap": round(_to_float(r.get("M"), ff_mcap * capping_factor), 4),
            "ref_capped_weight": round(_to_float(r.get("N")), 6),
        })

    # Ensure constituents sorted by FF Rank / ref_ff_mcap desc
    unique_tickers = set()
    unique_fo_tickers = set()
    total_mappings = 0
    for idx in indices:
        idx["constituents"].sort(key=lambda c: (c["rank"] if c["rank"] > 0 else 9999, -c["ref_ff_mcap"]))
        for c in idx["constituents"]:
            unique_tickers.add(c["ticker"])
            if c["fo_eligible"]:
                unique_fo_tickers.add(c["ticker"])
            total_mappings += 1

    # 4. F&O Derivatives Directory
    fo_directory = []
    for r in sheets["F&O Derivatives Directory"][1:]:
        ticker = (r.get("B") or "").strip().upper()
        if not ticker:
            continue
        fo_directory.append({
            "ticker": ticker,
            "segment": (r.get("C") or "").strip(),
            "est_full_mcap": round(_to_float(r.get("D")), 4),
            "iwf": round(_to_float(r.get("E")), 6),
            "indices_count": _to_int(r.get("G")),
        })

    payload = {
        "schema_version": "2.0",
        "source_file": os.path.basename(xlsx_path),
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "stats": {
            "total_indices": len(indices),
            "total_mappings": total_mappings,
            "unique_tickers": len(unique_tickers),
            "unique_fo_tickers": len(unique_fo_tickers),
            "sectors_count": len({i["sector"] for i in indices}),
            "waves": {
                w: sum(1 for i in indices if i["wave"] == w)
                for w in sorted({i["wave"] for i in indices})
            },
        },
        "methodology": methodology,
        "fo_directory": fo_directory,
        "indices": indices,
    }

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=DEFAULT_XLSX)
    parser.add_argument("--output", default=DEFAULT_OUT)
    args = parser.parse_args()
    data = extract(args.input, args.output)
    print(f"Extracted {args.output}: {data['stats']}")
