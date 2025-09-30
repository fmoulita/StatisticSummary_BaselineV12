#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
StraitsJunctionBaselineSOMSA summary → Excel
--------------------------------------------
- Parse encounters (deg–min coords) & 6 polygons (deg–min vertices)
- Classify points into sub-segments
- Count encounter types per segment
- Read optional Call2Segment totals
- Write Excel like the screenshot layout
- Risk Index = (0.65*Cross + 0.30*HeadOn + 0.05*Overtake) / Call2Segment
"""

import os, re, math
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional

import pandas as pd
from shapely.geometry import Point, Polygon

# =========== CONFIG (adjust path) ===========
ENCOUNTERS_TXT      = r"data/Jan_23_v12_Run0_Rep1_EncounterRecord.txt"
SEGMENTS_TXT        = r"data/SegmentsBaseline.txt"
CALL2SEGMENT_TXT    = r"data/Call2Segments.txt"
OUT_DIR             = r"out"
OUT_XLS             = os.path.join(OUT_DIR, "segment_summary.xlsx")
PLOT                = False  # True if need the plot (not implemented here)
# ===============================================

# batch/single switches
MODE         = "single"  # "single" / "batch"
MONTH_NAME   = "Jan_23_v12"   # use for MODE=="batch"
RUN_NO       = 0              # use for MODE=="batch"
REPS         = [0, 1, 2]      # use for MODE=="batch"
DATA_DIR     = "data"         # use for MODE=="batch"
ENCOUNTER_TPL = "{month}_Run{run}_Rep{rep}_EncounterRecord.txt"  # input per-rep
CALL2SEG_TPL  = "call2segment_{rep}.txt"                         # file dari script Call2Segments (per-rep)
OUT_XLS_TPL   = "segment_summary_rep{rep}.xlsx"                  # output per-rep

# Bobot Risk Index
W_CROSSING = 0.65
W_HEADON   = 0.30
W_OVERTAKE = 0.05

DEGMIN_PATTERN = re.compile(r"\b(\d{1,3})\s+([0-9]*\.?[0-9]+)\s+(\d{1,3})\s+([0-9]*\.?[0-9]+)\b")

def degmin_to_decimal(lat_deg: int, lat_min: float, lon_deg: int, lon_min: float) -> Tuple[float, float]:
    return (float(lat_deg) + float(lat_min)/60.0,
            float(lon_deg) + float(lon_min)/60.0)

def extract_degmin_from_line(line: str) -> Optional[Tuple[float, float]]:
    m = DEGMIN_PATTERN.search(line)
    if not m: return None
    la_d, la_m, lo_d, lo_m = m.groups()
    return degmin_to_decimal(int(la_d), float(la_m), int(lo_d), float(lo_m))

def read_segments_degmin(path: str) -> Dict[str, Polygon]:
    seg_polys: Dict[str, Polygon] = {}
    cur_id: Optional[str] = None
    cur_coords: List[Tuple[float, float]] = []

    def flush():
        nonlocal cur_id, cur_coords
        if cur_id and cur_coords:
            poly = Polygon([(lo, la) for la, lo in cur_coords])  # shapely (x=lon,y=lat)
            seg_polys[cur_id] = poly
        cur_id = None
        cur_coords = []

    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s: continue
            if s.startswith("ID:"):
                flush()
                parts = s.split("\t", 1)
                cur_id = parts[1].strip() if len(parts) > 1 else s[3:].strip()
                continue
            toks = re.split(r"\s+|\t+", s)
            if len(toks) >= 4:
                try:
                    la_d, la_m = int(toks[0]), float(toks[1])
                    lo_d, lo_m = int(toks[2]), float(toks[3])
                    la, lo = degmin_to_decimal(la_d, la_m, lo_d, lo_m)
                    cur_coords.append((la, lo))
                except ValueError:
                    pass
    flush()
    return seg_polys

@dataclass
class Encounter:
    enc_type: str
    lat: float
    lon: float
    segment: Optional[str]

def parse_encounters(path: str, seg_polys: Dict[str, Polygon]) -> List[Encounter]:
    out: List[Encounter] = []
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            raw = raw.strip()
            if not raw: continue
            enc_type = raw.split()[0]  # CROSSING / OVER_TAKE / HEAD_ON
            dm = extract_degmin_from_line(raw)
            if dm is None: continue
            lat, lon = dm
            pt = Point(lon, lat)
            seg_hit = None
            for sid, poly in seg_polys.items():
                if poly.contains(pt) or poly.touches(pt) or poly.covers(pt):
                    seg_hit = sid
                    break
            out.append(Encounter(enc_type=enc_type, lat=lat, lon=lon, segment=seg_hit))
    return out

def read_call2segment(path: str) -> Dict[str, float]:
    if not os.path.exists(path): return {}
    with open(path, "r", encoding="utf-8") as f:
        first = f.readline()
    sep = "," if ("," in first and "\t" not in first) else "\t"
    df = pd.read_csv(path, sep=sep, header=None, names=["segmentid","call2segment"])
    out: Dict[str, float] = {}
    for _, r in df.iterrows():
        try:
            out[str(r["segmentid"]).strip()] = float(r["call2segment"])
        except Exception:
            pass
    return out

def canonical_type(t: str) -> str:
    t = t.upper()
    if t == "CROSSING": return "CROSSING"
    if t in {"HEAD_ON","HEADON"}: return "HEAD_ON"
    if t in {"OVER_TAKE","OVERTAKE"}: return "OVER_TAKE"
    return t

def fmt_no_trailing_zero(x: float) -> str:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return ""
    if abs(x - int(x)) < 1e-9:
        return f"{int(x)}"
    s = f"{x:.12f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")

def deccomma_ceil3(x: float) -> str:
    """Return number with comma decimal, 3 digits, rounded UP (ceiling)."""
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return ""
    scale = 10 ** 3
    x_ceil = math.ceil(x * scale) / scale
    return f"{x_ceil:.3f}".replace(".", ",")

def build_excel(encounters_txt: str, call2segment_txt: str, out_xls: str):
    os.makedirs(OUT_DIR, exist_ok=True)

    seg_polys = read_segments_degmin(SEGMENTS_TXT)
    encs = parse_encounters(encounters_txt, seg_polys)

    rows = []
    for e in encs:
        if e.segment is None: continue
        rows.append({"segment": e.segment, "enc_type": canonical_type(e.enc_type)})

    if rows:
        counts = (pd.DataFrame(rows)
                  .groupby(["enc_type","segment"])
                  .size()
                  .reset_index(name="count")
                  .sort_values(["segment","enc_type"]))
    else:
        counts = pd.DataFrame(columns=["enc_type","segment","count"])

    c2s_map = read_call2segment(call2segment_txt)
    seg_list = sorted(seg_polys.keys())

    engine = "openpyxl"
    try:
        import openpyxl
        engine = "openpyxl"
    except Exception:
        engine = "xlsxwriter"

    with pd.ExcelWriter(out_xls, engine=engine) as writer:
        if engine == "xlsxwriter":
            sh = writer.book.add_worksheet("summary")
            yellow  = writer.book.add_format({"bg_color":"#FFF200","border":1})   # header only
            cell    = writer.book.add_format({"border":1})
            right   = writer.book.add_format({"border":1,"align":"right"})
            def w(r,c,val,fmt=None): sh.write(r,c,val,fmt)
        else:
            # openpyxl: minimal (no colors/bold)
            sh = writer.book.create_sheet(title="summary")
            yellow=cell=right=None
            def w(r,c,val,fmt=None): sh.cell(row=r+1,column=c+1,value=val)

        row = 0
        w(row,0,"Segment Name", yellow if yellow else None)
        w(row,1,"Statistic Result", yellow if yellow else None)
        row += 1

        for seg_id in seg_list:
            sub = counts[counts["segment"]==seg_id]
            total_cross = int(sub.loc[sub["enc_type"]=="CROSSING","count"].sum())
            total_head  = int(sub.loc[sub["enc_type"]=="HEAD_ON","count"].sum())
            total_over  = int(sub.loc[sub["enc_type"]=="OVER_TAKE","count"].sum())
            call2seg    = float(c2s_map.get(seg_id, float("nan")))

            # weighted values (for display)
            crossing_val = total_cross * W_CROSSING
            headon_val   = total_head  * W_HEADON
            overtake_val = total_over  * W_OVERTAKE

            # Risk Index (ceil to 3 decimals, with comma)
            if not (math.isnan(call2seg) or call2seg == 0):
                risk_raw = (W_CROSSING*total_cross + W_HEADON*total_head + W_OVERTAKE*total_over) / call2seg
                risk_str = deccomma_ceil3(risk_raw)
            else:
                risk_str = ""

            # block per segment
            w(row,0,seg_id, cell if cell else None)
            w(row,1,"Call2Segment", cell if cell else None)
            w(row,3, int(call2seg) if not math.isnan(call2seg) else "", right if right else None)
            row += 1

            w(row,1,"Encounter Record", cell if cell else None)
            w(row,2,"Crossing", cell if cell else None);       w(row,3, fmt_no_trailing_zero(crossing_val), right if right else None); row+=1
            w(row,2,"Total Crossing", cell if cell else None); w(row,3, total_cross, right if right else None); row+=1
            w(row,2,"Head On", cell if cell else None);        w(row,3, fmt_no_trailing_zero(headon_val), right if right else None); row+=1
            w(row,2,"Total Head On", cell if cell else None);  w(row,3, total_head, right if right else None); row+=1
            w(row,2,"Overtake", cell if cell else None);       w(row,3, fmt_no_trailing_zero(overtake_val), right if right else None); row+=1
            w(row,2,"Total Overtake", cell if cell else None); w(row,3, total_over, right if right else None); row+=1

            w(row,1,"Risk Index", cell if cell else None)
            w(row,3, risk_str, right if right else None)
            row += 1

        if engine == "xlsxwriter":
            sh.set_column(0,0,40)
            sh.set_column(1,1,20)
            sh.set_column(2,2,20)
            sh.set_column(3,3,16)

def compute_summary_map(encounters_txt: str, call2segment_txt: str, seg_polys: Dict[str, Polygon]) -> Dict[Tuple[str,str,str], float]:
    encs = parse_encounters(encounters_txt, seg_polys)
    rows = []
    for e in encs:
        if e.segment is None: continue
        rows.append({"segment": e.segment, "enc_type": canonical_type(e.enc_type)})
    if rows:
        counts = (pd.DataFrame(rows)
                  .groupby(["enc_type","segment"])
                  .size()
                  .reset_index(name="count"))
    else:
        counts = pd.DataFrame(columns=["enc_type","segment","count"])
    c2s_map = read_call2segment(call2segment_txt)
    result: Dict[Tuple[str,str,str], float] = {}
    for seg_id in seg_polys.keys():
        sub = counts[counts["segment"]==seg_id]
        total_cross = int(sub.loc[sub["enc_type"]=="CROSSING","count"].sum())
        total_head  = int(sub.loc[sub["enc_type"]=="HEAD_ON","count"].sum())
        total_over  = int(sub.loc[sub["enc_type"]=="OVER_TAKE","count"].sum())
        call2seg    = float(c2s_map.get(seg_id, float("nan")))
        crossing_val = total_cross * W_CROSSING
        headon_val   = total_head  * W_HEADON
        overtake_val = total_over  * W_OVERTAKE
        risk_idx = ( (W_CROSSING*total_cross + W_HEADON*total_head + W_OVERTAKE*total_over) / call2seg
                     if (not (math.isnan(call2seg) or call2seg==0)) else float("nan") )

        result[(seg_id,"Call2Segment","")] = call2seg
        result[(seg_id,"Encounter Record","Crossing")] = crossing_val
        result[(seg_id,"","Total Crossing")] = total_cross
        result[(seg_id,"","Head On")] = headon_val
        result[(seg_id,"","Total Head On")] = total_head
        result[(seg_id,"","Overtake")] = overtake_val
        result[(seg_id,"","Total Overtake")] = total_over
        result[(seg_id,"Risk Index","")] = risk_idx
    return result

def main():
    if MODE == "single":
        os.makedirs(OUT_DIR, exist_ok=True)
        build_excel(ENCOUNTERS_TXT, CALL2SEGMENT_TXT, OUT_XLS)
        print(f"Done → {OUT_XLS}")
    elif MODE == "batch":
        os.makedirs(OUT_DIR, exist_ok=True)

        seg_polys = read_segments_degmin(SEGMENTS_TXT)
        seg_list = sorted(seg_polys.keys())

        bucket: Dict[Tuple[str,str,str], Dict[int,float]] = {}
        for rep in REPS:
            enc_file = os.path.join(DATA_DIR, ENCOUNTER_TPL.format(month=MONTH_NAME, run=RUN_NO, rep=rep))
            c2s_file = os.path.join(DATA_DIR, CALL2SEG_TPL.format(rep=rep))
            if not os.path.isfile(enc_file):
                print(f"[SKIP] Rep{rep}: Encounter file not found → {enc_file}")
                continue
            if not os.path.isfile(c2s_file):
                print(f"[WARN] Rep{rep}: Call2Segment file not found, proceed with blanks → {c2s_file}")

            res_map = compute_summary_map(enc_file, c2s_file, seg_polys)
            for k, v in res_map.items():
                bucket.setdefault(k, {})[rep] = v

        cols = ["Segment Name", "Statistic Result", "", *[f"run_{r}" for r in REPS]]
        rows = []
        row_schema = [
            ("Call2Segment",""),
            ("Encounter Record","Crossing"),
            ("","Total Crossing"),
            ("","Head On"),
            ("","Total Head On"),
            ("","Overtake"),
            ("","Total Overtake"),
            ("Risk Index",""),
        ]
        for seg_id in seg_list:
            for stat1, stat2 in row_schema:
                key = (seg_id, stat1, stat2)
                values = []
                for r in REPS:
                    v = bucket.get(key, {}).get(r, float("nan"))
                    if stat1=="Risk Index":
                        values.append("" if (isinstance(v,float) and (math.isnan(v) or math.isinf(v))) else deccomma_ceil3(v))
                    elif stat1 in ("Encounter Record", "") and stat2.startswith("Total"):
                        values.append(0 if (isinstance(v,float) and math.isnan(v)) else int(v))
                    elif stat1 in ("Encounter Record", "") and stat2 in ("Crossing","Head On","Overtake"):
                        values.append("" if (isinstance(v,float) and math.isnan(v)) else fmt_no_trailing_zero(v))
                    elif stat1=="Call2Segment":
                        values.append("" if (isinstance(v,float) and math.isnan(v)) else int(v))
                    else:
                        values.append(v)
                rows.append([seg_id if stat1=="Call2Segment" else "", stat1, stat2, *values])

        df = pd.DataFrame(rows, columns=cols)

        combined_xls = os.path.join(OUT_DIR, "segment_summary_runs_combined.xlsx")
        engine = "openpyxl"
        try:
            import openpyxl
            engine = "openpyxl"
        except Exception:
            engine = "xlsxwriter"

        with pd.ExcelWriter(combined_xls, engine=engine) as writer:
            sheet_name = "summary"
            if engine == "xlsxwriter":
                sh = writer.book.add_worksheet(sheet_name)
                yellow  = writer.book.add_format({"bg_color":"#FFF200","border":1})
                cell    = writer.book.add_format({"border":1})
                right   = writer.book.add_format({"border":1,"align":"right"})
                # header
                for c, h in enumerate(df.columns):
                    sh.write(0, c, h, yellow)
                # body
                for r in range(len(df)):
                    for c in range(len(df.columns)):
                        val = df.iat[r, c]
                        fmt = right if (c>=3) else cell
                        sh.write(r+1, c, val, fmt)
                sh.set_column(0,0,40); sh.set_column(1,1,20); sh.set_column(2,2,20)
                for ci in range(3, 3+len(REPS)):
                    sh.set_column(ci, ci, 16)
            else:
                df.to_excel(writer, index=False, sheet_name=sheet_name)

        print(f"Done (batch combined, no average) → {combined_xls}")
    else:
        raise ValueError("MODE must be 'single' or 'batch'.")

if __name__ == "__main__":
    main()
