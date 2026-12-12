# pixelated_array

KLayout PCell 库 + 整片构建器，用于 `design_100` 像素化阵列 EBL 测试芯片：
10 × 10 个阵列（每个阵列是一片 12 边柱的规则阵列 AREF），两位编号、一个对准方块、
2 × 2 mm die 边框，输出 GDS/OASIS。

本仓库按 [../docs/design100_klayout_plugin_plan.md](../docs/design100_klayout_plugin_plan.md)（方案 C）
组织，最终形态是一个 **KLayout Salt 包**：装进 KLayout 后在 GUI 里提供 PCell 库与菜单。

## 结构

```
grain.xml                  Salt 包元数据（KLayout 包就是「含 grain.xml 的目录」）
pymacros/design100.lym     autorun 宏：启动时注册 Design100PCells（幂等）
python/design100/
  geometry.py              纯几何：柱多边形、柱数规则、数字标签多边形、图层与 dbu
  pcell.py                 MetaPillar / PatchArray / MetaLabel 三个 PCell
  font.py                  矢量数字字体（取自参考 GDS）
  build.py                 整片构建：读 design 表 → GDS/OAS/lyp/csv/summary
  checks.py                24 项校验（M0 移植，尚未提交）
tech/design100.lyp         图层配色
data/design_100_patches_1nm.csv   100 行设计表（idx, Px, Py, R，单位 nm）
tests/smoke_build.py       无头冒烟测试
```

## 冒烟测试

```powershell
# 用 KLayout 应用跑（PCell 由它求值）
klayout -b -r pixelated_array\tests\smoke_build.py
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

## 状态

| 里程碑（开发文档 §10） | 状态 |
|---|---|
| M0 `checks.py` 移植 + 假绿灯修复（gdstk → SKIP） | 未开始（旧脚本仍在 `design_100_chip/`） |
| M1 逻辑内聚：`geometry` / `pcell` / `build` 入包 | **已完成**，冒烟测试与参考版 GDS 逐字节一致 |
| M2 GUI 外壳：菜单（单 patch / 整片 / 校验 / 导出 PNG） | 未开始 |
| M3 可视化：Marker / 报告对话框 / 统计图 | 未开始 |
| M4 打包：`salt\` 安装与卸载验证 | 未开始 |
| M5 分发：GitHub + Salt 源 | 未开始 |

## 许可

MIT（见 `LICENSE`）。KLayout 本身是 GPL v2+，官方许可页明确「Ruby/Python 脚本不构成衍生作品」，
因此本包可独立以 MIT 发布。
