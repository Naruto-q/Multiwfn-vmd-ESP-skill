---
name: multiwfn-esp-vmd
description: Automate molecular-surface electrostatic potential (ESP) analysis and visualization with Multiwfn, VMD, and Tachyon from wavefunction files such as .fch/.fchk, .molden, .wfn, and .wfx. Use for ESPpt/ESPiso/ESPiso_eV/ESPext workflows, VMD pt/iso/iso2/ext styles, Bader rho=0.001 surfaces, ESP color scales (classic framed axis or optional borderless scale with end values only), a.u./eV/kcal/mol conversion, surface minima/maxima, arrow-and-value annotations (VMD-rendered or post-processed), ESP-interval surface-area tables and bar charts, and reproducible top-view rendering.
create_source: super-agent-skill-creator
---

# Multiwfn ESP Analysis and VMD Visualization

`scripts/esp_workflow.py` orchestrates Multiwfn quantitative surface analysis, cube/PDB export, VMD plotting, Tachyon rendering, extrema annotation, and surface-area distribution histograms. It only reads the original wavefunction and does not modify global Multiwfn/VMD configuration.

## Default deliverable set for "ESP map + extrema labels + distribution plot" (established 2026-12)

Whenever the request is "ESP map + extrema labels + distribution plot" (or an equivalent wording), deliver all four items below, regardless of style and whether a unit is stated. Follow the user's style; when unspecified use `iso` and **default to `kcal/mol`** (use eV or a.u. only when requested):

| Deliverable | Description |
|---|---|
| `NAME_ESP_<style>_post_labels.tif` | All extrema annotated with leader lines (value-check version) |
| `NAME_ESP_<style>_post_labels_global.tif` | **Main figure**: only the global maximum and global minimum, each labeled once; thin slate-ink arrows, plain-text values (two decimals), scale 1.38 |
| `NAME_ESP_area_distribution.tif` | Surface-area distribution histogram over ESP intervals (CSV written alongside) |
| `NAME_ESP_summary.txt` | Statistical summary of V̄_S / σ²_tot / A+ / A− / A_pol / A_nonpol / MPI, etc. |

**Images are always TIFF at 300 ppi** (fixed by the user in 2026-12; no extra flag needed). Every bitmap produced by the scripts uses the `.tif` extension, TIFF with LZW compression, and a 300×300 ppi resolution tag. There is no PNG switch, and outputs must not be converted to PNG.

One command produces the full set:

```bash
python scripts/esp_workflow.py INPUT.fchk --output-dir RESULT --style iso --unit kcal/mol \
  --extrema --post-annotate --label-scope both --histogram \
  --multiwfn /path/to/Multiwfn --vmd /path/to/vmd --tachyon /path/to/tachyon_LINUXAMD64
```

- `--label-scope both` renders both the all-extrema and global-only post-annotated figures in one pass (global uses scale 1.38 by default).
- When `--extrema` and `--histogram` are both enabled, `export_summary.py` runs automatically and writes `NAME_ESP_summary.txt` (`--no-summary` disables it).
- Companion CSVs: `NAME_ESP_extrema.csv` and `NAME_ESP_area_distribution.csv`. The extra `_vmd_labels.tif` produced by `--annotate` is not part of the default deliverable set; do not present it unless asked.

## Workflow

1. Confirm that the input contains wavefunction information. Coordinate-only files such as `.xyz` and `.pdb` cannot be used for wavefunction-based ESP calculations.
2. Locate `Multiwfn`, `vmd`, and `tachyon_LINUXAMD64`. If they are not on `PATH`, pass absolute paths explicitly; do not modify Conda or shell configuration. README.md lists the prerequisites to install first (versions tested, download links, expected binary names per platform) — check it before concluding a binary is missing.
   When a wrapper script exists, **always pass the wrapper** (for example `atoms/bin/vmd`) instead of the bare `vmd_LINUXAMD64`. The wrapper sets `VMDDIR`/`TCL_LIBRARY`/`LD_LIBRARY_PATH`; otherwise `materials.dat` fails to load and GlassBubble degrades into an opaque surface.
   On Windows the defaults are `Multiwfn.exe`, `vmd.exe` (or a `vmdconsole.bat`/`vmd.bat` wrapper), and `tachyon_WIN32.exe`; on macOS they are `Multiwfn`, `vmd`, and `tachyon_MACOSXARM64`/`tachyon_MACOSX64`. With `--engine auto` the script generates and runs a `.bat` file on Windows and a `.sh` file on macOS, both modelled on Multiwfn's `examples/drawESP` scripts.
