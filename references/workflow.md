# 工作流与兼容性参考

## 目录

- 输入、依赖与路径
- 脚本对应关系
- 常用命令
- 输出与核验
- 版本兼容和故障定位
- 方法来源与引用

## 输入、依赖与路径

输入必须是 Multiwfn 能读取且含波函数信息的文件，例如 `.fch/.fchk`、`.molden`、`.wfn`、`.wfx`。纯 `.xyz` 或 `.pdb` 坐标文件不能计算波函数 ESP。

准备以下可执行文件；不在 PATH 时用参数传绝对路径：

- `--multiwfn`：Multiwfn。
- `--vmd`：VMD。
- `--tachyon`：VMD 自带的 `tachyon_LINUXAMD64` 或当前平台的对应 Tachyon 可执行文件。

使用带 `matplotlib` 和 `Pillow` 的 Python。`--histogram` 和 `--post-annotate` 需要这两个库；普通 VMD 渲染只把 BMP 转为 **300 ppi TIFF**，Pillow 缺失时可由 ImageMagick 替代。

输出图片格式固定为 TIFF（`.tif`，LZW 压缩，分辨率标签 300×300 ppi），两个脚本都不再写 PNG。

脚本只复制输入波函数和 `settings.ini` 到输出目录的 `work/`，不修改原文件或全局 Multiwfn/VMD 配置。输出目录必须预先不存在，避免覆盖已有结果。

## 脚本对应关系

默认分子表面为电子密度 `rho = 0.001 a.u.` 等值面。

| 原参考流程 | 自动化实现 |
|---|---|
| `ESPiso.txt` / `ESPiso.sh` | 导出密度与 ESP cube；`iso` 使用 EdgyGlass，`iso2` 使用 GlassBubble |
| `ESPiso_eV.txt` / `.bat` | cube 数值单位转换；eV 系数 27.2114，kcal/mol 系数 627.51 |
| `ESPpt.txt` / `ESPpt.sh` | 定量表面分析并输出表面顶点 PDB；`pt` 用 PDB B 因子着色 |
| `ESPext.txt` / `ESPext.sh` | 输出 `surfanalysis.pdb`，解析极小点、极大点及总表面积 |
| `VMDrender_full.sh` | VMD 文本模式生成 Tachyon 场景，再用指定线程数和分辨率渲染 |
| 表面分析后处理选项 9 | 统计指定 ESP 区间的表面积，导出 CSV 并绘制柱状图 |
| 面板式成图（后期色条） | `compose_panel.py` 读 `work/render.tcl`，去掉 ColorScaleBar、放大分子重渲，再用 matplotlib 合成 BWR 色条 |
| 无边框刻度轴 | `esp_workflow.py --colorbar-style borderless`（后期标注横条）或 `compose_panel.py --colorbar-style borderless`（面板竖条）：无外框无刻度，仅两端带符号数值 |
| 统计量导出 txt | `export_summary.py --result-dir RESULT` 从 `ESPext.log` + CSV 生成 `*_ESP_summary.txt`（V_S_bar / sigma^2_tot / A+ / A- / A_pol / A_nonpol / MPI 等） |

`iso` 与 `iso2` 是材质风格差异，不是两个等值面值。`pt` 不支持 `--unit au`；需要 a.u. 时使用 `iso` 或 `iso2`。

## 常用命令

完整比较两种标注方式：

```bash
python scripts/esp_workflow.py INPUT.fch \
  --output-dir RESULT_DIR \
  --style iso2 --unit kcal/mol \
  --extrema --annotate --post-annotate --histogram \
  --multiwfn /path/to/Multiwfn \
  --vmd /path/to/vmd \
  --tachyon /path/to/tachyon_LINUXAMD64
```

只生成无标注等值面图：

```bash
python scripts/esp_workflow.py INPUT.fch \
  --output-dir RESULT_DIR --style iso2 --unit kcal/mol \
  --multiwfn /path/to/Multiwfn --vmd /path/to/vmd \
  --tachyon /path/to/tachyon_LINUXAMD64
```

常用参数：

