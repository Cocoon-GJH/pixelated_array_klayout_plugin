# pixelated_array

KLayout PCell 库 + 整片构建器，用于 `design_100` 像素化阵列 EBL 测试芯片：
默认 100 个阵列按 10 × 10 排列（每个阵列是一片 12 边柱的规则阵列 AREF），
布局也支持显式指定 N / rows / columns（允许行尾留空槽位）；两位编号、一个对准方块、
2 × 2 mm die 边框，输出 GDS/OASIS。

本仓库按 [docs/DESIGN.md](docs/DESIGN.md)（方案 C 开发文档，仓库外 `../../docs/design100_klayout_plugin_plan.md`
的镜像）组织，最终形态是一个 **KLayout Salt 包**：装进 KLayout 后在 GUI 里提供 PCell 库与菜单。

## 结构

```
grain.xml                  Salt 包元数据（KLayout 包就是「含 grain.xml 的目录」）
pymacros/design100.lym     autorun 宏：启动时注册 Design100PCells（幂等）
python/design100/
  geometry.py              纯几何：柱多边形、柱数规则、数字标签多边形、图层与 dbu
  pcell.py                 MetaPillar / PatchArray / MetaLabel 三个 PCell
  font.py                  矢量数字字体（取自参考 GDS）
  spec.py                  共享配置、粘贴文本解析、N/rows/cols 校验与派生命名
  build.py                 整片构建：读定义 → GDS/OAS/lyp/csv/summary
  checks.py                参数化校验（默认 23 项），状态 PASS / FAIL / SKIP
  ui.py                    GUI：Tools 单一入口，无窗口时自动降级
  builder.py               单一模型对话框：设置 → 构建 → 结果操作逐步展开
  dialogs.py               单 patch 参数对话框（从 builder 打开；无窗口返回 None）
  views.py                 标准取景框（chip / patch / detail / label）与 PNG 导出
  charts.py                统计图（参数 4 联 + 间隙直方图，matplotlib Agg）
tech/design100.lyp         图层配色
data/design_100_patches_1nm.csv   100 行设计表（idx, Px, Py, R，单位 nm）
tests/smoke_build.py       无头冒烟测试（构建 + 4 项硬断言）
tests/smoke_single.py      单 patch 构建器（9 项断言：AREF 参数/居中/标签位置）
tests/smoke_checks.py      无头校验测试（构建 + 校验）
tests/smoke_visuals.py     无头图像测试（4 张视图 + 2 张统计图）
tests/smoke_ui.py          GUI 模块的 no-op 测试（无窗口时不得报错）
tests/smoke_geometry.py    纯几何单测（12 边柱三种半径模式、柱数规则、编号尺寸，13 项）
tests/smoke_violations.py  失败必须带几何：坏片（pitch 45 µm）应产生 marker
tests/smoke_spec.py        定义文本解析与 N / rows / columns 校验
tests/smoke_gui.py         无窗口 Qt 测试：单一对话框、构建、结果展开、粘贴定义
tests/run_all.ps1          一次跑完以上 9 个无头测试
tools/manage_plugin.ps1   本地 Salt 包安装 / 卸载 / 状态检查脚本
push.ps1                   一条命令设置 origin 并推送（可选）
```

## 冒烟测试

> 以下命令都在**仓库根目录**执行。

```powershell
# 一次跑完 9 个无头测试（KLayout 批处理 + offscreen Qt）
powershell -ExecutionPolicy Bypass -File tests\run_all.ps1
```

或逐个跑：

```powershell
# 用 KLayout 应用跑（PCell 由它求值）
klayout -b -r tests\smoke_build.py
```

期望输出：

```
PASS  patches    got=100 want=100
PASS  pillars    got=1400231 want=1400231
PASS  cells      got=228 want=228
PASS  gds bytes  got=113562 want=113562
smoke: 0 failed
```

产物写到 `out/`（已被 `.gitignore` 忽略）。

## 校验

