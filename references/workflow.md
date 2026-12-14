# Workflow and Compatibility Reference

## Contents

- Inputs, dependencies, and paths
- Script mapping
- Common commands
- Outputs and verification
- Version compatibility and troubleshooting
- Method sources and citations

## Inputs, dependencies, and paths

The input must be a file that Multiwfn can read and that contains wavefunction information, such as `.fch/.fchk`, `.molden`, `.wfn`, or `.wfx`. Coordinate-only files such as `.xyz` or `.pdb` cannot be used for wavefunction-based ESP calculations.

Prepare the following executables; when they are not on `PATH`, pass absolute paths as arguments (see README.md for versions tested, download links, and the expected binary name per platform):

- `--multiwfn`: Multiwfn.
- `--vmd`: VMD — pass the wrapper (`bin/vmd`, `VMD.app/Contents/MacOS/VMD`, `vmdconsole.bat`), not the raw rendering binary.
- `--tachyon`: the Tachyon bundled with VMD (`lib/vmd/tachyon_LINUXAMD64`, `tachyon_WIN32.exe`, `Contents/vmd/tachyon_MACOSXARM64`); it is found automatically when the flag is omitted.

Use a Python installation with `matplotlib` and `Pillow`. `--histogram` and `--post-annotate` require both libraries; for plain VMD rendering that only converts BMP to **300 ppi TIFF**, ImageMagick can replace Pillow.

Output images are always TIFF (`.tif`, LZW compression, 300×300 ppi resolution tag). Neither script writes PNG anymore.

The scripts copy only the input wavefunction and `settings.ini` into `work/` under the output directory; they do not modify the original files or global Multiwfn/VMD configuration. The output directory must not already exist, which prevents overwriting previous results.

## Script mapping

The default molecular surface is the electron-density `rho = 0.001 a.u.` isosurface.

| Original reference workflow | Automated implementation |
|---|---|
| `ESPiso.txt` / `ESPiso.sh` | Exports density and ESP cubes; `iso` uses EdgyGlass, `iso2` uses GlassBubble |
| `ESPiso_eV.txt` / `.bat` | Converts cube values between units; eV factor 27.2114, kcal/mol factor 627.51 |
| `ESPpt.txt` / `ESPpt.sh` | Quantitative surface analysis and surface-vertex PDB export; `pt` colors by the PDB B-factor |
| `ESPext.txt` / `ESPext.sh` | Writes `surfanalysis.pdb` and parses minima, maxima, and total surface area |
| `VMDrender_full.sh` | Generates a Tachyon scene in VMD text mode, then renders with the requested thread count and resolution |
| Surface-analysis post-processing option 9 | Computes surface areas for specified ESP intervals, exports CSV, and draws the histogram |
| Panel figure with post-composited color bar | `compose_panel.py` reads `work/render.tcl`, removes ColorScaleBar, re-renders the enlarged molecule, and composites a BWR color bar with matplotlib |
| Borderless colorbar | `esp_workflow.py --colorbar-style borderless` (horizontal bar under post-annotated figures) or `compose_panel.py --colorbar-style borderless` (vertical bar for panel figures): no frame, no ticks, only signed end values |
| Statistics text export | `export_summary.py --result-dir RESULT` generates `*_ESP_summary.txt` from `ESPext.log` and the CSVs (V_S_bar / sigma^2_tot / A+ / A- / A_pol / A_nonpol / MPI, etc.) |

`iso` and `iso2` differ in material style, not in isovalue. `pt` does not support `--unit au`; use `iso` or `iso2` when a.u. is required.

## Common commands

Compare both annotation methods:

```bash
python scripts/esp_workflow.py INPUT.fch \
  --output-dir RESULT_DIR \
  --style iso2 --unit kcal/mol \
  --extrema --annotate --post-annotate --histogram \
  --multiwfn /path/to/Multiwfn \
  --vmd /path/to/vmd \
  --tachyon /path/to/tachyon_LINUXAMD64
```

Generate an unannotated isosurface figure only:

```bash
python scripts/esp_workflow.py INPUT.fch \
  --output-dir RESULT_DIR --style iso2 --unit kcal/mol \
  --multiwfn /path/to/Multiwfn --vmd /path/to/vmd \
  --tachyon /path/to/tachyon_LINUXAMD64
```

Common options:

