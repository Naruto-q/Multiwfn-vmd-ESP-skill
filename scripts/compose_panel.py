#!/usr/bin/env python3
"""Compose a panel-style ESP figure (molecule + BWR color bar) from an esp_workflow.py work dir.

Why this exists
---------------
esp_workflow.py renders the molecule and VMD's own colorscalebar in one scene.  The
colorscalebar is anchored to the right edge of the viewport, so the molecule cannot be
enlarged without colliding with the bar, and the default ``scale by 0.95`` leaves a lot of
whitespace.  By default the color range is also a fixed +-20 kcal/mol unless ``--color-range``
is given, which clips most real surfaces.

This script re-renders only the molecule from the already generated ``work/render.tcl``
(no Multiwfn rerun, cubes are reused), crops to content, and draws the color bar in post
using the exact VMD BWR colours (blue -> white -> red, sampled from a native bar).

Usage
-----
python scripts/compose_panel.py --work-dir RESULT_DIR/work --output RESULT_DIR/NAME.tif \
    --vmin -45 --vmax 45 --tick-step 15 \
    --vmd /path/to/vmd --tachyon /path/to/tachyon_LINUXAMD64

Platform defaults come from esp_workflow: Windows uses vmd.exe (or
vmdconsole.bat/vmd.bat) and tachyon_WIN32.exe, macOS uses vmd and
tachyon_MACOSXARM64/tachyon_MACOSX64. Tachyon is also found automatically next to VMD.

Typical flow
------------
1. Run esp_workflow.py with --style iso2 --unit kcal/mol --extrema (only to obtain the
   global extrema in the CSV; the annotated figure is ignored) or reuse numbers you already have.
2. Pick a symmetric range that brackets both extrema, e.g. ceil(max|v|) rounded to 5.
3. Run this script twice if you want a higher-contrast variant with a narrower range.

The output is always a 300 ppi LZW-compressed TIFF, matching every other figure produced
by this skill.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parent))
from esp_workflow import resolve_executable, wrap_batch_command

IMAGE_DPI = 300
IMAGE_COMPRESSION = "tiff_lzw"


def build_tcl(base: str, vmin: float, vmax: float, scale: float, scene: str) -> str:
    lines = [l for l in base.splitlines() if "ColorScaleBar" not in l]
    tcl = "\n".join(lines) + "\n"
    tcl = re.sub(r"mol scaleminmax 0 1 .*", f"mol scaleminmax 0 1 {vmin} {vmax}", tcl)
    tcl = re.sub(r"scale by .*", f"scale by {scale}", tcl)
    tcl = re.sub(r"render Tachyon \S+", f"render Tachyon {scene}", tcl)
    return tcl


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--work-dir", type=Path, required=True, help="work/ dir produced by esp_workflow.py")
    p.add_argument("--output", type=Path, required=True, help="final TIFF path (.tif, written at 300 ppi)")
    p.add_argument("--vmin", type=float, required=True, help="color bar lower limit (kcal/mol)")
    p.add_argument("--vmax", type=float, required=True, help="color bar upper limit (kcal/mol)")
    p.add_argument("--tick-step", type=float, default=None, help="color bar tick spacing (default: range/3)")
    p.add_argument("--scale", type=float, default=1.6, help="VMD 'scale by' factor for the molecule (max ~1.7)")
    p.add_argument("--resolution", default="2400x1800", help="molecule render resolution, WxH")
    p.add_argument("--aasamples", type=int, default=24)
    p.add_argument("--pad", type=int, default=75, help="white margin kept around the molecule crop (px)")
    p.add_argument("--vmd", default=None)
    p.add_argument("--tachyon", default=None)
    p.add_argument("--title", default="ESP (kcal/mol)")
    p.add_argument("--colorbar-style", choices=("classic", "borderless"), default="classic",
                   help="classic: framed axis with ticks; borderless: no frame/ticks, end values only (无边框刻度轴)")
    p.add_argument("--threads", type=int, default=4)
    args = p.parse_args()

    work = args.work_dir.resolve()
    vmd = resolve_executable(args.vmd, "vmd")
    tachyon = resolve_executable(args.tachyon, "tachyon", search_from=vmd)
    base = (work / "render.tcl").read_text()
    w, h = (int(v) for v in args.resolution.lower().split("x"))
    vmin, vmax = args.vmin, args.vmax
    step = args.tick_step or (vmax - vmin) / 6.0

    scene, bmp, tcl_name = "vmdscene_panel.dat", "panel.bmp", "render_panel.tcl"
    (work / tcl_name).write_text(build_tcl(base, vmin, vmax, args.scale, scene))

    subprocess.run(wrap_batch_command([vmd, "-dispdev", "text", "-e", tcl_name]), cwd=work,
                   stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    if not (work / scene).is_file():
        print("VMD did not create the scene file", file=sys.stderr)
        return 1
    subprocess.run(wrap_batch_command([tachyon, scene, "-format", "BMP", "-o", bmp,
                                       "-res", str(w), str(h), "-numthreads", str(args.threads),
                                       "-aasamples", str(args.aasamples)]),
                   cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

    im = Image.open(work / bmp).convert("RGB")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    box = ImageChops.difference(im, bg).getbbox()
    if not box:
        print("rendered image is blank", file=sys.stderr)
        return 1
    p_ = args.pad
    box = (max(0, box[0] - p_), max(0, box[1] - p_), min(im.size[0], box[2] + p_), min(im.size[1], box[3] + p_))
    mol = im.crop(box)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list(
        "bwr_vmd", [(0.0, (0, 0, 1)), (0.5, (1, 1, 1)), (1.0, (1, 0, 0))])

    fig = plt.figure(figsize=(12, 6.3), dpi=IMAGE_DPI, facecolor="white")
    ax = fig.add_axes([0.02, 0.04, 0.715, 0.90])
    ax.imshow(np.asarray(mol), aspect="equal")
    ax.set_axis_off()

    axb = fig.add_axes([0.795, 0.17, 0.015, 0.66])
    axb.imshow(np.linspace(0, 1, 512).reshape(-1, 1), cmap=cmap,
               extent=[0, 1, vmin, vmax], aspect="auto", origin="lower")
    axb.set_xlim(0, 1)
    axb.set_xticks([])
    axb.set_ylim(vmin, vmax)
    axb.yaxis.set_ticks_position("right")
    if args.colorbar_style == "borderless":
        axb.set_yticks([vmin, vmax])
        axb.set_yticklabels([f"{vmin:+g}", f"{vmax:+g}"], fontsize=17)
        axb.tick_params(axis="y", length=0, pad=9)
        for spine in axb.spines.values():
            spine.set_visible(False)
        axb.set_title(args.title, fontsize=15, pad=14, loc="center")
    else:
        ticks = np.arange(vmin, vmax + 1e-9, step)
        if len(ticks) > 5:
            # keep the color scale readable: label at most 5 points including both ends
            ticks = np.linspace(vmin, vmax, 5)
        axb.set_yticks(ticks)
        axb.set_yticklabels([f"{t:.1f}" if abs(t * 10 - round(t * 10)) > 1e-6 else f"{t:g}" for t in ticks], fontsize=15)
        axb.tick_params(axis="y", length=6, width=1.1, direction="out", pad=6)
        for spine in axb.spines.values():
            spine.set_linewidth(1.0)
        axb.set_title(args.title, fontsize=14, pad=12, loc="left")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=IMAGE_DPI, format="tiff", facecolor="white",
                pil_kwargs={"compression": IMAGE_COMPRESSION})
    plt.close(fig)
    print(f"saved {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