```powershell
# A) KLayout 自带 Python（没有 gdstk）→ 22 PASS + 1 SKIP
klayout -b -r tests\smoke_checks.py

# B) 项目 venv（装了 gdstk 0.30.14）→ 23 PASS
python tests\smoke_checks.py
```

两种解释器的差异只体现在第三方交叉校验那一项：

```
A: 23 checks, 0 failed, 1 skipped      # SKIP 不算通过，也不影响 ok
B: 23 checks, 0 failed, 0 skipped
```

`SKIP` 是刻意设计的：旧脚本在没装 gdstk 时会打印 `PASS`，产生「全绿」的假象。
现在缺依赖一律 `SKIP`；文件读不开则直接 `FAIL` 并停止后续检查。

失败项还会带上**几何**，供 GUI 用 Marker 高亮：

```python
rep["markers"]     # [{"name": ..., "detail": ..., "geom": [(x0, y0, x1, y1), ...]}]
```

目前会输出几何的检查：间隙越界、阵列重叠、标签压阵列、标签出边框、对准标记位置。
在 KLayout 里打开 `Tools ▸ Pixelated Array...`，构建后点 `Verify` 再点
`Show violations` 即把它们画在版面上。

```python
from design100 import checks
rep = checks.run("out/design_100_10x10_pcell.gds", "data/design_100_patches_1nm.csv")
rep["ok"], len(rep["failed"]), len(rep["skipped"])
```

## 图像（一次一张）

```powershell
klayout -b -r tests\smoke_visuals.py
```

产出 6 张图到 `out/`：

| 文件 | 内容 | 尺寸 |
|---|---|---|
| `view_chip.png` | 全片（2×2 mm、10×10 阵列、编号、方块） | 1600×1600 |
| `view_patch.png` | 单个阵列左上角 + 编号 | 1200×640 |
| `view_detail.png` | 若干 12 边柱 | 1200×1200 |
| `view_label.png` | 两位编号（像素级） | 1350×900 |
| `chart_parameters.png` | Px / Py / R / 填充比 4 联图 | 1430×1170 |
| `chart_gaps.png` | 间隙分布（200 个值，标称 50 µm） | 1170×780 |

取景框全部由 `Instance.dbbox()` 推导（`views.build_boxes`），改参数后不会失焦。

## GUI（KLayout 内）

装包（或 `klayout -j <仓库>`）后 `Tools` **只有一个入口**：

```
Tools ▸ Pixelated Array...
```

它打开一个模型对话框，按“设置 → 构建 → 结果”逐步展开：

- 初始只显示布局设置（**Patches (N) / Rows / Columns**）、patch definitions 文本框和
  `Build and show`；`Advanced`（pitch、field size、die half-size、pillar vertices、
  radius mode）默认折叠。
- 布局允许 **`rows × columns > N`**（例如 10 个 patch 放在 4 行 × 3 列，行尾留 2 个空槽位）；
  `rows × columns < N` 会在状态行提示无效并拒绝构建。die 不够大时会显示 warning，
  可在 Advanced 中调整。
- patch definitions 文本框可直接复制粘贴。每行支持：
  - 3 列：`Px_nm, Py_nm, R_nm`
  - 4 列：`idx, Px_nm, Py_nm, R_nm`（按 idx 排序）
  - 逗号、分号或空白分隔；`#` / `//` 注释和可选表头行会被忽略；不允许混用 3 列与 4 列。
  - 构建时取前 N 个定义，并在 GDS 中重新编号为 `00 .. N-1`。
- **Result 区在构建成功后才会出现**：`Verify`、`Show violations`、`Export views`、
  `Statistics`。修改任意设置或定义会立即隐藏结果区，避免旧结果误导。
- `Single patch...` 不再是 Tools 顶层入口，仅作为对话框内的次要按钮保留；
  原生参数调整仍通过 `Design100PCells` 的 Instance Properties 完成。
- 默认配置输出文件名保持不变：`design_100_10x10_pcell.*`；
  自定义布局为 `design_<N>_<rows>x<cols>_pcell.*`。

**手工验证清单**：

