---
name: multiwfn-esp-vmd
description: Automate molecular-surface electrostatic potential (ESP) analysis and visualization with Multiwfn, VMD, and Tachyon from wavefunction files such as .fch/.fchk, .molden, .wfn, and .wfx. Use for ESPpt/ESPiso/ESPiso_eV/ESPext workflows, VMD pt/iso/iso2/ext styles, Bader rho=0.001 surfaces, ESP color scales (classic framed axis or optional borderless scale with end values only), a.u./eV/kcal/mol conversion, surface minima/maxima, arrow-and-value annotations (VMD-rendered or post-processed), ESP-interval surface-area tables and bar charts, and reproducible top-view rendering.
name_cn: Multiwfn 静电势分析与 VMD 绘图
description_cn: 从波函数自动绘制分子表面静电势点图和等值面图，标注极值点，转换单位，并统计不同静电势区间的表面积分布。
create_source: super-agent-skill-creator
---

# Multiwfn 静电势分析与 VMD 绘图

使用 `scripts/esp_workflow.py` 串联 Multiwfn 定量表面分析、cube/PDB 导出、VMD 绘图、Tachyon 渲染、极值点标注和面积分布柱状图。只读取原始波函数，不修改 Multiwfn/VMD 的全局配置。

## 用户约定：「做 ESP 图 + 标注极值点 + 统计分布图」的默认交付集（2026-12 定）

不管什么风格、有没有明说单位，只要一句话要「ESP 图 + 标注极值点 + 统计分布图」，就按下表出齐 4 件
（风格跟随用户；未指定时用 `iso`，**单位默认 `kcal/mol`**，用户指定 eV / a.u. 时从用户）：

| 交付物 | 说明 |
|---|---|
| `NAME_ESP_<style>_post_labels.tif` | 全部极值点引线标注（数值核对版） |
| `NAME_ESP_<style>_post_labels_global.tif` | **主图**：只标全局极大/极小各一次，墨色细箭头、纯文本数值（统一两位小数），scale 1.38 |
| `NAME_ESP_area_distribution.tif` | ESP 区间表面积分布柱状图（CSV 同步输出） |
| `NAME_ESP_summary.txt` | V̄_S / σ²_tot / A+ / A− / A_pol / A_nonpol / MPI 等统计汇总 |

**图片格式固定为 TIFF、300 ppi**（2026-12 用户定，无需再加参数）：所有脚本产出的位图一律
`.tif` 扩展名、TIFF（LZW 压缩）、分辨率标签 300×300 ppi；不提供 PNG 开关，也不要自行改成 PNG。

一条命令出齐：

```bash
python scripts/esp_workflow.py INPUT.fchk --output-dir RESULT --style iso --unit kcal/mol \
  --extrema --post-annotate --label-scope both --histogram \
  --multiwfn /path/to/Multiwfn --vmd /path/to/vmd --tachyon /path/to/tachyon_LINUXAMD64
```

- `--label-scope both` 一次渲染同时出 all / global 两张后期标注图（global 默认 scale 1.38）。
- `--extrema` + `--histogram` 齐备时自动调用 `export_summary.py` 写 `NAME_ESP_summary.txt`（`--no-summary` 关闭）。
- 附带 CSV：`NAME_ESP_extrema.csv`、`NAME_ESP_area_distribution.csv`；`--annotate` 额外出的
  `_vmd_labels.tif` 不在默认交付集里，不要主动交。

## 执行流程

1. 确认输入文件含波函数信息；`.xyz`/`.pdb` 等纯坐标文件不能直接用于波函数 ESP 计算。
2. 定位 `Multiwfn`、`vmd` 和 `tachyon_LINUXAMD64`。不在 PATH 时显式传绝对路径，不修改 Conda 或 shell 配置。
   有包装脚本时**必须传包装脚本**（如 `atoms/bin/vmd`）而非裸 `vmd_LINUXAMD64`：包装脚本负责设 `VMDDIR`/`TCL_LIBRARY`/`LD_LIBRARY_PATH`，否则 `materials.dat` 加载失败，GlassBubble 会退化成不透明表面。