3. Choose a style: `iso2` (GlassBubble), `iso` (EdgyGlass), or `pt` (surface vertices).
4. Add `--extrema`, `--annotate` (in-scene VMD labels), `--post-annotate` (post-processed labels), and `--histogram` as needed.
5. Default rendering is 2000×1500 with 4 Tachyon threads. **Choose the view according to the "show all atoms and bonds" rule** (do not blindly use a top edge-on view; use `--rotate AXIS DEG` to reach an oblique or frontal view where no atoms overlap and no bond projection is too short). A user-specified view takes precedence. This rule is independent of unit (eV / kcal/mol / a.u.) and style (iso2 / iso / pt). Override `--render-threads` only when the user asks for a different thread count.
6. Before delivery, verify the TIFF (dimensions, 300 ppi tag, molecular integrity), the CSVs, the VMD logs, and the area sum. Do not declare success merely because the process exited or an image file exists.

## Standard command

```bash
python scripts/esp_workflow.py INPUT.fch \
  --output-dir RESULT_DIR \
  --style iso2 --unit kcal/mol \
  --extrema --annotate --post-annotate --histogram \
  --multiwfn /path/to/Multiwfn \
  --vmd /path/to/vmd \
  --tachyon /path/to/tachyon_LINUXAMD64
```

Use a Python installation with `matplotlib` and `Pillow`. For VMD-only rendering without a histogram or post-annotation, ImageMagick can replace Pillow.

- Compare both annotation methods: `--annotate --post-annotate`.
- Post-annotation only: `--post-annotate`.
- Fixed histogram range: `--range MIN MAX --bins N`.
- Fixed color scale: `--color-range LOW HIGH`; use the same range when comparing molecules.
- Surface grid spacing: `--spacing 0.15`, in Bohr. Smaller values are usually more accurate but slower.
- For `pt`, the PDB B-factor uses kcal/mol or eV; switch to `iso`/`iso2` when a.u. is required.
- Multiwfn invocation: `--engine auto` (default; `.bat` on Windows, `.sh` on macOS, direct stdin on Linux), `direct` (stdin redirection), `bat` (always generate a `.bat`; Windows only), or `sh` (always generate a POSIX shell script; non-Windows).

The output directory must not exist; the script refuses to overwrite an existing one. Final TIFF/CSV files sit at the root of the output directory, while intermediate files, input decks, logs, VMD scenes, and the manifest live in its `work/` subdirectory.

## Windows and macOS support

Windows is supported without WSL; macOS uses a plain `/bin/sh` launcher. Neither needs a POSIX shell to be configured by hand.