1. 启动 KLayout 后 `Tools` 只有 1 项；**重启 KLayout 后不重复**（幂等）；
2. 改 N / Rows / Columns → 布局提示和空槽数实时更新；
3. 粘贴 10 行 `Px, Py, R`（3 列）→ `Build and show` → 视图中出现 10 个 patch，
   结果区出现且显示 “10 of 10 supplied”；
4. 点 `Verify` → 状态栏显示 `23 checks, 0 failed, 1 skipped`（无 gdstk 时）；
5. 修改 N 或定义 → Result 区隐藏；重新构建后操作才再次可用；
6. `Show violations` / `Export views` / `Statistics` 在构建后的结果区中出现并可产出文件。

## 作为 Salt 包安装（离线）

### 用脚本安装 / 卸载（推荐）

在仓库根目录执行：

```powershell
# 查看本地安装状态（默认 KLayout home 为 %USERPROFILE%\KLayout）
powershell -ExecutionPolicy Bypass -File tools\manage_plugin.ps1 -Action status

# 安装 / 覆盖安装
powershell -ExecutionPolicy Bypass -File tools\manage_plugin.ps1 -Action install

# 卸载
powershell -ExecutionPolicy Bypass -File tools\manage_plugin.ps1 -Action uninstall
```

- 脚本只操作 `<KLayout home>\salt\pixelated_array`，不会删除其他 Salt 包或 KLayout 配置。
- `-KLayoutHome <dir>` 可指定其他 KLayout home（例如测试目录）；`-Force` 允许在 KLayout 运行时继续。
- 安装或卸载后需要重启 KLayout。`-Action status` 会报告是否已安装、版本，以及是否与当前仓库源文件一致。
- 安装时自动忽略 `.git`、`out`、`__pycache__` 以及 `*.gds` / `*.oas` 等生成物。

### 手动安装

1. 把整个仓库目录拷到 KLayout 的包目录：

   ```
   C:\Users\<you>\KLayout\salt\pixelated_array\
   ```

   注意 KLayout 的 **home** 是 `%USERPROFILE%\KLayout`，而 `%APPDATA%\KLayout` 只是程序安装目录。

2. 重启 KLayout。`pymacros/design100.lym` 会 autorun 注册 `Design100PCells`，
   `File ▸ Browse Libraries` 里即可看到；PCell 参数在实例属性面板里可直接改。

> 开发期不想反复拷包：用 `klayout -j <本仓库路径>` 启动，把仓库挂成 macro project，
> 改完代码重启 KLayout 即可（KLayout 没有 Python 热重载）。

### 仓库自包含性

仓库只跟踪源码：`out/`、`__pycache__/` 都在 `.gitignore` 里。已实测把仓库跟踪的**全部文件**（`git ls-files`）
导出到一个空目录（等价于干净 clone），在 **KLayout 0.29.4** 下跑 `tests\run_all.ps1` → **9 tests, 0 failed**；
再把该目录作为 Salt 包挂到 `KLAYOUT_HOME\salt\` 下，`Design100PCells` 三个 PCell 正常注册。

### 无侵入验证包结构（不写用户目录）

KLayout 支持用 `KLAYOUT_HOME` 改 home，所以可以在工作区内模拟一次安装：

```powershell
$testKlHome = Join-Path $env:TEMP 'klhome'
# 把仓库（不含 .git / out）拷到 $testKlHome\salt\pixelated_array
$env:KLAYOUT_HOME = $testKlHome
klayout -b -rm "$testKlHome\salt\pixelated_array\pymacros\design100.lym" -r check.py
```

实测结果：

```
salt paths in sys.path: ['...\.tmp\klhome\salt\pixelated_array\python']   # 包被识别
after macro: library registered: True                                     # 宏注册了库
pcell names: ['MetaLabel', 'MetaPillar', 'PatchArray']
```

批处理不会自动执行 autorun 宏，所以「启动时自动注册」仍需在 GUI 里确认一次。

### 真实 home 安装 / 卸载验证（已做）

把仓库跟踪的文件拷进真实的 `C:\Users\<you>\KLayout\salt\pixelated_array` 后：

```
A) 仅启动（批处理不跑 autorun）
   SALT_PATHS ['C:\Users\...\KLayout\salt\pixelated_array\python']
   LIBRARY False                       ← 符合预期：批处理不执行 autorun
