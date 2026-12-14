# multiwfn-esp-vmd

Generate molecular-surface electrostatic potential (ESP) maps, annotate surface extrema, and compute surface-area distributions over ESP intervals from wavefunction files (`.fch/.fchk/.molden/.wfn/.wfx`) using Multiwfn + VMD + Tachyon.

## Contents

- `SKILL.md` — skill description, user conventions, plotting style, and deliverable checklist
- `references/workflow.md` — workflow details, script mapping, version compatibility, and troubleshooting
- `scripts/esp_workflow.py` — main pipeline (Multiwfn surface/extrema analysis → cube → VMD → Tachyon → post-annotation → histogram → summary)
- `scripts/compose_panel.py` — re-renders an unannotated panel figure and composites a separate BWR color bar
- `scripts/export_summary.py` — exports V̄_S, σ²_tot, A+/A−, A_pol/A_nonpol, MPI, and related statistics from logs and CSVs
- `tests/test_platform_support.py` — unit tests for Windows/macOS/Linux executable names, `.bat`/`.sh` generation, quoting, deck line endings, and launcher dispatch

## Prerequisites — install these before the first run

Four things must already be installed; nothing is bundled with this skill and nothing needs to be compiled.

| # | Software | What it does here | Where to get it | Notes |
|---|---|---|---|---|
| 1 | **Multiwfn** (tested with 2026.11.26) | computes the ESP on the 0.001 a.u. isosurface, locates extrema, integrates area per ESP interval, exports cubes/PDB | http://sobereva.com/multiwfn (free for academic use, registration required) | Keep `settings.ini` next to the binary — the script copies it into `work/`. Linux builds ship both `Multiwfn` (GUI) and `Multiwfn_noGUI`; either works, `noGUI` is safer on headless machines. |
| 2 | **VMD** (tested with 1.9.3) | loads the cube + molecule and ray-traces the surface with Tachyon | https://www.ks.uiuc.edu/Research/vmd/ (free for academic use, registration required) | Pass the **wrapper script**, not the raw binary: `bin/vmd` on Linux, `VMD.app/Contents/MacOS/VMD` on macOS, `vmd.exe`/`vmdconsole.bat` on Windows. The wrapper sets `VMDDIR`/`TCL_LIBRARY`; without it `materials.dat` is not found and the glass surface degrades into an opaque blob. |
| 3 | **Tachyon** | the ray tracer VMD calls to produce the image | **already included in VMD** — no separate install | `lib/vmd/tachyon_LINUXAMD64` (Linux), `tachyon_WIN32.exe` (Windows), `Contents/vmd/tachyon_MACOSXARM64` (macOS). If `--tachyon` is omitted the script looks next to VMD and in `lib/vmd` / the macOS app bundle. |
| 4 | **Python ≥ 3.9** (tested with 3.12) + `numpy`, `matplotlib`, `Pillow` | extrema callouts, the area-distribution histogram, panel compositing, CSV/summary export | https://www.python.org/ or any conda distribution | `python -m pip install numpy matplotlib Pillow` |

Optional: **ImageMagick** — only if you skip Pillow. The post-annotation and histogram steps need Pillow, so it is normally not required.

Nothing is installed automatically. If a binary is missing the script stops and tells you which flag to pass (`--multiwfn`, `--vmd`, `--tachyon`); it never edits `PATH`, Conda, or shell profiles.

### Expected binary names per platform

| Role | Linux | Windows | macOS |
|---|---|---|---|
| Multiwfn | `Multiwfn`, `Multiwfn_noGUI` | `Multiwfn.exe` | `Multiwfn`, `Multiwfn_noGUI` |
| VMD | `vmd` (wrapper) | `vmd.exe`, `vmdconsole.bat`, `vmd.bat` | `vmd`, `VMD.app/Contents/MacOS/VMD` |
| Tachyon | `tachyon_LINUXAMD64` | `tachyon_WIN32.exe`, `tachyon_WIN32_SSE2.exe` | `tachyon_MACOSXARM64`, `tachyon_MACOSX64` |

`--multiwfn`, `--vmd`, and `--tachyon` accept either an executable or an installation directory (a directory is searched for the names above). Anything not passed is looked up on `PATH` first, so if all three are on `PATH` the flags can be omitted.

### Check the installation

```bash
command -v Multiwfn vmd tachyon_LINUXAMD64      # Linux; on macOS/Windows just start the GUI once
python -c "import numpy, matplotlib, PIL; print('python deps ok')"
```

Then a minimal smoke test that exercises all four pieces (it refuses to overwrite, so use a fresh directory):

```bash
python scripts/esp_workflow.py INPUT.fchk --output-dir smoke_test --style iso --extrema
```

A `smoke_test/` containing `INPUT_ESP_iso.tif` and `INPUT_ESP_extrema.csv`, with `work/manifest.json` recording the resolved `executables` (Multiwfn, VMD, Tachyon), means the toolchain is complete.

## Windows and macOS

Both run natively; no WSL and no shell setup is required.

- Windows defaults: `Multiwfn.exe`, `vmd.exe` (or `vmdconsole.bat`/`vmd.bat`), `tachyon_WIN32.exe`; Tachyon is also found automatically next to VMD. `--engine auto` writes and runs a `.bat` file modelled on Multiwfn's `examples/drawESP` scripts, with CRLF input decks and `cmd /c` invocation.
- macOS defaults: `Multiwfn`, `vmd`, `tachyon_MACOSXARM64`/`tachyon_MACOSX64`. `--engine auto` writes and runs a `#!/bin/sh` launcher with LF decks and single-quoted arguments; it is executed as `sh ESPiso_auto.sh`.
- Linux keeps direct stdin redirection, which is also what `--engine direct` forces everywhere.

`--engine bat` is Windows-only and `--engine sh` is POSIX-only; both fail fast with a clear message on the wrong platform. `compose_panel.py` uses the same resolver and launcher logic.

## Example

```bash
python scripts/esp_workflow.py INPUT.fchk \
  --output-dir RESULT_DIR \
  --style iso --unit kcal/mol \
  --extrema --post-annotate --label-scope both --histogram \
  --multiwfn /path/to/Multiwfn \
  --vmd /path/to/vmd \
  --tachyon /path/to/tachyon_LINUXAMD64
```

`--style` accepts `iso` (EdgyGlass), `iso2` (GlassBubble), or `pt` (surface-vertex coloring).
The output directory must not exist. Final TIFF (300 ppi) and CSV files are written at its root; intermediate files go into `work/`.

The default unit is `kcal/mol`. All bitmaps are LZW-compressed TIFF at 300 ppi.
The color bar and histogram x-axis follow `--unit`; the color scale is symmetric about 0 and uses at most 5 ticks.

## References

- http://sobereva.com/443
- http://sobereva.com/196

MIT License.