- `--annotate`: builds arrows from cylinders and cones inside the VMD scene; text and arrows are rendered together by Tachyon.
- `--post-annotate`: first renders a text-free base image, then recovers extrema pixel coordinates from the scene using tiny calibration spheres, and finally overlays text, arrows, and the bottom color axis.
- `--label-scope global`: post-annotation labels only the global extrema (plain-text values with two decimals plus thin ink arrows); filenames gain a `_global` suffix.
- `--post-scale 1.38`: `scale` of the base image for post-annotation, used to enlarge the molecule to a proportion close to the reference figure.
- `--extrema`: shows extrema spheres; when used alone, no arrows or text are added.
- `--histogram`: computes and draws the area distribution; by default, neat boundaries and bin widths are chosen automatically from the extrema range.
- `--range MIN MAX --bins N`: fixes the area-statistics range and bin count.
- `--color-range LOW HIGH`: fixes the color range; use the same range when comparing molecules.
- `--spacing VALUE`: surface grid spacing, default 0.15 Bohr; smaller is usually more accurate but slower.
- `--resolution 2000x1500 --render-threads 4`: default output specification; change the default 4-thread rendering only when the user explicitly asks.
- `--engine auto|direct|bat|sh`: how Multiwfn is invoked. `auto` uses a generated `.bat` on Windows, a generated `.sh` on macOS, and direct stdin redirection on Linux; `direct` always uses stdin; `bat` always generates a `.bat` (Windows only); `sh` always generates a POSIX shell script (non-Windows).

## Windows and macOS support

The workflow runs natively on Windows and macOS. The platform defaults are:

| Role | Linux | Windows | macOS |
|---|---|---|---|
| Multiwfn | `Multiwfn` | `Multiwfn.exe` | `Multiwfn` (`Multiwfn_noGUI`) |
| VMD | `vmd` wrapper | `vmd.exe`, `vmdconsole.bat`, or `vmd.bat` | `vmd` (`vmd_MACOSXARM64`) |
| Tachyon | `tachyon_LINUXAMD64` | `tachyon_WIN32.exe` (or `tachyon_WIN32_SSE2.exe`) | `tachyon_MACOSXARM64` (or `tachyon_MACOSX64`) |

`--multiwfn`, `--vmd`, and `--tachyon` accept either an executable or an installation directory; a directory is searched for the platform defaults. When `--tachyon` is omitted, the script also checks next to VMD (`tachyon_WIN32.exe` on Windows, `../lib/vmd/tachyon_LINUXAMD64` for Conda-style wrappers on Linux).

With `--engine auto` on Windows, each Multiwfn step writes a small `.bat` file modelled on the `examples/drawESP` scripts (`ESPiso.bat`, `ESPiso_eV.bat`, `ESPpt.bat`, `ESPext.bat`):

```bat
@echo off
setlocal
cd /d "%~dp0"
"C:\path\to\Multiwfn.exe" "1.fchk" -ESPrhoiso 0.001 < "ESPiso_auto.txt"
exit /b 0
```

The script runs it as `cmd /c ESPiso_auto.bat`. Consequences:

- Paths with spaces work because every executable and file argument is quoted; `%` in paths is escaped as `%%`.
- Input decks are written with CRLF line endings on Windows.
- `exit /b 0` normalizes Multiwfn's exit status, because some versions return non-zero when they reach EOF after writing the files. The workflow still checks the expected cube/PDB/log outputs and fails with a concrete message if they are missing.
- `--engine direct` uses Python's stdin redirection and is useful for troubleshooting; `--engine bat` is rejected on non-Windows platforms.

On macOS, `--engine auto` writes the same thing as a POSIX shell script (`ESPiso_auto.sh`), following the user's instruction that "Mac also just uses sh":

```sh
#!/bin/sh
# Generated by multiwfn-esp-vmd; equivalent to Multiwfn's examples/drawESP scripts.
set -u
cd "$(dirname "$0")" || exit 1
'/Applications/Multiwfn/Multiwfn' '1.fchk' '-ESPrhoiso' '0.001' < 'ESPiso_auto.txt'
exit 0
```

The script runs it as `sh ESPiso_auto.sh`. Consequences:

- Every argument is single-quoted, so spaces and glob characters in paths are safe; an embedded `'` is written as `'\''`.
- Decks use LF endings and the script is `chmod 755`, but it is executed through `sh`, so a missing exec bit (external volume, zip extraction) cannot break the run.
- `exit 0` plays the same role as `exit /b 0` on Windows; output existence is still verified afterwards.
- `--engine sh` forces this mode on Linux too, which is handy for reproducing a macOS run; `--engine sh` is rejected on Windows.

