# pixelated_array

KLayout PCell 库 + 整片构建器，用于 `design_100` 像素化阵列 EBL 测试芯片：
默认 100 个阵列按 10 × 10 排列（每个阵列是一片 12 边柱的规则阵列 AREF），
布局也支持显式指定 N / rows / columns（允许行尾留空槽位）；带矢量编号和对准方块，
输出 GDS/OASIS，不绘制 0/0 die 外框。

本仓库是一个 **KLayout Salt 包**：装进 KLayout 后在 GUI 里提供 PCell 库与单个
`Tools ▸ Pixelated Array...` 入口。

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
  checks.py                参数化校验（默认 20 项），状态 PASS / FAIL / SKIP
  ui.py                    GUI：Tools 单一入口，无窗口时自动降级
  builder.py               单一模型对话框：Preview / Build 幂等 + 结果操作逐步展开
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
tests/smoke_gui.py         无窗口 Qt 测试：单一对话框、Preview/Build 幂等、结果展开、粘贴定义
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
PASS  gds bytes  got=113306 want=113306
smoke: 0 failed
```

产物写到 `out/`（已被 `.gitignore` 忽略）。

## 校验

```powershell
# A) KLayout 自带 Python（没有 gdstk）→ 19 PASS + 1 SKIP
klayout -b -r tests\smoke_checks.py

# B) 项目 venv（装了 gdstk 0.30.14）→ 20 PASS
python tests\smoke_checks.py
```

两种解释器的差异只体现在第三方交叉校验那一项：

```
A: 20 checks, 0 failed, 1 skipped      # SKIP 不算通过，也不影响 ok
B: 20 checks, 0 failed, 0 skipped
```

缺依赖一律 `SKIP`；文件读不开则直接 `FAIL` 并停止后续检查。

失败项还会带上**几何**，供 GUI 用 Marker 高亮：

```python
rep["markers"]     # [{"name": ..., "detail": ..., "geom": [(x0, y0, x1, y1), ...]}]
```

目前会输出几何的检查：间隙越界、阵列重叠、标签压阵列、对准标记位置。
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
| `view_chip.png` | 全片布局（按 top-cell bbox 取景，默认 10×10 阵列、编号、方块） | 1600×1600 |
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

- 对话框采用左右两栏：左侧为 **Layout / Advanced**，右侧为 **Patch definitions**
  文本框，下方为按钮与 Result 区；默认约 960×372，Build 后约 960×511（预期随字体/DPI 略有浮动）。
- 初始只显示布局设置（**Patches (N) / Rows / Columns**）、patch definitions 文本框、
  `Preview` / `Build` 按钮；`Advanced`（pitch、field size、pillar vertices、radius mode）
  默认折叠。
- **Preview** 是草稿轮次：只在当前视图中显示几何，不写出最终文件，也不展开 Result 区；
  重复点击会先移除上一次由对话框生成的 layout，再显示新的，因此始终只有一份。
- **Build** 是最终提交：写出 GDS/OAS/CSV/summary，替换同一份预览 layout，并展开 Result 区。
- 布局允许 **`rows × columns > N`**（例如 10 个 patch 放在 4 行 × 3 列，行尾留 2 个空槽位）；
  `rows × columns < N` 会在状态行提示无效并拒绝构建。
- patch definitions 文本框可直接复制粘贴。每行支持：
  - 3 列：`Px_nm, Py_nm, R_nm`
  - 4 列：`idx, Px_nm, Py_nm, R_nm`（按 idx 排序）
  - 逗号、分号或空白分隔；`#` / `//` 注释和可选表头行会被忽略；不允许混用 3 列与 4 列。
  - 构建时取前 N 个定义，并在 GDS 中重新编号为 `00 .. N-1`。
- **Result 区在 Build 成功后才会出现**：`Verify`、`Show violations`、`Export views`、
  `Statistics`。修改任意设置、定义或重新 Preview 都会立即隐藏结果区，避免旧结果误导。
- `Single patch...` 不再是 Tools 顶层入口，仅作为对话框内的次要按钮保留；
  原生参数调整仍通过 `Design100PCells` 的 Instance Properties 完成。
- 默认配置输出文件名保持不变：`design_100_10x10_pcell.*`；
  自定义布局为 `design_<N>_<rows>x<cols>_pcell.*`。

布局示意图（mock，非实际截图）：

![Pixelated Array dialog layout](docs/dialog_layout_mock.png)

**手工验证清单**：

1. 启动 KLayout 后 `Tools` 只有 1 项；**重启 KLayout 后不重复**（幂等）；
2. 改 N / Rows / Columns → 布局提示和空槽数实时更新；
3. 粘贴 10 行 `Px, Py, R`（3 列）→ `Preview` → 视图中出现 10 个 patch，
   Result 区保持隐藏，且不生成 `out/design_*.gds`；再次 `Preview` 仍只有一份 layout；
4. 点 `Build` → 结果区出现且显示 “10 of 10 supplied”；再次 `Build` 不会累积第二份 layout；
5. 点 `Verify` → 状态栏显示 `20 checks, 0 failed, 1 skipped`（无 gdstk 时）；
6. 修改 N/定义或点 `Preview` → Result 区隐藏，回到草稿态；
7. `Show violations` / `Export views` / `Statistics` 在 Build 后的结果区中出现并可产出文件。

## 作为 Salt 包安装（离线）

### 用脚本安装 / 卸载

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
插件源码下载后，在仓库根目录运行 `tools\manage_plugin.ps1 -Action install` 安装到
`KLAYOUT_HOME\salt\pixelated_array`；卸载使用同脚本的 `-Action uninstall`。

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
