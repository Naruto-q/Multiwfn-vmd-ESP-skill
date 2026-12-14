# multiwfn-esp-vmd

Generate molecular-surface electrostatic potential (ESP) maps, annotate surface extrema, and compute surface-area distributions over ESP intervals from wavefunction files (`.fch/.fchk/.molden/.wfn/.wfx`) using Multiwfn + VMD + Tachyon.

## Contents

- `SKILL.md` — skill description, user conventions, plotting style, and deliverable checklist
- `references/workflow.md` — workflow details, script mapping, version compatibility, and troubleshooting
- `scripts/esp_workflow.py` — main pipeline (Multiwfn surface/extrema analysis → cube → VMD → Tachyon → post-annotation → histogram → summary)
- `scripts/compose_panel.py` — re-renders an unannotated panel figure and composites a separate BWR color bar
- `scripts/export_summary.py` — exports V̄_S, σ²_tot, A+/A−, A_pol/A_nonpol, MPI, and related statistics from logs and CSVs

## Requirements

- Multiwfn (with `settings.ini`; must accept a wavefunction file from the command line)
- VMD: use the bundled `bin/vmd` wrapper rather than the bare `vmd_LINUXAMD64` binary (otherwise `materials.dat` may be missing and glass materials degrade)
- Tachyon: the `tachyon_LINUXAMD64` bundled with VMD, or the equivalent binary for your platform
- Python 3 with `numpy` / `matplotlib` / `Pillow`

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