- Executable defaults follow the platform: Windows `Multiwfn.exe`, `vmd.exe` (or `vmdconsole.bat`/`vmd.bat`), `tachyon_WIN32.exe`; macOS `Multiwfn`, `vmd`, `tachyon_MACOSXARM64`/`tachyon_MACOSX64`; Linux `Multiwfn`, `vmd`, `tachyon_LINUXAMD64`. A directory can be passed to `--multiwfn`, `--vmd`, or `--tachyon`; the script looks for the platform default inside it. If `--tachyon` is omitted, Tachyon is also searched next to VMD (`tachyon_WIN32.exe` on Windows, `../lib/vmd/tachyon_LINUXAMD64` for Conda-style wrappers on Linux).
- `--engine auto` (default) picks the platform launcher: `.bat` on Windows, `.sh` on macOS, direct stdin on Linux.
- Windows `.bat` follows the `examples/drawESP` pattern: `cd /d "%~dp0"`, `Multiwfn.exe 1.fchk -ESPrhoiso 0.001 < ESPiso_auto.txt`, `exit /b 0`. The script runs it through `cmd /c`, so paths with spaces work and `%` is escaped as `%%`.
- macOS `.sh` is the same idea in POSIX shell: `cd "$(dirname "$0")" || exit 1`, then `'/path/to/Multiwfn' '1.fchk' '-ESPrhoiso' '0.001' < 'ESPiso_auto.txt'`. Arguments are single-quoted (embedded `'` becomes `'\''`), the file is written with LF endings and `chmod 755`, and it is run as `sh ESPiso_auto.sh`, so an unusual mount or missing exec bit cannot block execution.
- Input decks are written with CRLF on Windows and LF elsewhere. `--engine direct` (Python stdin redirection) remains available for troubleshooting on any platform; `--engine bat` is rejected outside Windows and `--engine sh` is rejected on Windows.
- VMD is invoked as `vmd.exe`/`vmd -dispdev text -e render.tcl`; Tachyon uses the same `-format BMP -res ... -numthreads ... -aasamples ...` arguments on every platform. The `.dat` scene file is the authoritative success signal even if a GUI-subsystem VMD writes little to the log.
- `compose_panel.py` shares the same resolver and launcher wrapping, so it also works with the Windows and macOS defaults.

## Plot style (user preferences, confirmed 2026-12)

- **Extrema spheres are shown by default**: unless stated otherwise, every ESP figure includes small spheres at the extrema (`--extrema`; yellow/orange = maximum, cyan = minimum). Only hide the spheres when the user explicitly says "no extrema spheres" (you may still run `--extrema` to obtain the data and hide the spheres in the final figure).
- **Default view**: unless stated otherwise, choose a view that shows **all atoms and all bonds** as clearly as possible: no overlapping atom projections, natural projected bond lengths (including C–H), and extrema spheres not occluded. `--rotate AXIS DEG` (repeatable) rotates the view after `display resetview` (for example, use `--rotate y -40` for oxirane to move from an edge-on view to an oblique view and avoid a severely shortened ring). A user-specified view takes precedence.
- The user prefers **iso2 with no annotations** in a "panel" layout: a large, centered molecule, even white margins, and a separate BWR color bar on the right.
- **Color bars must match across figures (fixed by the user in 2026-12)**: for the same molecule, the panel figure, annotated figure, and any variant must use exactly the same color range, ticks, and palette. For external use, take the workflow's `color_range` (an automatically chosen symmetric "nice" range) and copy it verbatim into `compose_panel.py`'s `--vmin/--vmax`; do not substitute an approximation such as ±35, which would make the two figures disagree. **This rule is unit-independent**: it applies to eV, kcal/mol, and a.u., and the color bars must still match after changing units.
- **Sparse color-bar ticks (fixed by the user in 2026-12)**: keep tick labels sparse, with **at most 5 ticks including both ends**. `compose_panel.py` automatically reduces more than 5 ticks to 5 evenly spaced ticks including the endpoints, and the horizontal color bar under post-annotated figures in `esp_workflow.py` always uses 5 ticks.
- **Area-distribution histogram style (fixed by the user in 2026-12, based on a reference figure)**: negative bars in light blue (`#A6D8F5` fill / `#3B8FD4` edge), positive bars in light red (`#F29B94` / `#D9473F`); y-axis `Area (%)`, x-axis `ESP (<unit>)`; a full black frame on all four sides, inward major and minor ticks on all four sides, bold axis labels and tick numbers; no grid, no title, no color bar, no bar-top values, and no annotation box in the upper-right corner. `plot_area()` already implements this, and the x-axis label and ticks follow `--unit` (eV / kcal/mol / a.u. all work; bar color depends only on sign, not on unit).

The native color bar from `esp_workflow.py` is pinned to the right edge of the viewport and overlaps the molecule when zoomed in; its default `scale by 0.95` also leaves too much whitespace. In addition, without `--extrema` the fixed ±20 kcal/mol scale clips the true extrema. Therefore build an unannotated iso2 figure in two steps:

