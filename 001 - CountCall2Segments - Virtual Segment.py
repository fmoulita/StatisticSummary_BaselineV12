#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Compute Call2Segment (SOMSA:1..6) from a TAB-separated routes file.

PRIMARY RULES (PRIORITY; first-match wins):
1) A … SOMSA:1 … PelepasConnection  -> +1 S1, +1 S6, +1 S4
2) A … SOMSA:1 … PelepasExit        -> +1 S1, +1 S6, +1 S5
3) A … SOMSA:1 … C                  -> +1 S1, +1 S2
4) D … SOMSA:1 … B                  -> +1 S4, +1 S5
5) D … SOMSA:1 … PelepasConnection  -> +1 S4
6) D … SOMSA:1 … PelepasExit        -> +1 S4, +1 S5
7) D … SOMSA:1 … C                  -> +1 S3, +1 S2, +1 S4
8) PelepasConnection … SOMSA:1 … B  -> +1 S4, +1 S5
9) PelepasExit … SOMSA:1 … B        -> +1 S4, +1 S5
10) A … SOMSA:1 … B                         -> +1 S1, +1 S6, +1 S5
11) PelepasExit … SOMSA:1 … C               -> +1 S5, +1 S3, +1 S2
12) PelepasConnection … SOMSA:1 … C         -> +1 S4, +1 S3, +1 S2
13) StraitsKarimunExit … SOMSA:1 … B:1    -> +1 S2, +1 S3, +1 S5, +1 S6
14) StraitsKarimunExit … SOMSA:1 … C:1    -> +1 S2
15) StraitsKarimunExit … SOMSA:1 … PE     -> +1 S2, +1 S3, +1 S5
16) StraitsKarimunExit … SOMSA:1 … PC     -> +1 S2, +1 S3, +1 S4
"""

import os
from typing import List, Dict, Tuple

# ====== CONFIG ======
IN_PATH  = r"data/Jan_23_v12_Run0_Rep1_VslTransitPath.txt"             # input routes
OUT_PATH = r"data/Call2Segments.txt"       # output aggregated counts
# ====================

# Batch/single switches
MODE        = "batch"   # "single" atau "batch"
MONTH_NAME  = "Jan_23_v12"  # use for MODE=="batch"
RUN_NO      = 0             # use for MODE=="batch"
REPS        = [0, 1, 2]     # use for MODE=="batch"
DATA_DIR    = "data"        # folder input/output
FILE_TPL    = "{month}_Run{run}_Rep{rep}_VslTransitPath.txt"
SOMSA_TOKEN = "StraitsJunctionBaselineSOMSA:1"

# ---------- utilities ----------
def expand_range(seg: str) -> List[str]:
    """Expand 'Base:a-b' -> ['Base:a',...,'Base:b'] (up/down). Keep 'Base:n' as-is."""
    seg = seg.strip().strip(",")
    if ":" not in seg:
        return [seg]
    base, rng = seg.split(":", 1)
    rng = rng.strip()
    if "-" in rng:
        try:
            a, b = rng.split("-", 1)
            a_i, b_i = int(a), int(b)
            step = 1 if b_i >= a_i else -1
            return [f"{base}:{i}" for i in range(a_i, b_i + step, step)]
        except Exception:
            return [seg]
    return [seg]

def base_name(seg: str) -> str:
    """Return base before ':' (e.g., 'StraitsTrafficLaneD:4' -> 'StraitsTrafficLaneD')."""
    seg = seg.strip().strip(",")
    return seg.split(":", 1)[0] if ":" in seg else seg

def parse_tokens(line: str) -> List[str]:
    """Return expanded tokens from parts[2:]."""
    parts = line.strip().split("\t")
    if len(parts) < 3:
        return []
    tokens: List[str] = []
    for tk in parts[2:]:
        tokens.extend(expand_range(tk))
    return tokens

def count_call2segment(in_path: str) -> Tuple[Dict[int, int], Dict[int, int]]:
    counts = {i: 0 for i in range(1, 7)}      # SOMSA:1..6
    rule_hits = {i: 0 for i in range(1, 17)}  # rules 1..16

    with open(in_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue

            tokens = parse_tokens(line)
            if not tokens:
                continue

            try:
                idx = tokens.index(SOMSA_TOKEN)
            except ValueError:
                continue

            before_tokens = tokens[:idx]
            after_tokens  = tokens[idx+1:]

            before_bases = {base_name(t) for t in before_tokens}
            after_bases  = {base_name(t) for t in after_tokens}
            before_set   = set(before_tokens)
            after_set    = set(after_tokens)

            # presence flags (base-only)
            has_A_before  = "StraitsTrafficLaneA" in before_bases
            has_D_before  = "StraitsTrafficLaneD" in before_bases
            has_B_after   = "StraitsTrafficLaneB" in after_bases
            has_C_after   = "StraitsTrafficLaneC" in after_bases
            has_PC_after  = "PelepasConnection"   in after_bases
            has_PE_after  = "PelepasExit"         in after_bases
            has_PC_before = "PelepasConnection"   in before_bases
            has_PE_before = "PelepasExit"         in before_bases

            # ===== PRIMARY (first-match wins) =====
            matched = False

            # 1) A … S1 … PC
            if not matched and has_A_before and has_PC_after:
                counts[1] += 1; counts[6] += 1; counts[4] += 1
                rule_hits[1] += 1; matched = True

            # 2) A … S1 … PE
            if not matched and has_A_before and has_PE_after:
                counts[1] += 1; counts[6] += 1; counts[5] += 1
                rule_hits[2] += 1; matched = True

            # 3) A … S1 … C
            if not matched and has_A_before and has_C_after:
                counts[1] += 1; counts[2] += 1
                rule_hits[3] += 1; matched = True

            # 4) D … S1 … B
            if not matched and has_D_before and has_B_after:
                counts[4] += 1; counts[5] += 1
                rule_hits[4] += 1; matched = True

            # 5) D … S1 … PC
            if not matched and has_D_before and has_PC_after:
                counts[4] += 1
                rule_hits[5] += 1; matched = True

            # 6) D … S1 … PE
            if not matched and has_D_before and has_PE_after:
                counts[4] += 1; counts[5] += 1
                rule_hits[6] += 1; matched = True

            # 7) D … S1 … C
            if not matched and has_D_before and has_C_after:
                counts[3] += 1; counts[2] += 1; counts[4] +=1;
                rule_hits[7] += 1; matched = True

            # 8) PC … S1 … B
            if not matched and has_PC_before and has_B_after:
                counts[5] += 1
                rule_hits[8] += 1; matched = True

            # 9) PE … S1 … B
            if not matched and has_PE_before and has_B_after:
                counts[4] += 1; counts[5] += 1
                rule_hits[9] += 1; matched = True

            # ===== SUPPLEMENTARY (always apply) =====
            # 10) A … S1 … B  (FIXED to S1,S6,S5)
            if has_A_before and has_B_after:
                counts[1] += 1; counts[6] += 1; counts[5] += 1
                rule_hits[10] += 1

            # 11) PE … S1 … C
            if has_PE_before and has_C_after:
                counts[5] += 1; counts[3] += 1; counts[2] += 1
                rule_hits[11] += 1

            # 12) PC … S1 … C
            if has_PC_before and has_C_after:
                counts[4] += 1; counts[3] += 1; counts[2] += 1
                rule_hits[12] += 1

            # 13) StraitsKarimunExit:1 … S1 … B:1
            if ("StraitsKarimunExit" in before_tokens) and ("StraitsTrafficLaneB" in after_tokens):
                counts[2] += 1; counts[3] += 1; counts[5] += 1; counts[6] += 1
                rule_hits[13] += 1

            # 14) StraitsKarimunExit:1 … S1 … C:1
            if ("StraitsKarimunExit" in before_tokens) and ("StraitsTrafficLaneC" in after_tokens):
                counts[2] += 1
                rule_hits[14] += 1

            # 15) StraitsKarimunExit:1 … S1 … PE
            if ("StraitsKarimunExit" in before_tokens) and ("PelepasExit" in after_bases):
                counts[2] += 1; counts[3] += 1; counts[5] += 1
                rule_hits[15] += 1

            # 16) StraitsKarimunExit:1 … S1 … PC
            if ("StraitsKarimunExit" in before_tokens) and ("PelepasConnection" in after_bases):
                counts[2] += 1; counts[3] += 1; counts[4] += 1
                rule_hits[16] += 1

    return counts, rule_hits

def _merge_dict_int(a: Dict[int,int], b: Dict[int,int]) -> Dict[int,int]:
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0) + v
    return out

# ---------- I/O ----------
def main():
    if MODE == "single":
        in_path  = IN_PATH
        out_path = OUT_PATH

        counts, rule_hits = count_call2segment(in_path)

        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as w:
            for i in range(1, 7):
                seg_id = f"StraitsJunctionBaselineSOMSA:{i}"
                w.write(f"{seg_id},{counts[i]}\n")

        rule_desc = {
            1:  "A … S1 … PC       -> +1 S1,S6,S4",
            2:  "A … S1 … PE       -> +1 S1,S6,S5",
            3:  "A … S1 … C        -> +1 S1,S2",
            4:  "D … S1 … B        -> +1 S4,S5",
            5:  "D … S1 … PC       -> +1 S4",
            6:  "D … S1 … PE       -> +1 S4,S5",
            7:  "D … S1 … C        -> +1 S3,S2",
            8:  "PC … S1 … B       -> +1 S4,S5",
            9:  "PE … S1 … B       -> +1 S4,S5",
            10: "A … S1 … B   -> +1 S1,S6,S5",   # fixed
            11: "PE … S1 … C -> +1 S5,S3,S2",
            12: "PC … S1 … C  -> +1 S4,S3,S2",
            13: "KrmExit … S1 … B -> +1 S2,S3,S5,S6",
            14: "KrmExit … S1 … C -> +1 S2",
            15: "KrmExit … S1 … PE  -> +1 S2,S3,S5",
            16: "KrmExit … S1 … PC  -> +1 S2,S3,S4",
        }

        print(f"OK → {out_path}\n")
        print("=== Rule hits ===")
        for i in range(1, 17):
            print(f"Rule {i:>2} ({rule_desc[i]}): {rule_hits[i]}")

        print("\n=== Totals per SOMSA segment ===")
        for i in range(1, 7):
            print(f"SOMSA:{i} = {counts[i]}")

    elif MODE == "batch":
        file_list = []
        for rep in REPS:
            fname = FILE_TPL.format(month=MONTH_NAME, run=RUN_NO, rep=rep)
            fpath = os.path.join(DATA_DIR, fname)
            file_list.append((rep, fpath))

        print("=== Batch inputs (per-rep output) ===")
        for rep, fpath in file_list:
            if not os.path.isfile(fpath):
                print(f"[SKIP] Rep{rep}: not found -> {fpath}")
                continue
            print(f"[USE ] Rep{rep}: {fpath}")
            counts, rule_hits = count_call2segment(fpath)

            # tulis file output per-rep (tanpa agregasi)
            out_path_simple = os.path.join(DATA_DIR, f"call2segment_{rep}.txt")
            os.makedirs(os.path.dirname(out_path_simple), exist_ok=True)
            with open(out_path_simple, "w", encoding="utf-8") as w:
                for i in range(1, 7):
                    seg_id = f"StraitsJunctionBaselineSOMSA:{i}"
                    w.write(f"{seg_id},{counts[i]}\n")

            rule_desc = {
                1:  "A … S1 … PC       -> +1 S1,S6,S4",
                2:  "A … S1 … PE       -> +1 S1,S6,S5",
                3:  "A … S1 … C        -> +1 S1,S2",
                4:  "D … S1 … B        -> +1 S4,S5",
                5:  "D … S1 … PC       -> +1 S4",
                6:  "D … S1 … PE       -> +1 S4,S5",
                7:  "D … S1 … C        -> +1 S3,S2",
                8:  "PC … S1 … B       -> +1 S4,S5",
                9:  "PE … S1 … B       -> +1 S4,S5",
                10: "A … S1 … B   -> +1 S1,S6,S5",   # fixed
                11: "PE … S1 … C -> +1 S5,S3,S2",
                12: "PC … S1 … C  -> +1 S4,S3,S2",
                13: "KrmExit … S1 … B -> +1 S2,S3,S5,S6",
                14: "KrmExit … S1 … C -> +1 S2",
                15: "KrmExit … S1 … PE  -> +1 S2,S3,S5",
                16: "KrmExit … S1 … PC  -> +1 S2,S3,S4",
            }

            print(f"\nOK (Rep{rep}) → {out_path_simple}\n")
            print("=== Rule hits (this rep) ===")
            for i in range(1, 17):
                print(f"Rule {i:>2} ({rule_desc[i]}): {rule_hits[i]}")

            print("\n=== Totals per SOMSA segment (this rep) ===")
            for i in range(1, 7):
                print(f"SOMSA:{i} = {counts[i]}")
            print("-" * 40)

    else:
        raise ValueError("MODE must be 'single' or 'batch'.")

if __name__ == "__main__":
    main()
