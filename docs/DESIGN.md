# design_100 → KLayout 原生插件（方案 C）开发文档

> 版本：**v1.1**（2026-12-13 按清理后的工作区复核：删除 `.pyfix` 相关条目、修正行号与计数、
> 补记声明式菜单的去重待核实项）
> 基线：v1.0（已整合 3 份调研：包规范 / 社区既有方案 / gdstk 与 GUI 校验）
> 目标：把「venv + PowerShell + Jupyter 三层拼接」收敛成 **一个 KLayout Salt 包 + 一套 GUI 交互**。
> 本文只做设计，不含实施。
>
> **仓库说明**：本文是完整的开发计划；其中引用的 `design_100_chip/`、`WINDOWS_SETUP.md`
> 属于上游设计项目，不在本仓库内。本仓库实现的是其中的**方案 C**（KLayout Salt 包 + GUI），
> 设计数据已随包提供（`data/design_100_patches_1nm.csv`）。

---

## 0. 结论与三处关键更正

**结论**：自建一个轻量 Salt 包（PCell 库 + autorun 宏 + 菜单），全部跑在 KLayout 自带 Python 上；除可选的第三方交叉校验外**零第三方依赖**，不再需要 venv / PowerShell / Windows 系统 Python。社区调研支持这个判断（无上位替代，fork 不划算，置信度约 85%）。

先纠正三个会直接影响实施的前提：

