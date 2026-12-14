# multiwfn-esp-vmd

用 Multiwfn + VMD + Tachyon 从波函数文件（`.fch/.fchk/.molden/.wfn/.wfx`）自动绘制分子表面静电势（ESP）图、标注表面极值点、统计各 ESP 区间的表面积分布。

## 内容

- `SKILL.md`：技能说明、用户约定、出图风格与交付物清单
- `references/workflow.md`：流程细节、脚本对应关系、版本兼容与故障定位
- `scripts/esp_workflow.py`：主流程（Multiwfn 表面/极值分析 → cube → VMD → Tachyon → 后期标注 → 柱状图 → 汇总）
- `scripts/compose_panel.py`：无标注面板图重渲 + 后期合成独立 BWR 色条
- `scripts/export_summary.py`：从日志与 CSV 导出 V̄_S、σ²_tot、A+/A−、A_pol/A_nonpol、MPI 等统计汇总

## 依赖

- Multiwfn（含 `settings.ini`，支持命令行读入波函数）
- VMD：建议使用安装自带的 `bin/vmd` 包装脚本，而不是裸 `vmd_LINUXAMD64`（否则可能缺失 `materials.dat`，玻璃材质退化）
- Tachyon：VMD 自带的 `tachyon_LINUXAMD64` 或对应平台二进制
- Python 3 + `numpy` / `matplotlib` / `Pillow`

## 用法示例

```bash
python scripts/esp_workflow.py INPUT.fchk \
  --output-dir RESULT_DIR \
  --style iso --unit kcal/mol \
  --extrema --post-annotate --label-scope both --histogram \
  --multiwfn /path/to/Multiwfn \
  --vmd /path/to/vmd \
  --tachyon /path/to/tachyon_LINUXAMD64
```

`--style` 可选 `iso`（EdgyGlass）、`iso2`（GlassBubble）、`pt`（表面顶点着色）。
输出目录必须不存在；最终 TIFF（300 ppi）与 CSV 位于输出目录根部，中间文件位于 `work/`。

默认图面单位 `kcal/mol`；所有位图固定为 300 ppi 的 LZW 压缩 TIFF。
色条与分布图横轴单位跟随 `--unit`，色标关于 0 对称且最多 5 个刻度。

## 参考

- http://sobereva.com/443
- http://sobereva.com/196

MIT License.