1. Run `esp_workflow.py --style iso2 --unit kcal/mol --extrema` once (only to obtain the extrema and the cube/`render.tcl` in `work/`; do not deliver the TIF with spheres).
2. Re-render the molecule and composite the color bar with `scripts/compose_panel.py`:

```bash
python scripts/compose_panel.py --work-dir RESULT_DIR/work --output RESULT_DIR/NAME.tif \
  --vmin -45 --vmax 45 --tick-step 15 \
  --vmd /path/to/vmd --tachyon /path/to/tachyon_LINUXAMD64
```

- Choose the color scale as the nearest multiple of 5 that is **symmetric about 0 and just encloses both global extrema** (for example, extrema of −36.8 / +43.2 → ±45), so nothing is clipped and white = 0. For stronger red/blue contrast, render a second `*_highcontrast.tif` with a narrower range.
- `compose_panel.py` also writes 300 ppi TIFF, consistent with the other figures.
- `--scale` defaults to 1.6; above roughly 1.7 the molecule is cropped.
- Color-bar colors match VMD BWR ((0,0,1) → white → (1,0,0)), sampled from the native color bar.
- Most of the molecular surface has a small |ESP| because of the data itself (GlassBubble opacity 0.26 on a white background); do not hide this by compressing the color scale.

## Extrema annotation style (user preferences, confirmed 2026-12)

- On the main figure, **label only the global maximum and the global minimum, each once** (for symmetry-equivalent extrema with the same value, label only one, for example one of two equivalent O atoms). Keep spheres for the remaining extrema; do not cover the figure with 23 leader lines.
- `--post-annotate --label-scope global` labels only extrema with `global=True`. Each label is plain text in the form `+1.87 eV` (value plus unit), drawn in slate ink (`#2B3644`) with a thin tapered leader and a slim stealth arrowhead (3× supersampled anti-aliasing, tip pointing at the extremum, no circular anchor). Text uses the same color. Label placement depends on which half of the molecule contains the extremum: extrema in the upper part get labels **above** the molecule with the leader pointing down; the rest go in the empty space below the molecule with the leader pointing up, kept as short as possible and never cutting across the molecule. All extremum values use two decimals.
- `--post-scale 1.38`: scale of the base image used for post-annotation (the default 0.76 is too small). Label positions adapt to the bounding box of all extrema, so arrows and text do not press against the molecular surface after enlargement.
- Also keep a full-leader figure produced with `--label-scope all` (the default) as the **data-check** version; do not delete it.

## Data summary export (txt)

`scripts/export_summary.py --result-dir RESULT_DIR` reads `work/ESPext.log` and the two CSVs and writes `NAME_ESP_summary.txt`: surface geometry, total/positive/negative areas, **V̄_S, σ²_tot, A+, A−, A_pol, A_nonpol, MPI** (in both eV and kcal/mol, laid out like the (a)/(b) data blocks in the reference figure), polar threshold 10 kcal/mol, ν, Π, skewness, histogram annotation values (total area / bin count / bin width, text summary only; the figure no longer draws an annotation box), a 15-bin distribution table, and the extrema table. Run `--extrema` first, otherwise `ESPext.log` does not exist. MPI citation: Carbon 171, 514 (2021).

## Borderless colorbar (optional style; trigger phrase "borderless colorbar")

When the user asks for a "borderless colorbar", switch the color scale to the minimal style of the reference figure:
- The horizontal BWR gradient bar has **no outline, no tick marks, and no intermediate values**.
- Only the signed end values are shown at the left and right ends (for example `-2` / `+2`, `-45` / `+45`), vertically centered on the bar.
- The title such as `ESP (eV)` remains centered directly above the bar.
- Render at 3× supersampling in slate ink `#2B3648`.

Commands: `esp_workflow.py … --colorbar-style borderless` (the default remains `classic`); `compose_panel.py … --colorbar-style borderless` for iso2 panel figures (vertical bar on the right, showing only the top and bottom end values).

## Interpretation and delivery