- `--annotate`：在 VMD 场景中以圆柱和圆锥构造箭头，文字与箭头一起经 Tachyon 渲染。
- `--post-annotate`：先渲染无文字底图，再利用微小校准球从场景恢复极值点像素坐标，最后叠加文字、箭头和底部色彩轴。
- `--label-scope global`：后期标注只标全局极值（纯文本数值（两位小数）+ 墨色细箭头），文件名带 `_global` 后缀。
- `--post-scale 1.38`：后期标注底图的 `scale`，用来把分子放大到接近参考图比例。
- `--extrema`：显示极值点球；单独使用时不加箭头和文字。
- `--histogram`：计算并绘制面积分布；默认从极值范围自动选择整齐边界和区间宽度。
- `--range MIN MAX --bins N`：固定面积统计范围和区间数。
- `--color-range LOW HIGH`：固定色彩范围；比较多个分子时使用同一范围。
- `--spacing VALUE`：表面格点间距，默认 0.15 Bohr；更小通常更精确但更耗时。
- `--resolution 2000x1500 --render-threads 4`：默认输出规格；只有用户明确要求时才改变默认 4 核渲染。

## 输出与核验

输出目录根部保存最终文件，`work/` 保存 deck、日志、cube、PDB、VMD/Tachyon 场景和 `manifest.json`。

根据所选功能生成：

- `NAME_ESP_STYLE.tif`：无标注 VMD 渲染图（TIFF, 300 ppi）。
- `NAME_ESP_STYLE_vmd_labels.tif`：VMD 场景内标注版。
- `NAME_ESP_STYLE_post_labels.tif`：后期标注版。
- `NAME_ESP_extrema.csv`：极值类型、编号、全局极值标记、三种单位和坐标。
- `NAME_ESP_area_distribution.csv`：区间起止值、中心值、面积（Å²）、百分比和单位。
- `NAME_ESP_area_distribution.tif`：面积柱状图（TIFF, 300 ppi）。

交付前至少核验：

1. Multiwfn 日志中 cube、`vtx.pdb`、`mol1.pdb`、`surfanalysis.pdb` 等所需文件确实生成。
2. VMD 日志不含 `don't understand the command` 或 `Illegal rendering mode`；Tachyon 图像尺寸符合要求。
3. 实际查看 TIF，确认分子表面、极值点球、箭头目标、文字、色彩轴和刻度均正常，且图像带 300 ppi 分辨率标签（`identify -format "%x %y"` 或 `PIL.Image.open(...).info['dpi']`）。
4. 极值数量与日志一致，标签数值来自日志解析而不是图像估读。
5. 面积区间数正确，区间面积之和与统计表及总表面积一致，允许输出舍入导致的小差异。
6. cube、VMD 色彩轴、极值标签和柱状图横轴使用同一单位。

## 版本兼容和故障定位

在 Multiwfn 2026.11.26 上验证的退出序列：

- 等值面网格导出：`0`、`q`。
- 单位转换流程：末尾 `-1`、`q`。
- 定量表面分析后处理：`-1`、`-1`、`q`。
- 当前版本面积统计选项 9 不再询问输出 `locsurf.pdb`，不要照搬旧教程额外加入 `n`。

不同 Multiwfn 版本的菜单可能变化。失败时先读 `work/ESPiso.log`、`ESPext.log` 或 `ESParea.log`，对照当前程序提示调整 deck；不要仅凭退出码判断，因为部分版本读到 EOF 时虽返回非零状态，文件却已经生成。自动脚本同时检查所需文件、表格行数和面积总和。

VMD 1.9.3 不支持 `graphics ... arrow`，因此使用 `cylinder` 加 `cone`。文本显示模式使用 `display rendermode Normal`，避免 GLSL 错误；Tachyon 仍可渲染 GlassBubble 等材质。

后期标注要求校准球是场景最后一组微小 Sphere，且相机为正交投影。若箭头偏移，检查 `render_post.tcl`、`VMD_post.log` 和 `vmdscene_post.dat`，不要靠肉眼随意移动像素坐标。

## 方法来源与引用

- Sobereva：使用 Multiwfn 绘制分子表面静电势图，http://sobereva.com/443
- Sobereva：使用 Multiwfn 定量分析分子表面，http://sobereva.com/196

研究发表时，按 Multiwfn 输出和手册要求引用 Multiwfn、定量分子表面分析及相关 ESP 方法文献，并按 VMD 官方要求引用 VMD。本 Skill 只是自动化封装，不能替代原始方法文献。

> AI生成
