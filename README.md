# pixelated_array

KLayout PCell 库 + 整片构建器，用于 `design_100` 像素化阵列 EBL 测试芯片：
10 × 10 个阵列（每个阵列是一片 12 边柱的规则阵列 AREF），两位编号、一个对准方块、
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
  build.py                 整片构建：读 design 表 → GDS/OAS/lyp/csv/summary
  checks.py                24 项校验，状态 PASS / FAIL / SKIP
  ui.py                    GUI：Tools 菜单七项动作，无窗口时自动降级
  dialogs.py               单 patch 参数对话框（仅 GUI；无窗口返回 None）
  views.py                 标准取景框（chip / patch / detail / label）与 PNG 导出
  charts.py                统计图（参数 4 联 + 间隙直方图，matplotlib Agg）
tech/design100.lyp         图层配色
data/design_100_patches_1nm.csv   100 行设计表（idx, Px, Py, R，单位 nm）
tests/smoke_build.py       无头冒烟测试（构建 + 4 项硬断言）
tests/smoke_single.py      单 patch 构建器（9 项断言：AREF 参数/居中/标签位置）
tests/smoke_checks.py      无头校验测试（构建 + 24 项校验）
tests/smoke_visuals.py     无头图像测试（4 张视图 + 2 张统计图）
tests/smoke_ui.py          GUI 模块的 no-op 测试（无窗口时不得报错）
tests/smoke_geometry.py    纯几何单测（12 边柱三种半径模式、柱数规则、编号尺寸，13 项）
tests/smoke_violations.py  失败必须带几何：坏片（pitch 45 µm）应产生 marker
tests/run_all.ps1          一次跑完以上 7 个无头测试
push.ps1                   一条命令设置 origin 并推送（可选）
```

## 冒烟测试

> 以下命令都在**仓库根目录**执行。

```powershell
# 一次跑完 7 个无头测试（KLayout 批处理 + offscreen Qt）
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
# A) KLayout 自带 Python（没有 gdstk）→ 23 PASS + 1 SKIP
klayout -b -r tests\smoke_checks.py

# B) 项目 venv（装了 gdstk 0.30.14）→ 24 PASS
python tests\smoke_checks.py
```

两种解释器的差异只体现在第三方交叉校验那一项：

```
A: 24 checks, 0 failed, 1 skipped      # SKIP 不算通过，也不影响 ok
B: 24 checks, 0 failed, 0 skipped
```

`SKIP` 是刻意设计的：旧脚本在没装 gdstk 时会打印 `PASS`，产生「全绿」的假象。
现在缺依赖一律 `SKIP`；文件读不开则直接 `FAIL` 并停止后续检查。

失败项还会带上**几何**，供 GUI 用 Marker 高亮：

```python
rep["markers"]     # [{"name": ..., "detail": ..., "geom": [(x0, y0, x1, y1), ...]}]
```

目前会输出几何的检查：间隙越界、阵列重叠、标签压阵列、标签出边框、对准标记位置。
在 KLayout 里点 `Tools ▸ design_100: show violations` 即把它们画在版面上。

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

装包（或 `klayout -j <仓库>`）后 `Tools` 菜单有 7 项：

| 菜单项 | 动作 |
|---|---|
| `design_100: build full chip` | 构建整片并在当前视图显示 |
| `design_100: single patch...` | 弹参数对话框（Px/Py/R/尺寸/点数/半径模式）→ 生成单阵列 |
| `design_100: verify chip` | 24 项校验 → 状态栏 + 消息框 |
| `design_100: show violations` | 把最近一次校验的失败几何画成 Marker |
| `design_100: export view as PNG` | 当前视图单图 |
| `design_100: export standard views` | 4 张标准视图 |
| `design_100: statistics charts` | 2 张统计图 |

**手工验证清单**（自动化测试覆盖不到 GUI 点击）：

1. 启动 KLayout 后 `Tools` 里出现 7 项；**重启 KLayout 后不重复**（幂等）；
2. `single patch` → 改几个参数 → 视图里出现单个阵列，编号在左上；
3. `build full chip` → 出现 10×10 整片，`zoom_fit` 生效；
4. `verify chip` → 消息框显示 `24 checks, 0 failed, 1 skipped`；
5. 用 `pitch_um=45` 造一个坏片后 `show violations` → 版面上出现红色违规框；
6. `export standard views` / `statistics charts` → `out/` 下各出现 4 / 2 张图。

## 作为 Salt 包安装（离线）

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
导出到一个空目录（等价于干净 clone），在 **KLayout 0.29.4** 下跑 `tests\run_all.ps1` → **7 tests, 0 failed**；
再把该目录作为 Salt 包挂到 `KLAYOUT_HOME\salt\` 下，`Design100PCells` 三个 PCell 正常注册。

### 无侵入验证包结构（不写用户目录）

KLayout 支持用 `KLAYOUT_HOME` 改 home，所以可以在工作区内模拟一次安装：

```powershell
$home = Join-Path $env:TEMP 'klhome'
# 把仓库（不含 .git / out）拷到 $home\salt\pixelated_array
$env:KLAYOUT_HOME = $home
klayout -b -rm "$home\salt\pixelated_array\pymacros\design100.lym" -r check.py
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
| M0 `checks.py` 移植 + 假绿灯修复（gdstk → SKIP） | **已完成**：无 gdstk 时 `24 checks, 0 failed, 1 skipped`；缺失文件 `FAIL` |
| M1 逻辑内聚：`geometry` / `pcell` / `build` 入包 | **已完成**，冒烟测试与参考版 GDS 逐字节一致（**KLayout 0.29.4**）；0.30.13 下几何一致、文件多出 32 字节属性前缀差异 |
| M2 GUI 外壳：菜单（单 patch / 整片 / 校验 / 导出 PNG） | **已完成**：7 项动作（含单 patch 参数对话框）与幂等菜单；GUI 内点击待人工验证（清单见下） |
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