- The default surface is the electron-density `0.001 a.u.` isosurface; `iso2` and `iso` differ in material style, not in isovalue.
- Yellow/orange spheres mark surface maxima and cyan spheres mark minima. Label values come from the Multiwfn surface-analysis log, never estimated from the image.
- Area distributions must come from main function 12, post-processing option 9; never treat vertex counts as areas.
- The isosurface cube, color axis, extrema labels, and histogram x-axis must use the same unit; areas are in Å².
- The sum of interval areas must match the Multiwfn total surface area (small rounding differences are acceptable).
- When the user asks to compare annotation methods, deliver both the VMD-annotated and post-annotated figures with identical data and viewpoint.
- All delivered bitmaps must be `.tif` at 300 ppi; do not generate or attach PNG versions.

See [references/workflow.md](references/workflow.md) for script mapping, version compatibility, and citation requirements.

## Change log (fixed in the local skill on 2026-12-14)

- **Added native Windows support**: platform-specific executable defaults (`Multiwfn.exe`, `vmd.exe`/`vmdconsole.bat`/`vmd.bat`, `tachyon_WIN32.exe`), installation-directory resolution, automatic Tachyon lookup next to VMD, CRLF input decks, and `--engine auto|direct|bat`. On Windows, `auto` generates a `.bat` file modelled on Multiwfn's `examples/drawESP` scripts (`cd /d "%~dp0"`, `Multiwfn.exe 1.fchk -ESPrhoiso 0.001 < deck.txt`, `exit /b 0`) and runs it through `cmd /c`; `compose_panel.py` shares the same resolver and wrapper.
- **Added macOS support via `sh`** (user request 2026-12-14: "Mac also just uses sh"): `IS_MACOS` / `platform_key()` drive platform-specific defaults (`Multiwfn`, `vmd`, `tachyon_MACOSXARM64`/`tachyon_MACOSX64`) and `--engine auto` now maps to `.sh` on macOS. `write_multiwfn_sh()` writes a `#!/bin/sh` launcher (`cd "$(dirname "$0")" || exit 1`, single-quoted arguments, `exit 0`, LF endings, mode 755) and it is executed as `sh ESPiso_auto.sh`; `--engine sh` forces it, and it is rejected on Windows just as `--engine bat` is rejected elsewhere. Platform tests moved to `tests/test_platform_support.py`.

- Global extrema annotation: dropped the magenta arrows in favor of slate ink (`#2B3644`) tapered leaders plus stealth arrowheads, 3× supersampled anti-aliasing, tips pointing at the extrema, no circular anchors; labels are plain text ("±value unit") in the same color.
- All extremum value labels use two decimals (the `digits` setting for eV in `UNITS` changed from 3 to 2; kcal/mol was already 2).
- Added optional `--colorbar-style borderless` (trigger phrase "borderless colorbar"): no outline, no tick marks, no intermediate values, only signed end values, title centered above; supported by both `esp_workflow.py` and `compose_panel.py`, with `classic` still the default.
- Default deliverable set and automatic export: `--label-scope both` produces both all-extrema and global-only figures; `--extrema` plus `--histogram` automatically generates `_ESP_summary.txt` (`--no-summary` disables it).
- **Fixed the bounding-box unpacking bug in `draw_global_callouts`** (2026-12-14, exposed by a real N-phenylpyrrole figure): `content_bbox()` returns PIL's `(x0, y0, x1, y1)`, but the old code unpacked it as `left, right, top, bottom`, so `top` actually received `x1` (approximately the image width). Every label was pushed near `base_y` and landed on the color bar. The code now unpacks `left, top, right, bottom`.
- Global extrema labels are now placed by region: when the target lies in the upper part of the molecule (`y < top + 0.35*(bottom-top)`), the label goes **above** the molecule with the leader pointing down; otherwise it stays in the empty space below. This avoids dragging a long leader from the bottom of the figure across the whole molecule when a maximum sits at the top.
- **Images are fixed to TIFF at 300 ppi** (set by the user on 2026-12-14): every bitmap from `esp_workflow.py` and `compose_panel.py` is now `.tif` (TIFF/LZW, 300×300 ppi), and PNG output was removed. `render_surface` checks dimensions and the ppi tag after conversion, and the manifest records `image_format`/`image_dpi`. The histogram changed from `dpi=220` to `savefig(dpi=300, format="tiff")`.
