# Vega PowerPlay Editor

AMD Vega 系列显卡 **PowerPlay 表（PPT）** 的解析与编辑工具。

读取固件镜像或驱动正在使用的软表，按字段修改功耗、频率、电压、风扇，再通过 **SPPT（注册表）** 交给驱动生效。**不刷写固件。**

纯 Python + Tkinter，无第三方依赖。

---

## 为什么只动注册表

Vega 的 VBIOS 没有加密，但有**卡端签名校验**：改过的 ROM 即使 `-f` 强行刷入，也会在 POST 阶段被片上安全处理器拒绝，表现为黑屏。

所以修改固件的路是死的。可行的路是 **SPPT**：AMD 驱动会优先使用注册表里的 `PP_PhmSoftPowerPlayTable`，覆盖固件中的那张表。驱动读的是整块表，因此频率档位、电压曲线、功耗墙这些**结构性改动**都能生效。

这条路可逆——删掉注册表值就回到固件默认，不涉及刷写风险。

---

## 功能

**解析**
- 自动识别 PCI ROM / PCIR / AtomBIOS（经典与紧凑头）/ 主数据表 / PowerPlayInfo
- Vega 10 与 Vega 20 两套布局自动分派，无需手动选型号
- 每个字段显示绝对偏移、原始字节与换算值

**编辑**
- ★ **简易调节**：核心/显存最高频率、软超频上限、电压天花板、整卡功耗墙
- ★ **档位调节**：逐档修改频率、电压、索引，自动联动
- **参数页**：双击任意单元格精确改到单字段
- **十六进制查看器**：2KB 分页，PPT 区域高亮
- 电压/温度/频率等字段带**安全边界校验**；枚举类字段写入前**二次确认**

**落地**
- 读注册表 SPPT / 写回 / 导出 `.reg`（附 `*_remove.reg`）/ 与现有值逐字节对比 / 删除回滚
- 导出 PP 表为 `.bin`，支持无显卡环境下离线编辑

**分析**
- `--dump` 打印全部字段，`--diff` 比较两个镜像
- 导出 ROM 时自动修复 0x21 校验和并生成 `.diff.txt`

---

## 支持范围

| 系列 | 型号 | Device ID | 表长 |
|---|---|---|---|
| Vega 10 | RX Vega 56 / 64 / Frontier Edition | `1002:687F` / `6863` | 960 B（64 字节对齐） |
| Vega 10 | Radeon Instinct MI25 | `1002:6860` | 681 B（紧凑布局） |
| Vega 20 | Radeon VII | `1002:66AF` | 1730 B（扁平布局） |
| Vega 20 | Radeon Pro VII / MI50 | `1002:66A1` | 1730 B |

> MI25 与消费卡结构相同，但子表不做对齐，表长 681 而非常见的 960。解析器只依赖子表指针，两种打包都能正确处理。