B) 执行包内 pymacros/design100.lym
   LIBRARY True
   PCELLS ['MetaLabel', 'MetaPillar', 'PatchArray']
C) 删除 salt\pixelated_array 后
   SALT_PATHS []
   LIBRARY False                       ← 卸载无残留
```

结论：**包结构、`sys.path` 注入、宏注册、卸载清理** 都在真实 home 上验证通过；
唯一没覆盖的是「GUI 启动瞬间 autorun 的外观效果」（需要一个可交互的 KLayout 窗口）。

## 在 AWS Windows 实例上部署（已验证）

完整流程、价格与踩坑见 [docs/AWS_WINDOWS_SETUP.md](docs/AWS_WINDOWS_SETUP.md)：
唯一推荐实例类型 `m7i-flex.large`；KLayout 0.30.13 + 内置 Python 3.11.6；
插件以 GitHub ZIP 下载后整体拷进 `KLAYOUT_HOME\salt\pixelated_array`。

## 状态

| 里程碑（开发文档 §10） | 状态 |
|---|---|
| M0 `checks.py` 移植 + 假绿灯修复（gdstk → SKIP） | **已完成**：无 gdstk 时 `23 checks, 0 failed, 1 skipped`；缺失文件 `FAIL` |
| M1 逻辑内聚：`geometry` / `pcell` / `build` 入包 | **已完成**，冒烟测试与参考版 GDS 逐字节一致（**KLayout 0.29.4**）；0.30.13 下几何一致、文件多出 32 字节属性前缀差异 |
| M2 GUI 外壳：单入口 / 单对话框 / 渐进披露 | **已完成**：`Tools ▸ Pixelated Array...` 唯一菜单；`builder.py` 中布局 N/rows/cols、粘贴定义、Advanced 折叠、构建后结果区；`smoke_gui.py` 自动化验证，真实窗口的点击观感仍需人工确认 |
| M3 可视化：Marker / 报告对话框 / 统计图 | **已完成**：统计图 + 标准视图 + 失败几何 Marker + 校验报告对话框（`checks.format_report` 纯函数可测） |
| M4 打包：`salt\` 安装与卸载验证 | **已完成**：真实 home 上装/卸通过（`sys.path` 注入、宏注册、卸载无残留）；GUI 启动 autorun 的外观待人工看一眼 |
| M5 分发：GitHub + Salt 源 | **已完成**：仓库已发布到 <https://github.com/Cocoon-GJH/pixelated_array_klayout_plugin>；Salt 源未做 |

## 发布到 GitHub

仓库已做过发布前清理：只跟踪源文件，无 `out/`、无 `__pycache__`、无本机绝对路径与用户名。
推之前先跑一遍回归：

```powershell
powershell -ExecutionPolicy Bypass -File tests\run_all.ps1
```

然后二选一：

```powershell
# 手工
git remote add origin https://github.com/Cocoon-GJH/pixelated_array_klayout_plugin.git
git push -u origin main

# 或脚本（会设置/更新 origin 并打印远端分支做校验）
powershell -ExecutionPolicy Bypass -File push.ps1 -Remote https://github.com/Cocoon-GJH/pixelated_array_klayout_plugin.git
```

推送后建议在 GitHub 上确认：分支为 `main`、文件数与 `git ls-files` 一致、README 能正常渲染。

> 提交身份目前是占位值 `pixelated_array <pixelated_array@users.noreply.github.com>`。
> 若希望 GitHub 把提交关联到你的账号，推送前设置 `git config user.name` / `user.email`；
> 已有提交可用 `git rebase --root --exec "git commit --amend --no-edit --reset-author"` 重写。

## 许可

MIT（见 `LICENSE`）。KLayout 本身是 GPL v2+，官方许可页明确「Ruby/Python 脚本不构成衍生作品」，
因此本包可独立以 MIT 发布。