| # | 原先的假设 | 实际情况 | 影响 |
|---|---|---|---|
| 1 | 打成 `.lpk` 文件分发 | **KLayout 没有 `.lpk` 格式**：包就是「一个含 `grain.xml` 的目录」，由 Salt 管理（GUI 安装 / `klayout -y <name\|url>` / 直接拷进 `salt\`） | 分发方式改为「git 仓库源」或「目录拷贝」 |
| 2 | 配置/宏/包都在 `%APPDATA%\KLayout` | **`%APPDATA%\KLayout` 是安装目录**；KLayout **home** 是 `C:\Users\<you>\KLayout`（内含 `klayoutrc`、`macros/`、`pymacros/`、`python/`、`drc/`），**包装在 `~\KLayout\salt\<pkg>\`** | 本机 `salt\` 尚不存在，首次安装会创建 |
| 3 | KLayout 是 GPLv3 | KLayout 是 **GPL v2 或更新**；官方 License 页明确 **Ruby/Python 脚本不构成衍生作品**，可自选许可 | 包本身可用 MIT 发布（需在包内标注） |

另外发现现有校验脚本有一个**假绿灯** bug（见 §5.2），M0 里程碑里要先修。

---

## 1. 现状与「不优雅」的根因

| 现状组件 | 存在理由 | 真的必要吗 |
|---|---|---|
| KLayout 应用 0.29.4 | 求值 PCell、写 GDS、渲染 | **必要**，唯一的几何引擎 |
| 项目 venv（396.9 MB） | 放 `klayout` pip 绑定 + `gdstk` + matplotlib | **不必要**：KLayout 自带 Python 已有 numpy 1.26 / matplotlib 3.8 / pandas 1.5，`pya` 就是绑定 |
| 系统 Python + JupyterLab | 跑 notebook | 只在「保留 notebook」时必要 |
| `tools/run_pipeline.ps1` | 串起 6 个步骤 | **不必要**：GUI 菜单替代 |
| `bin/klayout.cmd` + 用户 PATH | 让 `klayout -b -r` 可用 | **不必要**：包内不再走 CLI |

根因：**几何引擎（KLayout）与执行环境（Python 3.13）被拆成两个世界**，只能靠文件与命令行衔接。实测表明 `pya` 所在的那个 Python 已经能画图，分裂没有技术理由。

---

## 2. 目标形态

**形态**：一个 Salt 包 `design_100`，装上后在 GUI 里表现为：

1. **库面板多一个 `Design100PCells`**（autorun 注册）→ 拖放 PCell、属性面板改参数、几何实时更新；
2. **`Tools ▸ design_100` 菜单** → 单 patch / 整片 / 校验 / 统计图 / 导出当前视图；
3. **校验不用看终端**：结论进状态栏与对话框，违规处用 Marker 在版面上高亮，只有统计才画图；
4. **一次生成一张图**：每个动作对应一个明确取景框。

**明确不做**：批处理 / `-b` CLI（`main_window()` 在批处理下为 `None`）、无人值守流水线、把 notebook 打进包。

---

## 3. 包目录结构

包目录与 `~\KLayout` 同构，加载规则也相同（`pymacros`/`macros` 递归扫描，`python`/`ruby` 进 `sys.path`）：

```
design_100/                        ← 包根（= salt\pixelated_array\）
├─ grain.xml                       ← 包元数据
├─ pymacros/
│   └─ design100.lym               ← autorun：注册库 + 声明菜单（幂等）
├─ python/
│   └─ design100/
│       ├─ __init__.py
│       ├─ pcell.py                ← MetaPillar / PatchArray / MetaLabel（现 pcell_lib.py）
│       ├─ font.py                 ← 矢量字体（现 font_9patch.py）
│       ├─ geometry.py             ← pillar_count / grid_to_nm / 参数校验
│       ├─ build.py                ← 整片构建（现 build_design100.py 的 build()）
│       ├─ checks.py               ← 24 项校验（去 gdstk，见 §5）
│       ├─ probe_gds.py            ← 零依赖 GDS 记录扫描器（可选，见 §5.3）
│       ├─ views.py                ← 取景框 + 截图
│       ├─ charts.py               ← 统计图（matplotlib，仅 D 类）
│       ├─ dialogs.py              ← 参数对话框 / 报告窗口
│       └─ ui.py                   ← 菜单装配、错误兜底、状态栏
├─ tech/
│   └─ design100.lyp               ← 图层配色（现 out/*.lyp）
└─ drc/                            ← 预留：可规则化的检查写成 DRC deck（文件即注册，天然幂等）
```

设计约束：

- **单一数据源**：PCell 与几何规则只在 `pcell.py` / `geometry.py`；
- **纯函数**：`build()`、`checks.run(layout)` 不依赖 GUI 状态，便于反复调用；
- **可降级**：`checks` 不依赖 `charts`，没有 matplotlib 也能出文字结论（虽然本机自带）。

---

## 4. GUI 交互设计（本方案的核心）

### 4.1 入口一：PCell 库（最原生的调参）

autorun 后库面板出现 `Design100PCells`；拖进版图后，在 **Instance ▸ Properties** 里改
`px_nm / py_nm / r_nm / size_um / npts / mode`，几何**立即**重算。

> 这是 notebook 做不到的：notebook 改参数要重跑 cell 才能看图。

### 4.2 入口二：`Tools ▸ design_100` 菜单

| 菜单项 | 行为 | 产出（一次一图） |
|---|---|---|
| `Single patch…` | 参数对话框（Px/Py/R/size/npts/mode）→ 在当前视图插入 `PatchArray` + 编号 + 缩放到位 | 单 patch 俯视图 |
| `Full chip…` | 读 `design_100_patches_1nm.csv` → 新视图生成 10×10 + 编号 + 标记 + die 边框 → `zoom_fit()` | 整片图 |
| `Verify…` | 对当前 layout 跑 24 项检查 | 状态栏 + 报告对话框 + Marker |
| `Statistics…` | Px/Py/R/填充比/间隙统计 | 4 联图（唯一需要 matplotlib 的入口） |
| `Export view PNG…` | 当前视图按像素出图 | 任意取景 |
| `Open output folder` | 打开 `out/` | — |

菜单优先用 `.lym` 的 `<menu-path>` **声明式**写法（KLayout 负责去重）；需要动态菜单时再用
`AbstractMenu.insert_menu / insert_item`（见 §7）。

### 4.3 状态栏与日志

每个动作结束写一行到 `MainWindow.statusBar()`：`design_100: 24/24 PASS (2.3 s)`；
失败时 `QMessageBox` + 报告对话框，并打开 `out/verify_report.txt`。

---

## 5. 校验体系重构

### 5.1 24 项检查的依赖事实

- **没有一项依赖 matplotlib**（matplotlib 只出现在文档图与四角图脚本里）；
- **只有第 24 项用 gdstk**，其余全部 `pya`；
- 第 9 项（AREF 的 a/b 向量、na/nb、实例中心）比第 24 项**严格得多**。

### 5.2 gdstk 到底做了什么，去掉损失多大

`verify_design100.py:291-307` 的唯一作用：用**非 KLayout** 解析器重读文件，断言
「1 个顶层 / 200 个引用 / 每 patch 恰好 1 个 AREF 且复制数 > 5000」。它**不**校验
AREF 的数值、dbu、图层、标签、标记、体积——那些都由 `pya` 完成。

**它证明的是可移植性**：「这份 GDS 能被第三方读、AREF 层次确实写进了文件」。
交付的全部性价比就是 113 KB 压着 140 万根柱，AREF 是唯一压缩手段，一旦某工具静默展开或误读，
「全 PASS」会掩盖风险。**结论：值得保留，但不是必须，且不应混进门禁。**

> **顺手发现的 bug（尚未修，M0 处理）**：`verify_design100.py:306-307` 在没装 gdstk 时走
> `ImportError` 分支，却仍 `check(..., True)` —— 在 KLayout 自带 Python（无 gdstk）里跑，会得到
> **假绿灯**的「24 checks, 0 failed」。第 85 行的 `check("GDS opens", True, ...)` 同样恒真（读不开早已抛异常）。

### 5.3 四条替代路线与选择

| 路线 | 可行性 | 结论 |
|---|---|---|
| ① 把 gdstk 装进 KLayout 自带 Python | **低**：KLayout 是 MinGW 版 CPython 3.11（`cp311-mingw_x86_64`），PyPI 轮子是 MSVC ABI 构建，二者 ABI/CRT 不保证兼容（未实测）；且污染安装目录（升级即失效） | 不采用 |
| ② 用自带 `strm2txt` / `strmcmp` | 已随 KLayout 安装（两个 `.exe` 存在于安装目录），但同一套 C++ 读写器，只算内部一致性；实际比对效果见 §12 第 10 条 | **采用一半**：用 `strmcmp` 补 GDS↔OAS 比对 |
| ③ 换第三方读者 | 需额外依赖 | 不采用 |
| ④ 零依赖原始记录扫描器 | ~100 行解析 `HEADER/UNITS/STRNAME/AREF(0x0B00)/COLROW(0x1302)/XY(0x1003)`，跑在 KLayout Python 内，与 `pya` 真正无关 | **采用**：`probe_gds.py` |

**采纳方案**：
1. gdstk 移出 24 项门禁，改为**独立的可移植性检查**，未安装时记 **SKIP**（不是 PASS）；
2. 新增 `probe_gds.py`（零依赖）替代 gdstk 的角色；
3. 新增 **GDS↔OAS 一致性**（`strmcmp`），补上现在完全没被检查的 OAS 盲区。

### 5.4 按「怎么给人看」重排（GUI 呈现）

| 类 | 内容 | 呈现方式 |
|---|---|---|
| **A 文字**（12 项） | 1-8、12、20、23、24 | 状态栏 / 消息框 / 日志 |
| **B 表格**（7 项） | 9、10、11、13、16、18、21 | 写 CSV/HTML 用浏览器看（`QTableWidget` 弹窗需实测，见 §9 R5） |
| **C 标记**（10 项） | 9、11、12、14、15、16、17、18、19、21 | `pya.Marker` + `LayoutView.add_marker`（或 `.lyrdb`） |
| **D 图**（3 项） | 11、13、22 | matplotlib（唯一需要画图的场景） |

> 分类**可重叠**（同一项可能既要表格也要 Marker，例如第 9 项），所以四类计数之和大于 24。

**原则**：能在版面上指出来就不画图。A 类措辞示例：

- `dbu 1 nm，顶层 CHIP_DESIGN_100，层 0/0 1/0 2/0 3/0 ✔`
- `100 PATCH + 100 LBL，命名连续；0 对重叠 ✔`
- `1 400 231 根柱 / 113 562 B = 0.081 B/柱 ✔`
- `第三方解码：1 顶层、200 引用、每 patch 1 AREF ✔`

C 类 Marker 映射：

| 失败项 | Marker 几何 |
|---|---|
| 间隙越界（11） | 整个间隙矩形红 Box，注记 `50.04 vs 50±2` |
| 重叠（12/15/19） | 两 bbox 交集填红 |
| 标签出界（17） | 标签 bbox 与 die 的差集 |
| 标签位置错（16） | 期望框（空心）+ 实测框 |
| AREF 参数错（9） | 整个 patch bbox + `na=…/exp …` |
| 标记位置错（18） | 期望/实际 50 µm 框 |
| 内容错（14） | 标签 bbox + 期望字符 |
| 中心标记未删（20） | 原点注记（无几何可标） |

### 5.5 最小图集（一次生成一张）

| 图 | 取景框 | 像素 | 来源 |
|---|---|---|---|
| 全片 | `top.bbox ±10` → ±1010 | 1600² | `preview_chip` |
| patch + 编号 | `p00.left−20…+10`, `top−4…+12` | 1200×640 | `preview_patch` |
| 柱子细节 | p00 左下 6×6 | 1200² | `preview_detail` |
| 编号字形 | `l00 bbox ±2` | 1350×900 | `preview_label` |
| 四角编号 | 每格 32×24，锚左上角 | 2080×572 | `render_corners`（保留） |
| 设计参数 | — | 1430×1170 | `render_report.table_figure` |
| 间隙直方图 | x 48–52 µm | 900×600 | 新增 |
| ~~标记特写~~ | — | — | 可删（A 类一行 + C 类 marker 足够） |

取景框全部由 `dbbox()` 推导（沿用 `render_klayout.py` 里 `build_views()` 的写法，该函数现从第 37 行起），改参数不失焦。

---

## 6. 打包与分发（Salt）

### 6.1 `grain.xml`

根元素 `<salt-grain>`，字段参照真实包（KQCircuits）：

```xml
<salt-grain>
 <name>design_100</name>
 <version>1.0.0</version>
 <api-version>0.29</api-version>          <!-- 最低 KLayout API 版本 = 版本依赖 -->
 <title>design_100 PCells & chip builder</title>
 <doc>打卡式 10x10 EBL 测试芯片：PCell 阵列 + 编号 + 对准标记</doc>
 <doc-url>https://example.invalid/design100</doc-url>
 <url>git+https://example.invalid/design100.git</url>
 <license>MIT</license>
 <author>…</author>
 <author-contact>…</author-contact>
 <hidden>false</hidden>
</salt-grain>
```

- `api-version` 就是「KLayout 版本依赖」：0.25 表示 0.24 不能装；
- `icon` / `screenshot` 为 base64 PNG（≤64×64），可选；
- 依赖项的 XML 标签名**没有公开文档**（GUI 的 "Depends on" 表维护），故本包不声明包间依赖。

### 6.2 安装 / 卸载

| 场景 | 做法 |
|---|---|
| GUI（在线） | `Tools ▸ Manage Packages ▸ Install New Packages` → 勾选 → `Apply` |
| GUI（离线） | 把含 `grain.xml` 的目录**直接拷进** `C:\Users\<you>\KLayout\salt\pixelated_array\` → 重启 |
| 命令行 | `klayout -y <name\|url>`（`-yd` 连依赖一起装）。**注意 `-i` 不是安装参数** |
| 自建索引 | 设 `KLAYOUT_SALT_MINE` 指向 `http(s)://` 或 `file:` 的索引 XML |
| 卸载 | `Tools ▸ Manage Packages ▸ Current Packages ▸ Remove Package` |

> 本机 `~\KLayout\salt\` 目前不存在，首次安装会创建。

### 6.3 许可

KLayout 为 **GPL v2+**。官方 License 页明确「Ruby/Python 脚本不构成衍生作品，可自由使用并自选许可」，
因此**包本体用 MIT** 是安全的，但要在包内清楚标注自己的许可，避免与 KLayout 的 GPL 混淆。
（复用 KLayout 的 C++ 代码则另当别论。）

---

## 7. 幂等性与生命周期（已实测的 API）

autorun 宏每次启动都会执行，四件事必须幂等：

| 目标 | 手段 | 实测/文档状态 |
|---|---|---|
| 库只注册一次 | `pya.Library.library_by_name(name)` → `None` 才注册 | ✅ 存在；文档明确「不存在返回 nil」 |
| 菜单不重复 | **首选** `.lym` 的 `<show-in-menu>` + `<menu-path>`（KLayout 负责去重） | 文档推荐 |
| 菜单不重复（代码路径） | `mw.menu().action(path)` → `None` 才 `insert_item` | ✅ 存在（`action` 返回 nil 表示路径无效） |
| 一次性初始化 | `Application.get_config(key)` + `set_config` + `commit_config` | ✅ 存在；**键不存在时抛异常**，必须 `try/except` |
| DRC/LVS | 作为 `drc/*.lym` 文件随包发布，由目录扫描注册 | 天然幂等 |

代码骨架（只用实测存在的 API）：

```python
import pya

LIB = "design_100"

def install_once(pcell_module, build_cb, verify_cb):
    # 1) 库：同名库已存在就不再注册
    #    注意 library_by_name 默认只查“未绑技术”的库（0.29 没有 '*' 通配）
    if pya.Library.library_by_name(LIB) is None:
        pcell_module.make_library()

    # 2) 菜单：GUI 才有 main_window()
    mw = pya.Application.instance().main_window()
    if mw is None:
        return

    menu = mw.menu()
    if menu.action("tools_menu.design_100.build") is None:
        act = pya.Action()
        act.title = "Full chip…"
        act.on_triggered(build_cb)
        menu.insert_item("tools_menu.design_100.end", "build", act)

    if menu.action("tools_menu.design_100.verify") is None:
        act = pya.Action()
        act.title = "Verify…"
        act.on_triggered(verify_cb)
        menu.insert_item("tools_menu.design_100.end", "verify", act)
```

坑（已记录）：

1. `Library.register()` 对同名库是**替换**而非报错——所以不会堆积，但会替换旧对象；**不要**用反复 register 来"刷新"。
2. `AbstractMenu` 的判重模型是 **路径 + Action**，不是 `QAction.objectName`；`clear_menu`/`delete_item` 后别留全局引用。
3. `get_config` 的配置**只在正常退出时写盘**（`-nc`/`-t` 不写），批处理基本不落盘 → 一次性动作本身要幂等（`os.makedirs(..., exist_ok=True)`），别依赖版本戳。
4. 子菜单的 `<menu-path>` 语法文档给的是插入点 + 显示名（形如 `tools_menu.design_100>end("design_100").end`），**本版本未实测**，见 §12。

### 开发迭代

- **无热重载**：改 `.py` 需重启 KLayout；`importlib.reload` 只对纯辅助模块有效，对已注册的 PCell 类与已连接信号无效；
- 开发期用 `klayout -j <源码目录>` 把仓库挂成 project 仓库，比反复装包快；
- 装包后直接改 `salt\pixelated_array\pymacros\*.lym` 并重启即可，**无需重装**；只有改 `grain.xml`/目录结构才需要重装。

---

## 8. 社区既有方案调研（是否重复造轮子）

**结论：没有上位替代；fork 不划算；自建薄包。**

| 项目 | 形态 | 覆盖度 | 许可 | 活跃度 | 建议 |
|---|---|---|---|---|---|
| [KQCircuits](https://github.com/iqm-finland/KQCircuits) | Salt 包 + PCell 库 | 编号/拼版/分层强，柱阵列无 | GPL-3.0 | v4.9.20（2026-12-02） | **只借鉴** |
| [KLayoutPhotonicPCells](https://github.com/sebastian-goeldi/KLayoutPhotonicPCells-core) | Salt/独立库 | 仅 PCell 框架 | GPLv3 | 最后提交 2020-01 | 借鉴基类 |
| [SiEPIC_EBeam_PDK](https://github.com/SiEPIC/SiEPIC_EBeam_PDK) | PDK 库 | 标记/分层，无拼版 | 自定义（未核实） | 2026-02 有推送 | 不适用 |
| [kfactory](https://github.com/gdsfactory/kfactory) | Python 库（KLayout 后端） | 阵列/导出强，无 GUI 调参 | MIT | v3.5.0（2026-10） | 借阵列 API |
| [gdsfactory](https://github.com/gdsfactory/gdsfactory) | Python 库 | 同上，生态更大 | MIT | 2026-12 活跃 | 备选 |
| [gds3xtrude](https://github.com/fsitok/gds3xtrude) | Salt 包 | 3D 查看 | AGPL-3.0 | 2019 停更 | 否 |
| [klayout-photonic-workbench](https://github.com/keikawa/klayout-photonic-workbench) | Salt 包 | PCell + 路由 + 网表 | MPL-2.0 | 0.23.16，2026-12 | 看现代菜单写法 |
| [hen900/klayout_macros](https://github.com/hen900/klayout_macros) | 宏 | 拼版 GUI | 未核实 | 2023-08 | 借鉴拼版 |
| [yoshikisd/KLayout-macros](https://github.com/yoshikisd/KLayout-macros) | 宏 | 点阵 PCell | 未核实 | 2024-09 | 借鉴阵列写法 |

**最值得照抄的三处**：

1. KQCircuits 的 `grain.xml` + 库注册 + 菜单宏写法（`edit_node_plugin`）；
2. KQCircuits 的 [`label_polygons.get_text_polygon`](https://iqm-finland.github.io/KQCircuits/api/kqcircuits.util.label_polygons.html)（OAS 矢量字库，正好对应我们 5×7 µm 编号需求）；
3. KQCircuits 的 [`MaskLayout` 的 `chips_map` / `position_label`](https://iqm-finland.github.io/KQCircuits/api/kqcircuits.masks.mask_layout.html)（拼版与编号摆放）。

**体积关键点**：直接用 KLayout 原生 `CellArray`（AREF），OAS 用 repetition，**绝不 flatten**。

---

## 9. 风险复评

| 上轮风险 | 方案 C 下 | 说明 |
|---|---|---|
| ① 依赖装进 KLayout Python，升级被清空 | **消失** | 默认不装任何第三方包（numpy/matplotlib 自带） |
| ② gdstk 的 ABI | **消失** | 不装；改用零依赖扫描器 + `strmcmp`（§5.3） |
| ③ autorun 幂等 | **存在但可解** | `library_by_name` / `menu.action` / 声明式 `<menu-path>`（§7） |
| ④ `-b` 下 `main_window()` 为 `None` | **消失**（GUI-only） | 明确不支持 CLI |
| ⑤ 包格式/安装参数 | **主要点已澄清** | 没有 `.lpk`；用 Salt 目录/git 源/`-y`（§6.2）；`salt\` 首次创建行为等细节仍见 §12 |
| ⑥ notebook 归属 | **已定** | 本地保留，不入包（§11） |
| ⑦ matplotlib 版本 | **不影响** | 自带 3.8.0，且只有 D 类 3 个图用它 |

新增风险：

| # | 风险 | 缓解 |
|---|---|---|
| R1 | 开发迭代慢（无热重载） | `klayout -j` 挂源码；逻辑先用 `-b` 脚本冒烟 |
| R2 | 包内 `python/` 的导入路径 | 安装后 KLayout 自动加入 `sys.path`；开发期手工 `sys.path.insert` |
| R3 | GUI 回调异常静默 | 每个回调外包 `try/except` → `QMessageBox` + 崩溃日志 |
| R4 | 整片重建 ~1.5 s | 可接受；必要时 `QTimer` + 状态栏进度 |
| R5 | `QTableWidget` 弹窗需实测（KLayout 自带 Qt 与 site-packages 里的 PyQt5 混载有风险） | 表格先写 CSV/HTML，浏览器看；确认安全后再上控件 |
| R6 | 现有 `verify` 的假绿灯 | M0 先修 `ImportError → SKIP` 与 `check("GDS opens", True)` |

---

## 10. 实施路线

| 里程碑 | 内容 | 验收标准 |
|---|---|---|
| **M0 修 bug** | `verify` 的 SKIP 语义、假绿灯；`gdstk` 移出门禁 | 无 gdstk 时输出 `24 checks, 0 failed, 1 skipped` |
| **M1 逻辑内聚** | `pcell/font/geometry/build/checks` 收进包内模块；`probe_gds.py` + `strmcmp` GDS↔OAS | `-b` 冒烟脚本：建片 → 全项 PASS，含 GDS↔OAS |
| **M2 GUI 外壳** | autorun 宏 + PCell 库 + 菜单（单 patch / 整片 / 校验 / 导出 PNG）+ 状态栏 | 启动即见菜单；重复启动无重复项；点「Full chip」出整片 |
| **M3 可视化** | Marker 高亮 + 报告对话框 + 统计图 | 故意把 pitch 改成 60 µm，校验能在版面指出问题 |
| **M4 打包** | `grain.xml` + 拷进 `salt\` → 安装/卸载验证 | 装上后功能同 M3；卸载后无残留菜单 |
| **M5 分发** | 推到 git 仓库作为 Salt 源；notebook 留仓库 | 干净机器装包即用，无需 Python/venv |

---

## 11. notebook 的定位（已定）

- **保留在本地仓库**：作为「读得懂的文档 + 可复算的结果」；
- **不进包**：避免把 ipykernel / venv 依赖带进用户机器；
- 职责分离：**GUI 负责生产与调参，notebook 负责解释与展示**。
- 因此本地仍保留一个 Python 环境（当前 venv）仅供 notebook 使用——这是 venv 唯一保留的理由。

---

## 12. 待核实清单（实施前逐条确认）

1. `.lym` 子菜单 `<menu-path>` 的确切语法（文档示例 `tools_menu.design_100>end("design_100").end`，未实测）；
2. `AbstractMenu` 在 0.29.4 是否有 `is_valid(path)`（本机 `dir()` 里**未见**，实测存在的是 `action/insert_item/insert_menu`）；
3. `~\KLayout\salt\` 首次创建与包加载的实际行为（装一个空壳包验证）；
4. `pymacros` autorun 与 `libraries/` 静态库、`drc/` 的加载先后；
5. `grain.xml` 依赖项标签名（无公开文档）；
6. `KLAYOUT_SALT_MINE` 自建索引的最小 XML 结构；
7. `pya.QTableWidget` 在 GUI 回调里是否稳定（R5）；
8. `pya.Marker` + `LayoutView.add_marker` 的实际视觉效果与 `clear_markers` 时机；
9. KLayout 0.30/0.31 与 0.29 在上述 API 上的差异（升级兼容性）；
10. `strmcmp` 对 GDS↔OAS 的实际可用性与退出码语义；
11. 声明式 `<menu-path>` + `<show-in-menu>` 在 autorun 宏被**重复执行**时是否自动去重（文档只推荐声明式，未实测；若不去重则需退回 §7 的 `menu.action()` 判重）。

---

## 附：本文档的证据来源

- 本机实测：`pya` API 存在性、KLayout home 结构、`klayoutrc`、内嵌 Python 包清单（numpy/matplotlib/pandas/scipy/pip，无 gdstk/ipykernel）；
- 子代理 `pkg-spec`：Salt 包规范、`grain.xml`、安装/卸载、`<menu-path>`、幂等性、许可（附官方文档与论坛链接）；
- 子代理 `prior-art`：Salt 索引与 GitHub 生态调研（附仓库与 release 链接）；
- 子代理 `gdstk-gui`：`verify_design100.py` 逐行分析、24 项 A/B/C/D 分类、最小图集、四条替代路线。