3. 选择样式：`iso2`（GlassBubble）、`iso`（EdgyGlass）或 `pt`（表面顶点）。
4. 按需加入 `--extrema`、`--annotate`（VMD 场景内标注）、`--post-annotate`（后期标注）和 `--histogram`。
5. 默认 2000×1500、4 核 Tachyon 渲染。**视角默认按「展示所有原子和成键」规则选取**（不要盲目 top 边视；用 `--rotate AXIS DEG` 调到原子不重叠、各键投影不过短的斜视/正视），用户指定视角时优先。该规则与单位（eV / kcal/mol / a.u.）、风格（iso2 / iso / pt）无关，一律适用。用户指定其他线程数时再覆盖 `--render-threads`。
6. 核验 TIF（尺寸、300 ppi 标签、分子完整性）、CSV、VMD 日志和面积总和，再交付最终文件。不要仅凭进程退出或图片文件存在就判定成功。

## 标准命令

```bash
python scripts/esp_workflow.py INPUT.fch \
  --output-dir RESULT_DIR \
  --style iso2 --unit kcal/mol \
  --extrema --annotate --post-annotate --histogram \
  --multiwfn /path/to/Multiwfn \
  --vmd /path/to/vmd \
  --tachyon /path/to/tachyon_LINUXAMD64
```

使用安装了 `matplotlib` 和 `Pillow` 的 Python。仅做无柱状图、无后期标注的 VMD 渲染时，Pillow 缺失可由 ImageMagick 替代。

- 同时比较两种标注：`--annotate --post-annotate`。
- 只要后期标注：`--post-annotate`。
- 固定统计区间：`--range MIN MAX --bins N`。
- 固定色彩刻度：`--color-range LOW HIGH`；横向比较多个分子时统一刻度。
- 修改表面格点间距：`--spacing 0.15`，单位 Bohr。更小的值通常更精确但更耗时。
- `pt` 的 PDB B 因子使用 kcal/mol 或 eV；需要 a.u. 时改用 `iso`/`iso2`。

输出目录必须不存在，脚本会拒绝覆盖已有目录。最终 TIF/CSV 位于输出目录根部，计算中间文件、输入 deck、日志、VMD 场景和 manifest 位于其 `work/` 子目录。

## 出图风格（用户偏好，2026-12 确认）

- **默认显示极值点球**：无特殊说明时所有 ESP 图默认带极值点小球（`--extrema`，黄/橙球=极大、青球=极小）；只有用户明确说「不显示极值点球」才不带球（但仍可跑 `--extrema` 取数据、仅在成图隐藏）。
- **默认视角**：无特殊说明时，视角要尽可能把**所有原子和全部成键**展示出来：所有原子投影不重叠、各键（含 C–H）投影长度自然不过短、极值点小球尽量不被遮挡；`--rotate AXIS DEG`（可重复）在 `display resetview` 后旋转视角（如 oxirane 用 `--rotate y -40` 从边视改为斜视，避免环边视/键严重缩短）。用户指定视角时以用户为准。
- 用户喜欢 **iso2 + 无标注** 的「面板式」成图：分子大而居中、四周均匀白边、右侧独立 BWR 色条。
- **多张图色条必须一致（2026-12 用户定）**：同一分子的面板图与标注图（以及任何变体图）色条范围、刻度和配色必须完全一致；对外发布时统一取 workflow 的 `color_range`（自动对称 nice 范围），`compose_panel.py` 的 `--vmin/--vmax` 必须照抄该值，不要另取 ±35 之类的近似值造成两图刻度不同。**该规则与单位无关**：eV、kcal/mol、a.u. 一律适用，切换单位后仍须保持同组图色条一致。
- **色条刻度精简（2026-12 用户定）**：色标/标尺数值不要太密，**最多标注 5 个点**（含两端）；`compose_panel.py` 超过 5 个刻度时自动改为含端点的 5 等分，`esp_workflow.py` 后期标注底部横向色条固定 5 个刻度。
- **面积分布柱状图风格（2026-12 用户定，参考图样式）**：负值柱浅蓝（#A6D8F5 填充 / #3B8FD4 边），正值柱浅红（#F29B94 / #D9473F）；纵轴 `Area (%)`、横轴 `ESP (<unit>)`；完整四边黑框、四边内向主/次刻度、加粗轴标签与刻度数字；无网格、无标题、无色条、无柱顶数值、无右上角注释框；`plot_area()` 已按此实现，x 轴标签与刻度跟随 `--unit`（eV / kcal/mol / a.u. 均适用，柱色只按正负号，与单位无关）。
`esp_workflow.py` 原生输出色条钉在视口右缘，放大会压到分子、默认 `scale by 0.95` 留白过多，
且未跑 `--extrema` 时色标固定 ±20 kcal/mol 会截断真实极值。因此无标注 iso2 图按下面两步做：

