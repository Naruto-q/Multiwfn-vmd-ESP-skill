#!/usr/bin/env python3
"""Reproducible Multiwfn + VMD molecular-surface ESP workflow."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

UNITS = {
    "au": {"factor": 1.0, "code": 1, "label": "a.u.", "digits": 5, "default_color": 0.03},
    "eV": {"factor": 27.2114, "code": 2, "label": "eV", "digits": 2, "default_color": 0.8},
    "kcal/mol": {"factor": 627.51, "code": 3, "label": "kcal/mol", "digits": 2, "default_color": 20.0},
}

# Every figure the workflow writes is a TIFF fixed at 300 ppi (journal submission default).
IMAGE_EXT = ".tif"
IMAGE_FORMAT = "TIFF"
IMAGE_DPI = 300
IMAGE_COMPRESSION = "tiff_lzw"
DPI_TAG = (IMAGE_DPI, IMAGE_DPI)

# Platforms differ in executable names and in how a stdin deck is fed to Multiwfn:
# Windows needs a .bat (cmd.exe redirection), macOS uses a .sh (POSIX sh redirection),
# Linux runs Multiwfn directly with stdin bound to the deck file.
IS_WINDOWS = os.name == "nt"
IS_MACOS = sys.platform == "darwin"

# Default launcher per platform: "bat" (Windows), "sh" (macOS), "direct" (Linux).
PLATFORM_ENGINE = {"windows": "bat", "macos": "sh", "linux": "direct"}


def platform_key() -> str:
    """Return the platform family used to pick executable names and the launcher."""
    if IS_WINDOWS:
        return "windows"
    if IS_MACOS:
        return "macos"
    return "linux"


def executable_names(kind: str) -> tuple[str, ...]:
    """Return platform-specific executable names in preference order."""
    platform = platform_key()
    if kind == "multiwfn":
        if platform == "windows":
            return ("Multiwfn.exe", "Multiwfn")
        if platform == "macos":
            return ("Multiwfn", "Multiwfn_noGUI", "Multiwfn_mac")
        return ("Multiwfn", "Multiwfn.exe")
    if kind == "vmd":
        if platform == "windows":
            return ("vmd.exe", "vmdconsole.bat", "vmd.bat", "vmd")
        if platform == "macos":
            return ("vmd", "vmd_MACOSXARM64", "vmd_MACOSX64")
        return ("vmd",)
    if kind == "tachyon":
        if platform == "windows":
            return ("tachyon_WIN32.exe", "tachyon_WIN32_SSE2.exe", "tachyon.exe")
        if platform == "macos":
            return ("tachyon_MACOSXARM64", "tachyon_MACOSX64", "tachyon")
        return ("tachyon_LINUXAMD64", "tachyon")
    raise ValueError(f"Unknown executable kind: {kind}")


def save_image(image, path: Path) -> None:
    """Write a PIL image as a 300 ppi LZW-compressed TIFF."""
    image.convert("RGB").save(path, format=IMAGE_FORMAT, dpi=DPI_TAG,
                              compression=IMAGE_COMPRESSION)
FLOAT = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"
EXT_RE = re.compile(r"^\s*(\*)?\s*(\d+)\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s*$")
AREA_RE = re.compile(r"^\s*(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s*$")


def fail(message: str) -> None:
    raise RuntimeError(message)


def nice_ceil(value: float) -> float:
    if value <= 0:
        return 1.0
    exponent = math.floor(math.log10(value))
    scale = 10 ** exponent
    fraction = value / scale
    for nice in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if fraction <= nice + 1e-12:
            return nice * scale
    return 10 * scale


def clean_number(value: float) -> float:
    return float(f"{value:.12g}")


def auto_color_range(extrema: list[dict], unit: str) -> tuple[float, float]:
    if not extrema:
        limit = UNITS[unit]["default_color"]
    else:
        values = [float(p[unit]) for p in extrema]
        limit = nice_ceil(max(abs(min(values)), abs(max(values))))
    return -clean_number(limit), clean_number(limit)


def auto_histogram_range(extrema: list[dict], unit: str, bins: int) -> tuple[float, float, int, float]:
    values = [float(p[unit]) for p in extrema]
    low, high = min(values), max(values)
    if math.isclose(low, high):
        low, high = low - 1, high + 1
    step = nice_ceil((high - low) / bins)
    lower = math.floor(low / step) * step
    upper = math.ceil(high / step) * step
    actual_bins = max(1, int(round((upper - lower) / step)))
    return clean_number(lower), clean_number(upper), actual_bins, clean_number(step)


def _is_executable_file(path: Path) -> bool:
    if not path.is_file():
        return False
    # Windows has no executable bit; PATHEXT decides what the shell can run.
    return True if IS_WINDOWS else os.access(path, os.X_OK)


def _candidate_paths(raw: Path) -> list[Path]:
    """Expand a Windows path without a suffix to the usual executable suffixes."""
    if not IS_WINDOWS or raw.suffix:
        return [raw]
    suffixes = (".exe", ".bat", ".cmd", ".com")
    return [raw.with_name(raw.name + suffix) for suffix in suffixes] + [raw]


def _tachyon_siblings(vmd: str) -> list[Path]:
    """Look for Tachyon next to VMD, in its lib/vmd, or in a macOS .app bundle."""
    vmd_path = Path(vmd).expanduser().resolve()
    roots = [
        vmd_path.parent,
        vmd_path.parent.parent / "lib" / "vmd",
        vmd_path.parent / "lib" / "vmd",
        # macOS bundle layout: VMD.app/Contents/MacOS/VMD + VMD.app/Contents/vmd/tachyon_*
        vmd_path.parent.parent / "vmd",
        vmd_path.parent.parent / "Resources" / "vmd",
    ]
    seen: set[Path] = set()
    candidates: list[Path] = []
    for root in roots:
        for name in executable_names("tachyon"):
            candidate = root / name
            if candidate not in seen:
                seen.add(candidate)
                candidates.append(candidate)
    return candidates


def resolve_executable(value: str | None, kind: str, search_from: str | None = None) -> str:
    names = executable_names(kind)
    if value:
        raw = Path(value).expanduser()
        candidates = [raw / name for name in names] if raw.is_dir() else _candidate_paths(raw)
        for candidate in candidates:
            if _is_executable_file(candidate):
                return str(candidate.resolve())
        found = shutil.which(value)
        if found:
            return found
        if IS_WINDOWS and not Path(value).suffix:
            for suffix in (".exe", ".bat", ".cmd", ".com"):
                found = shutil.which(value + suffix)
                if found:
                    return found
        fail(f"Executable not found or not executable: {value} (expected {', '.join(names)})")
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    if kind == "tachyon" and search_from:
        for candidate in _tachyon_siblings(search_from):
            if candidate.is_file():
                return str(candidate.resolve())
    fail(f"{names[0]} was not found in PATH; pass --{kind} explicitly")


def wrap_batch_command(cmd: list[str]) -> list[str]:
    """Run .bat/.cmd files through cmd.exe on Windows."""
    if IS_WINDOWS and cmd and Path(cmd[0]).suffix.lower() in (".bat", ".cmd"):
        return ["cmd", "/c", *cmd]
    return cmd


def run_command(cmd: list[str], cwd: Path, log_name: str, stdin_path: Path | None = None) -> None:
    cmd = wrap_batch_command(cmd)
    env = os.environ.copy()
    env.setdefault("OMP_STACKSIZE", "256M")
    with (cwd / log_name).open("w", encoding="utf-8") as log:
        if stdin_path is not None:
            with stdin_path.open("r", encoding="utf-8") as deck:
                proc = subprocess.run(cmd, cwd=cwd, stdin=deck, stdout=log, stderr=subprocess.STDOUT, env=env)
        else:
            proc = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env)
    if proc.returncode != 0:
        lines = (cwd / log_name).read_text(encoding="utf-8", errors="replace").splitlines()
        tail = "\n".join(lines[-25:])
        fail(f"Command failed ({proc.returncode}): {' '.join(cmd)}\nLog: {cwd / log_name}\n{tail}")


def write_deck(path: Path, lines: list[str]) -> None:
    # Multiwfn on Windows is happiest with native CRLF input decks.
    newline = "\r\n" if IS_WINDOWS else "\n"
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(newline.join(lines) + newline)


def _bat_quote(value: str | Path) -> str:
    return '"' + str(value).replace("%", "%%") + '"'


def _sh_quote(value: str | Path) -> str:
    """Single-quote a value for POSIX sh, escaping embedded single quotes."""
    return "'" + str(value).replace("'", "'\\''") + "'"


def write_multiwfn_bat(path: Path, multiwfn: str, input_name: str, deck_name: str,
                       extra_args: list[str] | None = None) -> None:
    """Write a small Windows batch file modelled on Multiwfn's drawESP examples."""
    arguments = " ".join([_bat_quote(input_name), *(extra_args or [])])
    lines = [
        "@echo off",
        "setlocal",
        'cd /d "%~dp0"',
        f"{_bat_quote(multiwfn)} {arguments} < {_bat_quote(deck_name)}",
        "exit /b 0",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write("\r\n".join(lines) + "\r\n")


def write_multiwfn_sh(path: Path, multiwfn: str, input_name: str, deck_name: str,
                      extra_args: list[str] | None = None) -> None:
    """Write a POSIX sh launcher, the macOS counterpart of the drawESP .bat files."""
    arguments = " ".join(_sh_quote(argument) for argument in [input_name, *(extra_args or [])])
    lines = [
        "#!/bin/sh",
        "# Generated by multiwfn-esp-vmd; equivalent to Multiwfn's examples/drawESP scripts.",
        "set -u",
        'cd "$(dirname "$0")" || exit 1',
        f"{_sh_quote(multiwfn)} {arguments} < {_sh_quote(deck_name)}",
        "exit 0",
    ]
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    path.chmod(0o755)


def resolve_engine(engine: str) -> str:
    """Expand `auto` to the platform default launcher: bat / sh / direct."""
    if engine != "auto":
        return engine
    return PLATFORM_ENGINE[platform_key()]


def run_multiwfn(work: Path, multiwfn: str, input_name: str, deck_name: str,
                 log_name: str, engine: str = "auto", extra_args: list[str] | None = None) -> None:
    """Invoke Multiwfn directly with a stdin deck, or through a generated .bat/.sh launcher."""
    extra_args = list(extra_args or [])
    mode = resolve_engine(engine)
    if mode == "bat":
        bat_name = Path(deck_name).with_suffix(".bat")
        write_multiwfn_bat(work / bat_name, multiwfn, input_name, deck_name, extra_args)
        run_command(["cmd", "/c", str(bat_name)], work, log_name)
    elif mode == "sh":
        sh_name = Path(deck_name).with_suffix(".sh")
        write_multiwfn_sh(work / sh_name, multiwfn, input_name, deck_name, extra_args)
        run_command(["sh", str(sh_name)], work, log_name)
    else:
        run_command([multiwfn, input_name, *extra_args], work, log_name, work / deck_name)


def calculate_isosurface(work: Path, multiwfn: str, unit: str, input_name: str,
                         engine: str = "auto") -> None:
    if unit == "au":
        # ESPiso.txt, with graceful exits after the two grid-data exports.
        deck = ["5", "1", "3", "2", "0", "5", "12", "1", "2", "0", "q"]
    else:
        # ESPiso_eV.txt; replacing 27.2114 by 627.51 produces kcal/mol.
        deck = [
            "5", "1", "3", "2", "0", "5", "12", "1", "2", "0", "r", "totesp.cub",
            "13", "11", "5", str(UNITS[unit]["factor"]), "0", "totesp.cub", "-1", "q",
        ]
    deck_path = work / "ESPiso_auto.txt"
    write_deck(deck_path, deck)
    run_multiwfn(work, multiwfn, input_name, deck_path.name, "ESPiso.log", engine,
                 extra_args=["-ESPrhoiso", "0.001"])
    for source, target in (("density.cub", "density1.cub"), ("totesp.cub", "ESP1.cub")):
        if not (work / source).is_file() or (work / source).stat().st_size == 0:
            fail(f"Multiwfn did not produce {source}; inspect {work / 'ESPiso.log'}")
        os.replace(work / source, work / target)


def calculate_surface(work: Path, multiwfn: str, spacing: float, input_name: str,
                      engine: str = "auto") -> None:
    # ESPpt.txt plus ESPext.txt; two -1 commands leave surface post-processing.
    deck = ["12", "3", str(spacing), "0", "5", "mol1.pdb", "6", "2", "-1", "-1", "q"]
    deck_path = work / "ESPext_auto.txt"
    write_deck(deck_path, deck)
    run_multiwfn(work, multiwfn, input_name, deck_path.name, "ESPext.log", engine)
    if not (work / "vtx.pdb").is_file():
        fail("vtx.pdb was not produced")
    os.replace(work / "vtx.pdb", work / "vtx1.pdb")
    for name in ("mol1.pdb", "surfanalysis.pdb"):
        if not (work / name).is_file() or (work / name).stat().st_size == 0:
            fail(f"Multiwfn did not produce {name}; inspect {work / 'ESPext.log'}")


def parse_extrema(log_path: Path) -> tuple[list[dict], dict]:
    extrema: list[dict] = []
    summary: dict = {}
    section = None
    for raw in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "The number of surface minima:" in raw:
            section = "minimum"
            continue
        if "The number of surface maxima:" in raw:
            section = "maximum"
            continue
        if "Summary of surface analysis" in raw:
            section = None
        if section:
            match = EXT_RE.match(raw)
            if match:
                values = [float(x) for x in match.groups()[2:]]
                extrema.append({
                    "type": section,
                    "index": int(match.group(2)),
                    "global": bool(match.group(1)),
                    "au": values[0], "eV": values[1], "kcal/mol": values[2],
                    "x": values[3], "y": values[4], "z": values[5],
                })
        match = re.search(r"Overall surface area:\s*(" + FLOAT + r")\s+Bohr\^2\s+\(\s*(" + FLOAT + r")\s+Angstrom\^2", raw)
        if match:
            summary["total_area_bohr2"] = float(match.group(1))
            summary["total_area_angstrom2"] = float(match.group(2))
        match = re.search(r"Minimal value:\s*(" + FLOAT + r")\s+kcal/mol\s+Maximal value:\s*(" + FLOAT + r")\s+kcal/mol", raw)
        if match:
            summary["minimum_kcal/mol"] = float(match.group(1))
            summary["maximum_kcal/mol"] = float(match.group(2))
    if not extrema:
        fail(f"No surface extrema could be parsed from {log_path}")
    return extrema, summary


def calculate_area(work: Path, multiwfn: str, spacing: float, unit: str,
                   lower: float, upper: float, bins: int, input_name: str,
                   engine: str = "auto") -> list[dict]:
    deck = [
        "12", "3", str(spacing), "0", "9", "all", f"{lower},{upper}", str(bins),
        str(UNITS[unit]["code"]), "-1", "-1", "q",
    ]
    deck_path = work / "ESParea_auto.txt"
    write_deck(deck_path, deck)
    run_multiwfn(work, multiwfn, input_name, deck_path.name, "ESParea.log", engine)
    rows: list[dict] = []
    in_table = False
    sum_area = None
    for raw in (work / "ESParea.log").read_text(encoding="utf-8", errors="replace").splitlines():
        if "Begin" in raw and "End" in raw and "Center" in raw and "Area" in raw:
            in_table = True
            continue
        if in_table and raw.strip().startswith("Sum:"):
            match = re.search(r"Sum:\s+(" + FLOAT + r")\s+(" + FLOAT + r")", raw)
            if match:
                sum_area = float(match.group(1))
            in_table = False
            continue
        if in_table:
            match = AREA_RE.match(raw)
            if match:
                begin, end, center, area, percent = map(float, match.groups())
                rows.append({"begin": begin, "end": end, "center": center,
                             "area_angstrom2": area, "percent": percent, "unit": UNITS[unit]["label"]})
    if len(rows) != bins:
        fail(f"Expected {bins} area intervals, parsed {len(rows)}; inspect {work / 'ESParea.log'}")
    if sum_area is None or not math.isclose(sum(r["area_angstrom2"] for r in rows), sum_area, abs_tol=0.002):
        fail("Area table sum check failed")
    return rows


def save_extrema_csv(path: Path, extrema: list[dict]) -> None:
    fields = ["type", "index", "global", "au", "eV", "kcal/mol", "x", "y", "z"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: p[key] for key in fields} for p in extrema)