**不在范围内**：Navi / RDNA 及更新架构。表结构完全不同，且已有 [Red BIOS Editor](https://www.igorslab.de/)（固件级）与 [MorePowerTool](https://www.igorslab.de/)（SPPT）覆盖。

---

## 安装

### 便携版（Windows）

从 [Releases](../../releases) 下载：

| 文件 | 用途 |
|---|---|
| `VegaVBIOS编辑器.exe` | 图形界面，双击运行 |
| `VegaVBIOS编辑器_CLI.exe` | 命令行，用于 `--dump` / `--diff` / `--sppt-*` |

绿色单文件，无需安装 Python。首次启动需几秒解压自身。

### 源码运行

要求 **Python 3.8+**，且带 `tkinter`（Windows 官方安装包默认包含）。

```bash
git clone <repo>
cd vega_vbios_editor
python main.py                 # 启动 GUI
python main.py your.rom        # 启动并载入镜像
```

Windows 也可双击 `start_editor.bat`。

---

## 快速开始

1. **文件 → 打开**，载入 `.rom` / `.bin`；或 **文件 → 从注册表载入 SPPT** 读当前生效的表
2. 在 **★ 简易调节** 页填新值，点「应用」；或用 **★ 档位调节** 逐档微调
3. 切到 **十六进制** 页核对改动
4. **工具 → 写入 SPPT 到注册表**（需管理员），或 **导出 SPPT 注册表文件** 生成 `.reg`
5. 重启，用 GPU-Z / HWiNFO 核对
6. 出问题进安全模式，导入 `*_remove.reg` 或用 **工具 → 删除注册表中的 SPPT**

> 落盘前强烈建议先 **导出 PP 表二进制** 备份当前值。

---

## 命令行

```bat
:: 解析并打印全部参数
VegaVBIOS编辑器_CLI.exe your.rom --dump

:: 比较两个镜像
VegaVBIOS编辑器_CLI.exe --diff original.rom modified.rom

:: SPPT（读无需管理员，写/删需要）
VegaVBIOS编辑器_CLI.exe --sppt-list
VegaVBIOS编辑器_CLI.exe --sppt-dump 0003
VegaVBIOS编辑器_CLI.exe --sppt-read 0003 backup.bin
VegaVBIOS编辑器_CLI.exe --sppt-write 0003 modified.bin
VegaVBIOS编辑器_CLI.exe --sppt-delete 0003
```

---

## 工作原理

```
0x55AA → PCIR → AtomBIOS 头 → 主数据表 → 索引 15 = PowerPlayInfo
                                                  │
Vega 10：头 0x56 + 19 个子表指针 ── GFXCLK / MCLK / VDDC / Fan / PowerTune …
Vega 20：扁平布局，PPTable_t 内嵌于 +0x1DA
```

- **Vega 10** 时钟原始单位为 10 kHz（÷100 得 MHz），电压直接是 mV
- **Vega 20** 时钟直接是 MHz，电压是 mV×4（Q2）
- 换算统一走 `FieldDef.scale`，解析与 UI 共用同一套规则

详细偏移表：

- [`docs/vega10_ppt_layout.md`](docs/vega10_ppt_layout.md)
- [`docs/vega20_ppt_layout.md`](docs/vega20_ppt_layout.md)

---

## 验证

```bash
python tests/run_tests.py          # 合成 Vega56 ROM 自检
python tools/smoke_validation.py   # 编辑边界的回归测试
python tools/verify_vega20_layout.py [样本.rom]
```

Vega 20 的布局验证需要一个真实 Radeon VII / MI50 固件（版权归属 AMD，未入库，见 `.gitignore`）：

```bash
python tools/verify_vega20_layout.py tests/vega20_amd_sample.rom
```

工具会断言 `sizeof(PPTable_t) == usStructureSize − 0x1DA`（1256 == 1256）。

---

## 已知限制

- **Vega 20 的 SPPT 未在真机验证**（手头没有对应显卡）。布局已逐字节核实，但"写进去驱动是否采纳"仍需实机确认。
- **MI25 的 681 字节 SPPT** 同样未实机验证。驱动按表头 `usStructureSize` 读取，逻辑上自洽。
- **MI25 / MI50 的 OD 表为空**，WattMan 不暴露调优范围；频率只能直接改表，不能靠 OD 上限。
- **Vega 10 的显存电压、VDDCI 各只有一档**，修改是全局生效，没有低负载分档。
- Vega 10 的 SoC 电压没有独立表，MCLK 的 `SOC_VDD` 索引指向 VDDC 表。

---

## 免责声明

本项目仅用于学习与研究。

写入错误的 PowerPlay 表可能导致驱动无法加载（黑屏 / 设备管理器代码 43）。作者不对任何硬件损坏、数据丢失或其他后果负责。

**写入前请备份原始表并保留 `*_remove.reg`，确认你知道如何进入安全模式恢复。**