1. 跑一次 `esp_workflow.py --style iso2 --unit kcal/mol --extrema`（只为拿极值和 `work/` 里的
   cube/render.tcl；带小球的那张 TIF 不交付）。
2. 用 `scripts/compose_panel.py` 重渲分子并后期合成色条：

```bash
python scripts/compose_panel.py --work-dir RESULT_DIR/work --output RESULT_DIR/NAME.tif \
  --vmin -45 --vmax 45 --tick-step 15 \
  --vmd /path/to/vmd --tachyon /path/to/tachyon_LINUXAMD64
```

- 色标取**关于 0 对称、刚好包住两个全局极值**的整 5 值（如极值 −36.8 / +43.2 → ±45），
  不截断且白色 = 0；需要更强红蓝对比时再用更窄范围出第二张 `*_highcontrast.tif`。
- `compose_panel.py` 输出同样是 300 ppi TIFF，与其他图一致。
- `--scale` 默认 1.6，超过 ~1.7 分子会被裁边。
- 色条颜色与 VMD BWR 一致（(0,0,1)→白→(1,0,0)），来自对原生色条的像素采样。
- 分子表面大部分 |ESP| 偏小是数据本身特性（GlassBubble 透明度 0.26 + 白底），不要靠压色标掩盖。

## 极值点标注风格（用户偏好，2026-12 确认）

- 主图上**只标全局极大和全局极小各一次**（按对称性等价、数值相同的极值只标一处，如两个等价 O 只标一个），
  其余极值只保留小球，不要 23 条引线糊满图面。
- `--post-annotate --label-scope global`：仅对 `global=True` 的极值出标注，标签是
  `+1.87 eV` 这种「数值 + 单位」纯文本，配深板岩墨色（#2B3644）细锥形引线 + 细长 stealth 箭头（3× 超采样抗锯齿，尖端正对极值点、不加圆环锚点），文字同色。位置按极值点所在半区自动选：上半部极值标签放分子**正上方**（引线向下），下半部放在分子下方空白处（引线向上），尽量短且不斜穿分子。极值数值标签统一保留两位小数。
- `--post-scale 1.38`：后期标注底图的缩放（默认 0.76 偏小）；标注位置按全部极值点的包围盒自适应，
  放大后箭头和文字不会压到分子表面。
- 同时保留一张 `--label-scope all`（默认）的全引线标注图作为**核对数据**的版本，不要删。

## 数据汇总导出（txt）

`scripts/export_summary.py --result-dir RESULT_DIR` 读 `work/ESPext.log` 与两个 CSV，写出
`NAME_ESP_summary.txt`：表面几何、总/正/负面积、**V̄_S、σ²_tot、A+、A−、A_pol、A_nonpol、MPI**
（eV 与 kcal/mol 双单位，排版对齐参考图里的 (a)/(b) 数据块）、polar 阈值 10 kcal/mol、
ν、Π、偏度、柱状图注释数值（总面积/档数/档宽，仅文本汇总；图面已不画注释框）、15 档分布表与极值表。
需先跑过 `--extrema`（否则没有 `ESPext.log`）。MPI 引用 Carbon 171, 514 (2021)。