def save_area_csv(path: Path, rows: list[dict]) -> None:
    fields = ["begin", "end", "center", "area_angstrom2", "percent", "unit"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def unit_value(point: dict, unit: str) -> float:
    return float(point[unit])


def annotation_layout(extrema: list[dict]) -> list[tuple[dict, float, float, float, float]]:
    xmax = max(abs(p["x"]) for p in extrema) + 1.6
    ymax = max(abs(p["y"]) for p in extrema) + 0.8
    zann = max(p["z"] for p in extrema) + 0.6
    groups = {False: [], True: []}
    for point in extrema:
        groups[point["x"] >= 0].append(point)
    result = []
    for right, points in groups.items():
        points.sort(key=lambda p: (p["y"], p["z"], p["type"]))
        count = len(points)
        for i, point in enumerate(points):
            y = point["y"] if count == 1 else -ymax + 2 * ymax * i / (count - 1)
            anchor_x = xmax if right else -xmax
            text_x = anchor_x - 1.55 if right else anchor_x - 2.25
            result.append((point, anchor_x, y, text_x, zann))
    return result


def build_vmd_script(work: Path, style: str, unit: str, color_low: float, color_high: float,
                     extrema: list[dict], annotate: bool, resolution: tuple[int, int],
                     script_name: str = "render.tcl", scene_name: str = "vmdscene.dat",
                     show_colorbar: bool = True, calibration: bool = False,
                     scale: float | None = None, rotations: list[tuple[str, float]] | None = None) -> None:
    lines = [
        "color scale method BWR", "color Display Background white", "axes location Off",
        "display depthcue off", "display projection Orthographic", "light 2 on", "light 3 on",
    ]
    if style in ("iso", "iso2"):
        lines += ["display rendermode Normal"]
        if style == "iso2":
            lines += [
                "material change outline GlassBubble 0.9",
                "material change opacity GlassBubble 0.26",
                "material change diffuse GlassBubble 0.7",
            ]
            material = "GlassBubble"
        else:
            lines += [
                "material change transmode EdgyGlass 1.0", "material change specular EdgyGlass 0.15",
                "material change shininess EdgyGlass 0.95", "material change opacity EdgyGlass 0.7",
                "material change outlinewidth EdgyGlass 0.9", "material change outline EdgyGlass 0.5",
            ]
            material = "EdgyGlass"
        lines += [
            "mol new density1.cub", "mol addfile ESP1.cub",
            "mol modstyle 0 0 CPK 1.000000 0.300000 22.000000 22.000000",
            "mol addrep 0", "mol modstyle 1 0 Isosurface 0.001000 0 0 0 1 1",
            f"mol modmaterial 1 0 {material}", "mol modcolor 1 0 Volume 1",
            f"mol scaleminmax 0 1 {color_low} {color_high}",
        ]
    else:
        lines += [
            "display rendermode Normal", "mol new mol1.pdb", "mol new vtx1.pdb",
            "mol modstyle 0 0 CPK 1.000000 0.300000 22.000000 22.000000",
            "mol modcolor 0 1 Beta", "mol modstyle 0 1 Points 4.0",
            f"mol scaleminmax 1 0 {color_low} {color_high}",
        ]
    if extrema:
        lines += [
            "mol new surfanalysis.pdb", "mol modstyle 0 top VDW 0.09 20",
            "mol modselect 0 top name C", "mol modcolor 0 top ColorID 32", "mol addrep top",
            "mol modstyle 1 top VDW 0.09 20", "mol modselect 1 top name O",
            "mol modcolor 1 top ColorID 21",
        ]
    default_scale = 0.76 if annotate or calibration else 0.95
    lines += ["display resetview"]
    for axis, deg in (rotations or []):
        lines.append(f"rotate {axis} by {deg:g}")
    lines.append(f"scale by {scale if scale is not None else default_scale}")
    if annotate:
        lines += [
            "set annmol [mol new]", 'mol rename $annmol "ESP extrema annotations"',
            "graphics $annmol color black", "graphics $annmol material Opaque",
            "proc esp_arrow {mol start end} {",
            "  set middle [vecadd $start [vecscale 0.88 [vecsub $end $start]]]",
            "  graphics $mol cylinder $start $middle radius 0.025 resolution 12 filled yes",
            "  graphics $mol cone $middle $end radius 0.085 resolution 16",
            "}",
        ]
        digits = UNITS[unit]["digits"]
        for point, ax, ay, tx, zann in annotation_layout(extrema):
            value = unit_value(point, unit)
            label = ("Max " if point["type"] == "maximum" else "Min ") + f"{value:+.{digits}f}"
            lines += [
                f"esp_arrow $annmol {{{ax:.6f} {ay:.6f} {zann:.6f}}} {{{point['x']:.6f} {point['y']:.6f} {zann:.6f}}}",
                f'graphics $annmol text {{{tx:.6f} {ay:.6f} {zann:.6f}}} "{label}" size 0.55',
            ]
        lines += [
            "set annview [molinfo 0 get {center_matrix rotate_matrix scale_matrix global_matrix}]",
            "molinfo $annmol set {center_matrix rotate_matrix scale_matrix global_matrix} $annview",
        ]
    if calibration:
        lines += [
            "set calmol [mol new]", 'mol rename $calmol "Pixel calibration markers"',
            "graphics $calmol color black", "graphics $calmol materials off",
        ]
        for point in extrema:
            lines.append(f"graphics $calmol sphere {{{point['x']:.8f} {point['y']:.8f} {point['z']:.8f}}} radius 0.000001 resolution 6")
        lines += [
            "set calview [molinfo 0 get {center_matrix rotate_matrix scale_matrix global_matrix}]",
            "molinfo $calmol set {center_matrix rotate_matrix scale_matrix global_matrix} $calview",
        ]
    # VMD's Color Scale Bar plugin uses the current BWR scale and explicit limits.
    if show_colorbar:
        lines += [
            "package require colorscalebar 1.4",
            f"::ColorScaleBar::color_scale_bar 1.4 0.08 0 0 {color_low} {color_high} 6 black 0 1.10 -0.70 1 0 1 1 {{ESP ({UNITS[unit]['label']})}}",
        ]
    lines += [f"render Tachyon {scene_name}", "quit"]
    (work / script_name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def render_surface(work: Path, vmd: str, tachyon: str, threads: int,
                   resolution: tuple[int, int], output_image: Path,
                   script_name: str = "render.tcl", scene_name: str = "vmdscene.dat",
                   bmp_name: str = "surface.bmp", log_suffix: str = "") -> None:
    vmd_log_name = f"VMD{log_suffix}.log"
    tachyon_log_name = f"Tachyon{log_suffix}.log"
    run_command([vmd, "-dispdev", "text", "-e", script_name], work, vmd_log_name)
    vmd_log = (work / vmd_log_name).read_text(encoding="utf-8", errors="replace")
    if "don't understand the command" in vmd_log or "Illegal rendering mode" in vmd_log:
        fail(f"VMD reported a scripting/rendering error; inspect {work / vmd_log_name}")
    if not (work / scene_name).is_file():
        fail(f"VMD did not create {scene_name}; inspect {work / vmd_log_name}")
    run_command([
        tachyon, scene_name, "-format", "BMP", "-o", bmp_name,
        "-res", str(resolution[0]), str(resolution[1]), "-numthreads", str(threads), "-aasamples", "24",
    ], work, tachyon_log_name)
    if not (work / bmp_name).is_file():
        fail(f"Tachyon did not create {bmp_name}")
    try:
        from PIL import Image
        with Image.open(work / bmp_name) as image:
            save_image(image, output_image)
        with Image.open(output_image) as image:
            if image.size != resolution:
                fail(f"Unexpected rendered image size: {image.size}")
            if abs(float(tuple(image.info.get("dpi", (0, 0)))[0]) - IMAGE_DPI) > 0.5:
                fail(f"Rendered TIFF is not tagged {IMAGE_DPI} ppi: {image.info.get('dpi')}")
    except ImportError:
        converter = shutil.which("magick") or shutil.which("convert")
        if not converter:
            fail("Pillow or ImageMagick is required to convert the BMP render to TIFF")
        run_command([converter, str(work / bmp_name), "-units", "PixelsPerInch",
                     "-density", str(IMAGE_DPI), str(output_image)], work, f"Convert{log_suffix}.log")


def recover_extrema_pixels(scene_path: Path, count: int, resolution: tuple[int, int]) -> list[tuple[float, float]]:
    text = scene_path.read_text(encoding="utf-8", errors="replace")
    sphere_re = re.compile(r"Sphere\s+Center\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+Rad\s+(" + FLOAT + r")")
    spheres = list(sphere_re.finditer(text))
    if len(spheres) < count:
        fail("Not enough spheres in the VMD scene for pixel calibration")
    markers = spheres[-count:]
    radii = [float(match.group(4)) for match in markers]
    if not radii or max(radii) > 0.0001:
        fail("Calibration markers were not the final tiny spheres in the VMD scene")
    zoom_match = re.search(r"^\s*Zoom\s+(" + FLOAT + r")", text, re.MULTILINE)
    center_match = re.search(r"^\s*Center\s+(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")", text, re.MULTILINE)
    if not zoom_match or not center_match:
        fail("Could not read the orthographic camera from the VMD scene")
    zoom = float(zoom_match.group(1))
    cx, cy = float(center_match.group(1)), float(center_match.group(2))
    width, height = resolution
    pixels = []
    for match in markers:
        x, y = float(match.group(1)), float(match.group(2))
        u = width / 2 + zoom * height * (x - cx)
        v = height / 2 - zoom * height * (y - cy)
        if not (0 <= u < width and 0 <= v < height):
            fail("A calibrated extrema point falls outside the rendered image")
        pixels.append((u, v))
    return pixels


def content_bbox(image, threshold: int = 10) -> tuple[int, int, int, int] | None:
    """Bounding box of non-white pixels (the rendered molecule surface)."""
    from PIL import Image, ImageChops
    rgb = image.convert("RGB")
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, (255, 255, 255)))
    mask = diff.convert("L").point(lambda v: 255 if v > threshold else 0)
    return mask.getbbox()