VMD is called as `vmd.exe`/`vmd -dispdev text -e render.tcl` (or through `vmdconsole.bat`/`vmd.bat` if that is what you pass). Tachyon receives the same `-format BMP -res W H -numthreads N -aasamples 24` arguments on every platform. A GUI-subsystem VMD may write little to the redirected log, so the generated `.dat` scene file is the authoritative success signal. `compose_panel.py` imports the same resolver and launcher wrapper and therefore uses the Windows/macOS defaults too.

Platform support is covered by unit tests that do not require Windows or a Mac:

```bash
python -m unittest discover -s tests -v
```

They exercise executable-name selection per platform, directory resolution, `.bat` and `.sh` content and quoting, `cmd /c` wrapping, deck line endings, and the auto/direct/bat/sh dispatch.

## Outputs and verification

Final files are written at the root of the output directory; `work/` holds decks, logs, cubes, PDBs, VMD/Tachyon scenes, and `manifest.json`.

Depending on the selected features, the following are generated:

- `NAME_ESP_STYLE.tif`: unannotated VMD render (TIFF, 300 ppi).
- `NAME_ESP_STYLE_vmd_labels.tif`: in-scene VMD annotation version.
- `NAME_ESP_STYLE_post_labels.tif`: post-annotated version with all extrema.
- `NAME_ESP_STYLE_post_labels_global.tif`: post-annotated version with only the global maximum and minimum (`--label-scope global` or `both`).
- `NAME_ESP_extrema.csv`: extremum type, index, global flag, three units, and coordinates.
- `NAME_ESP_area_distribution.csv`: interval start/end, center, area (Å²), percentage, and unit.
- `NAME_ESP_area_distribution.tif`: area histogram (TIFF, 300 ppi).

Verify at least the following before delivery:

1. The Multiwfn log confirms that the required files were created, including the cube, `vtx.pdb`, `mol1.pdb`, and `surfanalysis.pdb`.
2. The VMD log contains neither `don't understand the command` nor `Illegal rendering mode`; the Tachyon image dimensions match the request.
3. Inspect the TIFF visually: molecular surface, extrema spheres, arrow targets, text, color axis, and ticks must all look correct, and the image must carry a 300 ppi resolution tag (`identify -format "%x %y"` or `PIL.Image.open(...).info['dpi']`).
4. The number of extrema matches the log, and label values come from parsing the log rather than from visual estimation.
5. The number of area intervals is correct, and the sum of interval areas matches both the statistics table and the total surface area, allowing small rounding differences.
6. The cube, VMD color axis, extrema labels, and histogram x-axis all use the same unit.

## Version compatibility and troubleshooting

Exit sequences verified with Multiwfn 2026.11.26:

- Isosurface grid export: `0`, `q`.
- Unit-conversion workflow: `-1`, `q` at the end.
- Quantitative surface-analysis post-processing: `-1`, `-1`, `q`.
- In the current version, area-statistics option 9 no longer asks whether to write `locsurf.pdb`; do not copy the extra `n` from older tutorials.

Menus may change between Multiwfn versions. On failure, read `work/ESPiso.log`, `ESPext.log`, or `ESParea.log` first and adjust the deck to match the current program prompts. Do not judge success from the exit code alone: some versions return a non-zero status when they reach EOF even though the files were already written. The automation checks the required files, table row counts, and area sums as well.

VMD 1.9.3 does not support `graphics ... arrow`, so the scripts use `cylinder` plus `cone`. Text display mode uses `display rendermode Normal` to avoid GLSL errors; Tachyon can still render materials such as GlassBubble.

Post-annotation requires the calibration spheres to be the last group of tiny spheres in the scene and the camera to use an orthographic projection. If arrows are offset, inspect `render_post.tcl`, `VMD_post.log`, and `vmdscene_post.dat`; do not nudge pixel coordinates by eye.

## Method sources and citations

- Sobereva: Plotting molecular-surface electrostatic potential maps with Multiwfn, http://sobereva.com/443
- Sobereva: Quantitative analysis of molecular surfaces with Multiwfn, http://sobereva.com/196

For research publications, cite Multiwfn, the quantitative molecular-surface analysis method, and the relevant ESP method papers as required by the Multiwfn output and manual, and cite VMD according to its official instructions. This skill is only an automation wrapper and does not replace the original method papers.

> AI-generated