## 无边框刻度轴（可选风格，触发词「无边框刻度轴」）

用户提到「无边框刻度轴」时，色标轴改成参考图那种极简样式：
- 横向 BWR 渐变条**无描边外框、无刻度线、无中间数值**；
- 只在渐变条左右两端标带符号的端值（如 `-2` / `+2`、`-45` / `+45`），文字与渐变条垂直居中；
- 标题 `ESP (eV)` 等仍保留在渐变条正上方居中；
- 3× 超采样渲染，颜色用深板岩墨色 `#2B3648`。

命令：`esp_workflow.py … --colorbar-style borderless`（默认 `classic` 不变）；
`compose_panel.py … --colorbar-style borderless` 给 iso2 面板图用（右侧竖条版，只留顶端/底端端值）。

## 判断与交付

- 默认表面为电子密度 `0.001 a.u.` 等值面；`iso2` 与 `iso` 是材质风格差异，不是两个等值面值。
- 黄/橙色球为表面极大点，青球为极小点。标签数值从 Multiwfn 表面分析日志读取，不从图像估读。
- 面积分布必须来自主功能 12 后处理选项 9；不要把顶点计数当作面积。
- 等值面 cube、色彩轴、极值点标签和柱状图横轴使用同一单位；面积单位为 Å²。
- 区间面积之和应与 Multiwfn 总表面积一致（允许输出舍入造成的微小差异）。
- 用户要求比较标注方式时，交付 VMD 标注版与后期标注版两张同数据、同视角图片。
- 交付的位图一律是 `.tif`、300 ppi；不要再生成或附带 PNG 版本。

详细脚本对应关系、版本兼容和引用要求见 [references/workflow.md](references/workflow.md)。

## 改动记录（2026-12-14 固定到本机 skill）

- 全局极值标注：弃用品红箭头，改为深板岩墨色（#2B3644）锥形细引线 + stealth 箭头，3× 超采样抗锯齿，尖端正对极值点，无圆环锚点；标签纯文本「±数值 单位」、与引线同色。
- 极值数值标签统一保留两位小数（`UNITS` 中 eV 的 `digits` 由 3 改为 2，kcal/mol 本来就是 2）。
- 新增可选 `--colorbar-style borderless`（触发词「无边框刻度轴」）：无外框、无刻度线、无中间数值，仅两端带符号端值，标题居中在上；`esp_workflow.py` 与 `compose_panel.py` 均支持，默认仍为 `classic`。
- 默认交付集与自动导出：`--label-scope both` 同时出 all/global 两张图；`--extrema` + `--histogram` 自动生成 `_ESP_summary.txt`（`--no-summary` 可关）。
- **修复 `draw_global_callouts` 的包围盒解包错误**（2026-12-14，N-phenylpyrrole 实图暴露）：`content_bbox()` 返回 PIL 的 `(x0, y0, x1, y1)`，原代码按 `left, right, top, bottom` 解包，导致 `top` 实际拿到 `x1`（≈图像宽度），所有标签被顶到 `base_y` 附近、压在色条上。现改为 `left, top, right, bottom`。
- 全局极值标签随位置分区：目标点落在分子上半部（`y < top + 0.35*(bottom-top)`）时标签放到分子**上方**、引线向下；其余仍放在下方空白处。避免「极大值在分子顶端却要从图底拉一条长引线斜穿整个分子」。
- **图片格式固定 TIFF + 300 ppi**（2026-12-14 用户定）：`esp_workflow.py` 与 `compose_panel.py` 产出的位图全部改为 `.tif`（TIFF/LZW、300×300 ppi），去掉 PNG 输出；`render_surface` 转存后校验尺寸与 ppi 标签，manifest 增记 `image_format`/`image_dpi`。柱状图由 `dpi=220` 改为 `savefig(dpi=300, format="tiff")`。