def draw_global_callouts(points: list[tuple[dict, tuple[float, float]]], unit: str,
                         width: int, height: int, font_path: str,
                         bbox: tuple[float, float, float, float] | None = None):
    """Refined callouts (supersampled RGBA overlay): ink tapered leader, slim stealth
    arrowhead and a ring anchor at the extremum, one per global extremum."""
    from PIL import Image, ImageDraw, ImageFont
    ss = 3
    layer = Image.new("RGBA", (width * ss, height * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    ink = (43, 54, 68, 255)
    halo = (255, 255, 255, 238)
    label_size = max(26, int(height * 0.028))
    font = ImageFont.truetype(font_path, label_size * ss)
    digits = UNITS[unit]["digits"]
    label_unit = UNITS[unit]["label"]
    cx = sum(t[0] for _, t in points) / len(points)
    if bbox:
        # content_bbox() returns PIL's (x0, y0, x1, y1) -- do not mistake y0 for `right`.
        left, top, right, bottom = bbox
    else:
        left = min(t[0] for _, t in points)
        right = max(t[0] for _, t in points)
        top = min(t[1] for _, t in points)
        bottom = max(t[1] for _, t in points)
    base_y = bottom + height * 0.060

    def s(value: float) -> float:
        return value * ss

    def direction(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < 1e-9:
            return 0.0, 0.0, 0.0
        return dx / length, dy / length, length

    def disc(center, radius, fill):
        draw.ellipse([s(center[0] - radius), s(center[1] - radius),
                      s(center[0] + radius), s(center[1] + radius)], fill=fill)

    def taper(p0, p1, w0, w1, fill):
        ux, uy, length = direction(p0, p1)
        if length < 1e-9:
            return
        px, py = -uy, ux
        draw.polygon([(s(p0[0] + px * w0 / 2), s(p0[1] + py * w0 / 2)),
                      (s(p1[0] + px * w1 / 2), s(p1[1] + py * w1 / 2)),
                      (s(p1[0] - px * w1 / 2), s(p1[1] - py * w1 / 2)),
                      (s(p0[0] - px * w0 / 2), s(p0[1] - py * w0 / 2))], fill=fill)
        disc(p0, w0 / 2, fill)

    def stealth(tip, ux, uy, length, half, notch, fill):
        bx, by = tip[0] - ux * length, tip[1] - uy * length
        nx, ny = tip[0] - ux * length * (1 - notch), tip[1] - uy * length * (1 - notch)
        px, py = -uy * half, ux * half
        draw.polygon([(s(tip[0]), s(tip[1])),
                      (s(bx + px), s(by + py)),
                      (s(nx), s(ny)),
                      (s(bx - px), s(by - py))], fill=fill)

    for point, target in points:
        text = f"{unit_value(point, unit):+.{digits}f} {label_unit}"
        tbox = draw.textbbox((0, 0), text, font=font)
        tw, th = (tbox[2] - tbox[0]) / ss, (tbox[3] - tbox[1]) / ss
        sign_x = -1 if target[0] < cx else 1
        tx = target[0] + sign_x * width * 0.045
        x0 = min(max(tx - tw / 2, width * 0.02), width * 0.98 - tw)
        # Extremes in the upper part of the molecule get the label above it, so the
        # leader stays short and never crosses the surface at a shallow angle.
        upper = target[1] < top + 0.35 * (bottom - top)
        if upper:
            y0 = max(top - height * 0.062 - th, height * 0.02)
            start = (x0 + tw * 0.5, y0 + th + 6)
        else:
            y0 = min(max(base_y, height * 0.02), height * 0.84 - th)
            start = (x0 + tw * 0.5, y0 - 6)
        ux, uy, length = direction(start, target)
        if length < 1:
            continue
        tip = (target[0] - ux * 8, target[1] - uy * 8)
        shaft_end = (tip[0] - ux * 18, tip[1] - uy * 18)
        taper(start, shaft_end, 9.0, 7.5, halo)
        stealth(tip, ux, uy, 30, 12.5, 0.28, halo)
        taper(start, shaft_end, 3.8, 2.4, ink)
        stealth(tip, ux, uy, 25, 8.2, 0.30, ink)
        draw.text((s(x0) - tbox[0], s(y0) - tbox[1]), text, font=font, fill=ink)
    return layer.resize((width, height), Image.LANCZOS)


def borderless_colorbar_layer(width: int, height: int, color_low: float, color_high: float,
                              unit: str, font_path: str):
    """Optional "borderless" scale (trigger phrase: 无边框刻度轴): frameless BWR gradient bar,
    no ticks or intermediate numbers, only signed end values left/right, title above.
    Supersampled 3x for smooth edges and text."""
    from PIL import Image, ImageDraw, ImageFont
    ss = 3
    layer = Image.new("RGBA", (width * ss, height * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    ink = (43, 54, 68, 255)
    bar_width, bar_height = int(width * 0.30), max(26, int(height * 0.022))
    bar_x, bar_y = (width - bar_width) // 2, int(height * 0.885)
    bar_w_px = bar_width * ss
    for i in range(bar_w_px):
        fraction = i / max(1, bar_w_px - 1)
        if fraction <= 0.5:
            t = fraction * 2
            color = (round(255 * t), round(255 * t), 255)
        else:
            t = (fraction - 0.5) * 2
            color = (255, round(255 * (1 - t)), round(255 * (1 - t)))
        draw.line([(bar_x * ss + i, bar_y * ss), (bar_x * ss + i, (bar_y + bar_height) * ss)],
                  fill=color + (255,))
    label_font = ImageFont.truetype(font_path, max(28, int(height * 0.026)) * ss)
    title_font = ImageFont.truetype(font_path, max(24, int(height * 0.022)) * ss)
    gap = 18
    mid_y = (bar_y + bar_height / 2) * ss
    low_text = f"{color_low:+g}"
    high_text = f"{color_high:+g}"
    draw.text(((bar_x - gap) * ss, mid_y), low_text, font=label_font, fill=ink, anchor="rm")
    draw.text(((bar_x + bar_width + gap) * ss, mid_y), high_text, font=label_font, fill=ink, anchor="lm")
    title = f"ESP ({UNITS[unit]['label']})"
    draw.text((width / 2 * ss, (bar_y - bar_height * 0.55) * ss), title, font=title_font, fill=ink, anchor="ms")
    return layer.resize((width, height), Image.LANCZOS)


def post_annotate(clean_image: Path, scene_path: Path, extrema: list[dict], unit: str,
                  color_low: float, color_high: float, resolution: tuple[int, int],
                  output_image: Path, scope: str = "all", colorbar_style: str = "classic") -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
        from matplotlib import font_manager
    except ImportError as exc:
        raise RuntimeError("Post annotation requires Pillow and matplotlib") from exc
    image = Image.open(clean_image).convert("RGBA")
    if image.size != resolution:
        fail("Clean render size changed before post annotation")
    width, height = resolution
    targets = recover_extrema_pixels(scene_path, len(extrema), resolution)
    draw = ImageDraw.Draw(image, "RGBA")
    font_path = font_manager.findfont("DejaVu Sans")
    font_size = max(20, int(height * 0.021))
    font = ImageFont.truetype(font_path, font_size)
    tick_font = ImageFont.truetype(font_path, max(16, int(font_size * 0.80)))
    box_width, box_height = int(width * 0.135), int(height * 0.040)
    boxes = []
    if scope == "global":
        overlay = draw_global_callouts([(p, t) for p, t in zip(extrema, targets) if p["global"]],
                                       unit, width, height, font_path, bbox=content_bbox(image))
        image = Image.alpha_composite(image, overlay)
        draw = ImageDraw.Draw(image, "RGBA")
    else:
        groups = {False: [], True: []}
        for point, target in zip(extrema, targets):
            groups[target[0] >= width / 2].append((point, target))
        for right, items in groups.items():
            items.sort(key=lambda item: (item[1][1], item[0]["z"], item[0]["type"]))
            count = len(items)
            for i, (point, target) in enumerate(items):
                cy = height * 0.18 if count == 1 else height * 0.15 + (height * 0.62) * i / (count - 1)
                x = width - int(width * 0.035) - box_width if right else int(width * 0.035)
                y = int(cy - box_height / 2)
                boxes.append((point, target, (x, y, x + box_width, y + box_height), right))
    # White halos keep arrows readable over both the surface and the background.
    for point, target, box, right in boxes:
        start = (box[0] if right else box[2], (box[1] + box[3]) / 2)
        dx, dy = target[0] - start[0], target[1] - start[1]
        length = math.hypot(dx, dy)
        if length < 1:
            continue
        ux, uy = dx / length, dy / length
        tip = (target[0] - ux * 5, target[1] - uy * 5)
        draw.line([start, tip], fill=(255, 255, 255, 235), width=9)
        draw.line([start, tip], fill=(30, 30, 30, 255), width=3)
        for head_length, head_width, color in ((25, 13, (255, 255, 255, 235)), (18, 8, (30, 30, 30, 255))):
            base = (tip[0] - ux * head_length, tip[1] - uy * head_length)
            perp = (-uy * head_width, ux * head_width)
            polygon = [tip, (base[0] + perp[0], base[1] + perp[1]), (base[0] - perp[0], base[1] - perp[1])]
            draw.polygon(polygon, fill=color)
    digits = UNITS[unit]["digits"]
    for point, target, box, right in boxes:
        draw.rounded_rectangle(box, radius=7, fill=(255, 255, 255, 232), outline=(100, 100, 100, 220), width=1)
        strip = (230, 153, 17, 255) if point["type"] == "maximum" else (0, 160, 175, 255)
        draw.rectangle((box[0], box[1], box[0] + 6, box[3]), fill=strip)
        label = ("Max " if point["type"] == "maximum" else "Min ") + f"{unit_value(point, unit):+.{digits}f}"
        text_box = draw.textbbox((0, 0), label, font=font)
        text_height = text_box[3] - text_box[1]
        draw.text((box[0] + 16, (box[1] + box[3] - text_height) / 2 - text_box[1]), label, font=font, fill=(20, 20, 20, 255))
    if colorbar_style == "borderless":
        image = Image.alpha_composite(image, borderless_colorbar_layer(
            width, height, color_low, color_high, unit, font_path))
        save_image(image, output_image)
        return
    # Horizontal BWR color scale in the bottom whitespace.
    bar_width, bar_height = int(width * 0.28), max(20, int(height * 0.016))
    bar_x, bar_y = (width - bar_width) // 2, int(height * 0.89)
    for x in range(bar_width):
        fraction = x / max(1, bar_width - 1)
        if fraction <= 0.5:
            t = fraction * 2
            color = tuple(round(255 * t) if i < 2 else 255 for i in range(3))
        else:
            t = (fraction - 0.5) * 2
            color = (255, round(255 * (1 - t)), round(255 * (1 - t)))
        draw.line([(bar_x + x, bar_y), (bar_x + x, bar_y + bar_height)], fill=color + (255,))
    draw.rectangle((bar_x, bar_y, bar_x + bar_width, bar_y + bar_height), outline=(30, 30, 30, 255), width=2)
    title = f"ESP ({UNITS[unit]['label']})"
    title_box = draw.textbbox((0, 0), title, font=font)
    draw.text((width / 2 - (title_box[2] - title_box[0]) / 2, bar_y - font_size - 12), title, font=font, fill=(20, 20, 20, 255))
    for i in range(5):
        value = color_low + (color_high - color_low) * i / 4
        x = bar_x + bar_width * i / 4
        draw.line([(x, bar_y + bar_height), (x, bar_y + bar_height + 8)], fill=(30, 30, 30, 255), width=2)
        tick = f"{value:.2f}"
        if "." in tick:
            tick = tick.rstrip("0").rstrip(".")
        tick_box = draw.textbbox((0, 0), tick, font=tick_font)
        draw.text((x - (tick_box[2] - tick_box[0]) / 2, bar_y + bar_height + 12), tick, font=tick_font, fill=(20, 20, 20, 255))
    save_image(image, output_image)


def plot_area(rows: list[dict], unit: str, output_image: Path, color_low: float, color_high: float,
              molecule_name: str) -> None:
    """Reference-style ESP surface-area histogram.

    Bars are coloured by sign (negative = light blue, positive = salmon red),
    the y axis is the percentage of the total surface area, the plot has a full
    box frame with inward ticks and no grid / title / colour bar / value labels.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.ticker import AutoMinorLocator, MaxNLocator
    except ImportError as exc:
        raise RuntimeError("matplotlib is required for the area-distribution TIFF; run with a Python environment that provides it") from exc
    centers = [float(r["center"]) for r in rows]
    percents = [float(r["percent"]) for r in rows]
    width = float(rows[0]["end"]) - float(rows[0]["begin"])
    neg_fill, neg_edge = "#A6D8F5", "#3B8FD4"
    pos_fill, pos_edge = "#F29B94", "#D9473F"
    colors = [neg_fill if c < 0 else pos_fill for c in centers]
    edges = [neg_edge if c < 0 else pos_edge for c in centers]

    fig, ax = plt.subplots(figsize=(6.4, 4.6), dpi=220)
    ax.bar(centers, percents, width=width * 0.94, color=colors, edgecolor=edges,
           linewidth=0.9, zorder=2)
    ax.set_xlabel(f"ESP ({UNITS[unit]['label']})", fontsize=15, fontweight="bold", labelpad=6)
    ax.set_ylabel("Area (%)", fontsize=15, fontweight="bold", labelpad=6)

    edges_x = [float(rows[0]["begin"])] + [float(r["end"]) for r in rows]
    x0, x1 = edges_x[0], edges_x[-1]
    ax.set_xlim(x0, x1)
    ymax = max(percents)
    ax.set_ylim(0, ymax * 1.12)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=8, steps=[1, 2, 2.5, 5, 10]))
    ax.xaxis.set_major_locator(MaxNLocator(nbins=10, steps=[1, 2, 2.5, 5, 10]))
    ax.xaxis.set_minor_locator(AutoMinorLocator(5))
    ax.yaxis.set_minor_locator(AutoMinorLocator(2))
    ax.tick_params(axis="both", which="major", direction="in", length=5, width=1.1,
                   top=True, right=True, labelsize=12, pad=5)
    ax.tick_params(axis="both", which="minor", direction="in", length=3, width=0.9,
                   top=True, right=True)
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_fontweight("bold")
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.2)
        spine.set_color("black")
    ax.grid(False)
    fig.tight_layout()
    output_image.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_image, dpi=IMAGE_DPI, format="tiff", facecolor="white",
                pil_kwargs={"compression": IMAGE_COMPRESSION})
    plt.close(fig)


def parse_resolution(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)[xX](\d+)", value)
    if not match:
        raise argparse.ArgumentTypeError("resolution must be WIDTHxHEIGHT, e.g. 2000x1500")
    width, height = map(int, match.groups())
    if width < 400 or height < 300:
        raise argparse.ArgumentTypeError("resolution is too small")
    return width, height


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Wavefunction file readable by Multiwfn")
    parser.add_argument("--output-dir", type=Path, required=True, help="New output directory (must not exist)")
    parser.add_argument("--style", choices=("iso2", "iso", "pt"), default="iso2")
    parser.add_argument("--unit", choices=tuple(UNITS), default="kcal/mol")
    parser.add_argument("--extrema", action="store_true", help="Run surface analysis and show extrema")
    parser.add_argument("--annotate", action="store_true", help="Render VMD arrow + value labels in top view")
    parser.add_argument("--post-annotate", action="store_true", help="Render a clean scene, then overlay arrow + value labels")
    parser.add_argument("--histogram", action="store_true", help="Calculate and plot ESP surface-area distribution")
    parser.add_argument("--colorbar-style", choices=("classic", "borderless"), default="classic",
                        help="Color-scale axis style: classic (box + ticks) or borderless (no frame/ticks, end values only; 无边框刻度轴)")
    parser.add_argument("--label-scope", choices=("all", "global", "both"), default="all",
                        help="Which extrema receive post-annotate callouts: all points, only the global max/min, or both figures")
    parser.add_argument("--no-summary", action="store_true",
                        help="Do not auto-export NAME_ESP_summary.txt when both --extrema and --histogram are used")
    parser.add_argument("--post-scale", type=float, default=None,
                        help="Override VMD 'scale by' for the post-annotate clean render (default 0.76)")
    parser.add_argument("--bins", type=int, default=14, help="Target/default histogram interval count")
    parser.add_argument("--range", dest="hist_range", type=float, nargs=2, metavar=("MIN", "MAX"))
    parser.add_argument("--color-range", type=float, nargs=2, metavar=("LOW", "HIGH"))
    parser.add_argument("--spacing", type=float, default=0.15, help="Surface grid spacing in Bohr")
    parser.add_argument("--view", choices=("top",), default="top")
    parser.add_argument("--rotate", nargs=2, metavar=("AXIS", "DEG"), action="append", default=[],
                        help="Rotate view after resetview, e.g. --rotate y 30 (axis x/y/z, repeatable); "
                             "use it to orient the molecule so all atoms are clearly visible")
    parser.add_argument("--multiwfn")
    parser.add_argument("--vmd")
    parser.add_argument("--tachyon")
    parser.add_argument("--engine", choices=("auto", "direct", "bat", "sh"), default="auto",
                        help="How to invoke Multiwfn: auto (.bat on Windows, .sh on macOS, direct stdin on "
                             "Linux), direct (stdin redirection), bat (Windows batch file), "
                             "or sh (POSIX shell script)")
    parser.add_argument("--render-threads", type=int, default=4)
    parser.add_argument("--resolution", type=parse_resolution, default=(2000, 1500))
    args = parser.parse_args()

    if args.engine == "bat" and not IS_WINDOWS:
        fail("--engine bat requires Windows; use --engine sh on macOS, or direct/auto elsewhere")
    if args.engine == "sh" and IS_WINDOWS:
        fail("--engine sh requires a POSIX shell; use --engine bat or auto on Windows")

    source = args.input.expanduser().resolve()
    if not source.is_file():
        fail(f"Input file does not exist: {source}")
    if args.bins < 2 or args.spacing <= 0 or args.render_threads < 1:
        fail("bins must be >=2, spacing >0, and render-threads >=1")
    for axis, deg in args.rotate:
        if axis not in ("x", "y", "z"):
            fail(f"--rotate axis must be x/y/z, got {axis!r}")
        try:
            float(deg)
        except ValueError:
            fail(f"--rotate DEG must be numeric, got {deg!r}")
    args.rotate = [(axis, float(deg)) for axis, deg in args.rotate]
    if args.style == "pt" and args.unit == "au":
        fail("pt uses PDB B-factor values and does not support --unit au; use iso/iso2 or select eV/kcal/mol")
    need_surface = args.extrema or args.annotate or args.post_annotate or args.histogram or args.style == "pt"
    if args.output_dir.exists():
        fail(f"Output directory already exists; refusing to overwrite: {args.output_dir}")
    output = args.output_dir.expanduser().resolve()
    work = output / "work"
    work.mkdir(parents=True)

    multiwfn = resolve_executable(args.multiwfn, "multiwfn")
    vmd = resolve_executable(args.vmd, "vmd")
    tachyon = resolve_executable(args.tachyon, "tachyon", search_from=vmd)
    # Keep the original suffix so Multiwfn can read .fch, .fchk, .molden, .wfn, and .wfx alike.
    input_name = "1" + (source.suffix.lower() or ".fchk")
    shutil.copy2(source, work / input_name)
    (work / "input_name.txt").write_text(source.name, encoding="utf-8")
    settings = Path(multiwfn).parent / "settings.ini"
    if settings.is_file():
        shutil.copy2(settings, work / "settings.ini")

    extrema: list[dict] = []
    summary: dict = {}
    if args.style in ("iso", "iso2"):
        calculate_isosurface(work, multiwfn, args.unit, input_name, args.engine)
    if need_surface:
        calculate_surface(work, multiwfn, args.spacing, input_name, args.engine)
        extrema, summary = parse_extrema(work / "ESPext.log")
        save_extrema_csv(output / f"{source.stem}_ESP_extrema.csv", extrema)

    if args.color_range:
        color_low, color_high = args.color_range
        if not color_low < color_high:
            fail("color-range LOW must be smaller than HIGH")
    else:
        color_low, color_high = auto_color_range(extrema, args.unit)
    if args.hist_range:
        hist_low, hist_high = args.hist_range
        if not hist_low < hist_high:
            fail("range MIN must be smaller than MAX")
        hist_bins = args.bins
        hist_step = (hist_high - hist_low) / hist_bins
    else:
        hist_low, hist_high, hist_bins, hist_step = auto_histogram_range(extrema, args.unit, args.bins) if args.histogram else (0, 0, args.bins, 0)

    shown_extrema = extrema if args.extrema or args.annotate or args.post_annotate else []
    outputs = []
    if args.annotate or not args.post_annotate:
        suffix = "_vmd_labels" if args.annotate else ""
        surface_image = output / f"{source.stem}_ESP_{args.style}{suffix}{IMAGE_EXT}"
        build_vmd_script(work, args.style, args.unit, color_low, color_high,
                         shown_extrema, args.annotate, args.resolution, rotations=args.rotate)
        render_surface(work, vmd, tachyon, args.render_threads, args.resolution, surface_image)
        outputs.append(surface_image)
    if args.post_annotate:
        scopes = ["all", "global"] if args.label_scope == "both" else [args.label_scope]
        for scope in scopes:
            suffix = "_global" if scope == "global" else ""
            if args.post_scale is not None:
                scale = args.post_scale
            else:
                scale = 1.38 if scope == "global" else None
            tcl_name, scene_name = f"render_post{suffix}.tcl", f"vmdscene_post{suffix}.dat"
            build_vmd_script(work, args.style, args.unit, color_low, color_high, shown_extrema, False,
                             args.resolution, script_name=tcl_name, scene_name=scene_name,
                             show_colorbar=False, calibration=True, scale=scale, rotations=args.rotate)
            clean_image = work / f"post_clean{suffix}{IMAGE_EXT}"
            render_surface(work, vmd, tachyon, args.render_threads, args.resolution, clean_image,
                           script_name=tcl_name, scene_name=scene_name,
                           bmp_name=f"surface_post{suffix}.bmp", log_suffix=f"_post{suffix}")
            post_image = output / f"{source.stem}_ESP_{args.style}_post_labels{suffix}{IMAGE_EXT}"
            post_annotate(clean_image, work / scene_name, extrema, args.unit,
                          color_low, color_high, args.resolution, post_image, scope=scope,
                          colorbar_style=args.colorbar_style)
            outputs.append(post_image)

    if args.extrema or args.annotate or args.post_annotate:
        outputs.append(output / f"{source.stem}_ESP_extrema.csv")
    if args.histogram:
        rows = calculate_area(work, multiwfn, args.spacing, args.unit, hist_low, hist_high,
                              hist_bins, input_name, args.engine)
        area_csv = output / f"{source.stem}_ESP_area_distribution.csv"
        area_image = output / f"{source.stem}_ESP_area_distribution{IMAGE_EXT}"
        save_area_csv(area_csv, rows)
        plot_area(rows, args.unit, area_image, color_low, color_high, source.stem)
        outputs += [area_csv, area_image]
        total = sum(row["area_angstrom2"] for row in rows)
        if "total_area_angstrom2" in summary and not math.isclose(total, summary["total_area_angstrom2"], abs_tol=0.01):
            fail(f"Histogram area {total} differs from surface area {summary['total_area_angstrom2']}")
        summary["histogram_area_angstrom2"] = total
        summary["histogram_range"] = [hist_low, hist_high]
        summary["histogram_bins"] = hist_bins
        summary["histogram_step"] = hist_step

        if args.extrema and not args.no_summary:
            summary_txt = output / f"{source.stem}_ESP_summary.txt"
            proc = subprocess.run([sys.executable, str(Path(__file__).with_name("export_summary.py")),
                                   "--result-dir", str(output), "--output", str(summary_txt)],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if proc.returncode == 0 and summary_txt.is_file():
                outputs.append(summary_txt)

    manifest = {
        "input": str(source), "style": args.style, "view": args.view, "surface_rho_au": 0.001,
        "surface_spacing_bohr": args.spacing, "unit": UNITS[args.unit]["label"],
        "engine": args.engine, "engine_effective": resolve_engine(args.engine),
        "platform": platform_key(),
        "executables": {"multiwfn": multiwfn, "vmd": vmd, "tachyon": tachyon},
        "image_format": IMAGE_FORMAT, "image_dpi": IMAGE_DPI, "image_compression": IMAGE_COMPRESSION,
        "color_range": [color_low, color_high], "colorbar_style": args.colorbar_style,
        "render_threads": args.render_threads,
        "resolution": list(args.resolution), "extrema_count": len(extrema),
        "annotation_modes": [name for name, enabled in (("vmd", args.annotate), ("post", args.post_annotate)) if enabled],
        "maxima_count": sum(p["type"] == "maximum" for p in extrema),
        "minima_count": sum(p["type"] == "minimum" for p in extrema),
        "summary": summary, "outputs": [str(path) for path in outputs],
        "references": ["http://sobereva.com/443", "http://sobereva.com/196"],
    }
    (work / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
