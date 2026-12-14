#!/usr/bin/env python3
"""Export a plain-text summary of ESP surface analysis from an esp_workflow.py result dir.

Reads work/ESPext.log (Multiwfn quantitative surface analysis), *_extrema.csv and
*_area_distribution.csv, and writes NAME_ESP_summary.txt containing:
  - surface geometry and total area
  - paper-style digest: V_S_bar, sigma^2_tot, A+, A-, A_pol, A_nonpol, MPI (eV and kcal/mol)
  - full statistics block (averages, variances, nu, Pi, skewness, polar/nonpolar threshold)
  - the histogram annotation shown in the figure's top-right corner (total area, bins, width)
  - extrema table (23 points) and area-distribution table (15 bins)

Usage:
    python scripts/export_summary.py --result-dir RESULT_DIR
"""

import argparse
import csv
import re
from pathlib import Path

AU_EV = 27.2114
AU_KCAL = 627.51
EV_KCAL = 23.060548


def num(text, pattern, group=1, default=None):
    m = re.search(pattern, text)
    if not m:
        return default
    return float(m.group(group))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result-dir", type=Path, required=True)
    ap.add_argument("--output", type=Path, default=None)
    args = ap.parse_args()

    res = args.result_dir.resolve()
    work = res / "work"
    input_name = "unknown"
    manifest_path = work / "manifest.json"
    if manifest_path.is_file():
        import json
        try:
            input_name = Path(json.loads(manifest_path.read_text())["input"]).name
        except Exception:
            pass
    name_file = work / "input_name.txt"
    if input_name == "unknown" and name_file.is_file():
        input_name = name_file.read_text(encoding="utf-8").strip() or "unknown"
    if input_name == "unknown":
        copied = [p for p in work.glob("*") if p.suffix.lower() in (".fchk", ".fch", ".wfn", ".wfx", ".molden")]
        if copied:
            input_name = copied[0].name
    log = (work / "ESPext.log").read_text(encoding="utf-8", errors="replace")
    block = log.split("Summary of surface analysis", 1)[-1].split("Surface analysis finished!", 1)[0]

    m = re.search(r"Volume:\s+([-\d.]+)\s+Bohr\^3\s+\(\s*([-\d.]+)\s+Angstrom\^3\)", block)
    vol_b, vol_a = float(m.group(1)), float(m.group(2))
    dens = num(block, r"M/V\):\s+([\d.]+)")
    m = re.search(r"Minimal value:\s+([-\d.]+)\s+kcal/mol\s+Maximal value:\s+([-\d.]+)\s+kcal/mol", block)
    emin_k, emax_k = float(m.group(1)), float(m.group(2))
    m = re.search(r"Overall surface area:\s+([\d.]+)\s+Bohr\^2\s+\(\s*([\d.]+)\s+Angstrom\^2\)", block)
    area_b, area_a = float(m.group(1)), float(m.group(2))
    m = re.search(r"Positive surface area:\s+([\d.]+)\s+Bohr\^2\s+\(\s*([\d.]+)\s+Angstrom\^2\)", block)
    apos_b, apos_a = float(m.group(1)), float(m.group(2))
    m = re.search(r"Negative surface area:\s+([\d.]+)\s+Bohr\^2\s+\(\s*([\d.]+)\s+Angstrom\^2\)", block)
    aneg_b, aneg_a = float(m.group(1)), float(m.group(2))

    def pair(name):
        m = re.search(name + r":\s+([-\d.]+)\s+a\.u\.\s+\(\s*([-\d.]+)\s+kcal/mol\)", block)
        return float(m.group(1)), float(m.group(2))

    avg_au, avg_k = pair("Overall average value")
    pavg_au, pavg_k = pair("Positive average value")
    navg_au, navg_k = pair("Negative average value")

    def var(name):
        m = re.search(name + r":\s+([-\d.]+)\s+a\.u\.\^2\s+\(\s*([-\d.]+)\s+\(kcal/mol\)\^2\)", block)
        return float(m.group(1)), float(m.group(2))

    s2_au, s2_k = var(r"Overall variance \(sigma\^2_tot\)")
    ps2_au, ps2_k = var("Positive variance")
    ns2_au, ns2_k = var("Negative variance")
    nu = num(block, r"Balance of charges \(nu\):\s+([-\d.]+)")
    prod_au, prod_k = var(r"Product of sigma\^2_tot and nu")
    pi_au, pi_k = pair(r"Internal charge separation \(Pi\)")
    m = re.search(r"Molecular polarity index \(MPI\):\s+([\d.]+)\s+eV\s+\(\s*([\d.]+)\s+kcal/mol\)", block)
    mpi_ev, mpi_k = float(m.group(1)), float(m.group(2))
    m = re.search(r"Nonpolar surface area \(\|ESP\| <= ([\d.]+) kcal/mol\):\s+([\d.]+)\s+Angstrom\^2\s+\(\s*([\d.]+)\s*%\)", block)
    np_cut, nonpol_a, nonpol_p = float(m.group(1)), float(m.group(2)), float(m.group(3))
    m = re.search(r"Polar surface area \(\|ESP\| > ([\d.]+) kcal/mol\):\s+([\d.]+)\s+Angstrom\^2\s+\(\s*([\d.]+)\s*%\)", block)
    pol_a, pol_p = float(m.group(2)), float(m.group(3))
    skew_o = num(block, r"Overall skewness:\s+([-\d.]+)")
    skew_p = num(block, r"Positive skewness:\s+([-\d.]+)")
    skew_n = num(block, r"Negative skewness:\s+([-\d.]+)")

    # CSVs
    extrema_csv = next(res.glob("*_extrema.csv"))
    area_csv = next(res.glob("*_area_distribution.csv"))
    extrema = list(csv.DictReader(extrema_csv.open()))
    bins = list(csv.DictReader(area_csv.open()))
    unit = bins[0]["unit"]
    step = float(bins[0]["end"]) - float(bins[0]["begin"])
    total_bin_area = sum(float(r["area_angstrom2"]) for r in bins)
    peak = max(bins, key=lambda r: float(r["area_angstrom2"]))

    out = args.output or (res / f"{extrema_csv.name.split('_ESP')[0]}_ESP_summary.txt")
    lines = []
    A = lines.append

    A("=" * 78)
    A(" Molecular surface electrostatic potential (ESP) - data summary")
    A(" Source: Multiwfn quantitative surface analysis (main function 12 -> 3)")
    A("=" * 78)
    A("")
    A(f"Input file           : {input_name}")
    A("Surface definition   : rho = 0.001 a.u. electron-density isosurface")
    A("Grid spacing         : 0.15 Bohr")
    A("Conversion           : 1 a.u. = 27.2114 eV = 627.51 kcal/mol")
    A("                       (1 eV = 23.0605 kcal/mol)")
    A("")
    A("-" * 78)
    A(" 1. Paper-style digest  (same layout as the reference panel)")
    A("-" * 78)
    A("")
    A(f"  V_S_bar   = {avg_au * AU_EV:8.4f} eV     = {avg_k:10.4f} kcal/mol      (overall average surface ESP)")
    A(f"  sigma^2_tot = {s2_au * AU_EV ** 2:8.4f} eV^2   = {s2_k:10.4f} (kcal/mol)^2  (total variance)")
    A(f"  A+        = {apos_a:8.3f} Angstrom^2  ({apos_a / area_a * 100:5.2f} %)    (ESP > 0)")
    A(f"  A-        = {aneg_a:8.3f} Angstrom^2  ({aneg_a / area_a * 100:5.2f} %)    (ESP < 0)")
    A(f"  A_pol     = {pol_a:8.3f} Angstrom^2  ({pol_p:5.2f} %)    (|ESP| > {np_cut:g} kcal/mol)")
    A(f"  A_nonpol  = {nonpol_a:8.3f} Angstrom^2  ({nonpol_p:5.2f} %)    (|ESP| <= {np_cut:g} kcal/mol)")
    A(f"  MPI       = {mpi_ev:8.4f} eV     = {mpi_k:10.4f} kcal/mol      (molecular polarity index)")
    A("")
    A("  Alternative unit choices: V_S_bar, MPI and Pi can be quoted in eV or kcal/mol;")
    A("  sigma^2_tot in eV^2 or (kcal/mol)^2 as above.")
    A("")
    A("-" * 78)
    A(" 2. Surface geometry and total area")
    A("-" * 78)
    A(f"  Surface volume                 : {vol_b:12.5f} Bohr^3   = {vol_a:10.5f} Angstrom^3")
    A(f"  Estimated density (M/V)        : {dens:12.4f} g/cm^3")
    A(f"  Total surface area             : {area_b:12.5f} Bohr^2   = {area_a:10.5f} Angstrom^2")
    A(f"  A+  (positive area)            : {apos_b:12.5f} Bohr^2   = {apos_a:10.5f} Angstrom^2  ({apos_a / area_a * 100:5.2f} %)")
    A(f"  A-  (negative area)            : {aneg_b:12.5f} Bohr^2   = {aneg_a:10.5f} Angstrom^2  ({aneg_a / area_a * 100:5.2f} %)")
    A("")
    A("-" * 78)
    A(" 3. ESP statistics on the surface")
    A("-" * 78)
    A(f"  ESP minimum                    : {emin_k:10.4f} kcal/mol = {emin_k / EV_KCAL:8.4f} eV")
    A(f"  ESP maximum                    : {emax_k:10.4f} kcal/mol = {emax_k / EV_KCAL:8.4f} eV")
    A(f"  Overall average  V_S_bar       : {avg_au:10.6f} a.u. = {avg_au * AU_EV:8.4f} eV = {avg_k:9.4f} kcal/mol")
    A(f"  Positive average               : {pavg_au:10.6f} a.u. = {pavg_au * AU_EV:8.4f} eV = {pavg_k:9.4f} kcal/mol")
    A(f"  Negative average               : {navg_au:10.6f} a.u. = {navg_au * AU_EV:8.4f} eV = {navg_k:9.4f} kcal/mol")
    A(f"  Total variance sigma^2_tot     : {s2_au:10.6f} a.u.^2 = {s2_au * AU_EV ** 2:7.4f} eV^2 = {s2_k:9.4f} (kcal/mol)^2")
    A(f"  Positive variance              : {ps2_au:10.6f} a.u.^2 = {ps2_au * AU_EV ** 2:7.4f} eV^2 = {ps2_k:9.4f} (kcal/mol)^2")
    A(f"  Negative variance              : {ns2_au:10.6f} a.u.^2 = {ns2_au * AU_EV ** 2:7.4f} eV^2 = {ns2_k:9.4f} (kcal/mol)^2")
    A(f"  Balance of charges nu          : {nu:10.6f}")
    A(f"  nu * sigma^2_tot               : {prod_au:10.6f} a.u.^2 = {prod_k:9.4f} (kcal/mol)^2")
    A(f"  Internal charge separation Pi  : {pi_au:10.6f} a.u. = {pi_au * AU_EV:8.4f} eV = {pi_k:9.4f} kcal/mol")
    A(f"  Molecular polarity index MPI   : {mpi_ev:10.6f} eV   = {mpi_k:9.4f} kcal/mol")
    A(f"  Nonpolar area (|ESP| <= {np_cut:g} kcal/mol) : {nonpol_a:8.2f} Angstrom^2 ({nonpol_p:5.2f} %)")
    A(f"  Polar area    (|ESP| >  {np_cut:g} kcal/mol) : {pol_a:8.2f} Angstrom^2 ({pol_p:5.2f} %)")
    A(f"  Overall skewness               : {skew_o:.6f}")
    A(f"  Positive skewness              : {skew_p:.6f}")
    A(f"  Negative skewness              : {skew_n:.6f}")
    A("")
    A("-" * 78)
    A(" 4. Surface-area distribution (figure annotation + table)")
    A("-" * 78)
    A(f"  Annotation box : Total area = {total_bin_area:.4f} Angstrom^2; {len(bins)} bins; width = {step:g} {unit}")
    A(f"  Range          : {bins[0]['begin']} to {bins[-1]['end']} {unit}  (bin step {step:g} {unit})")
    A(f"  Sum of bins    : {total_bin_area:.4f} Angstrom^2  (vs. total surface area {area_a:.4f} Angstrom^2)")
    A(f"  Largest bin    : {peak['begin']} to {peak['end']} {unit} : {float(peak['area_angstrom2']):.2f} Angstrom^2 ({float(peak['percent']):.2f} %)")
    A("")
    A(f"  {'No':>2}  {'begin':>8}  {'end':>8}  {'center':>8}  {'area (A^2)':>11}  {'percent (%)':>11}")
    for i, r in enumerate(bins, 1):
        A(f"  {i:>2}  {float(r['begin']):>8.3f}  {float(r['end']):>8.3f}  {float(r['center']):>8.3f}  {float(r['area_angstrom2']):>11.4f}  {float(r['percent']):>11.4f}")
    A("")
    A("-" * 78)
    A(f" 5. Surface extrema ({len(extrema)} points: "
      f"{sum(1 for p in extrema if p['type'] == 'maximum')} maxima, "
      f"{sum(1 for p in extrema if p['type'] == 'minimum')} minima)")
    A("-" * 78)
    A(f"  {'type':<8}{'#':>3}  {'global':>6}  {'ESP (eV)':>10}  {'E (kcal/mol)':>12}  {'x (A)':>9}  {'y (A)':>9}  {'z (A)':>9}")
    for p in extrema:
        A(f"  {p['type']:<8}{int(p['index']):>3}  {p['global']:>6}  {float(p['eV']):>10.3f}  {float(p['kcal/mol']):>12.3f}"
          f"  {float(p['x']):>9.3f}  {float(p['y']):>9.3f}  {float(p['z']):>9.3f}")
    A("")
    A("  Note: globally equivalent extrema (same value) appear once each in the labels of the")
    A("  main figure; the full list above is kept for data cross-checking.")
    A("")
    A("-" * 78)
    A(" 6. Definitions / notes")
    A("-" * 78)
    A("  * A+ / A-      : surface area with ESP > 0 / < 0.")
    A("  * A_pol / nonpol: surface area with |ESP| > / <= 10 kcal/mol (Multiwfn default cut-off).")
    A("  * V_S_bar       : mean ESP over the whole 0.001 a.u. surface.")
    A("  * sigma^2_tot   : variance of ESP on the surface = <(V - V_S_bar)^2>.")
    A("  * MPI           : molecular polarity index, (1/A) * integral |V(r)| dS.")
    A("                    Ref: Carbon 171, 514 (2021), DOI 10.1016/j.carbon.2020.09.048")
    A("  * nu, Pi        : charge balance and internal charge separation from Multiwfn.")
    A("  * Data extracted from work/ESPext.log, *_extrema.csv and *_area_distribution.csv.")
    A("")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("saved", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
