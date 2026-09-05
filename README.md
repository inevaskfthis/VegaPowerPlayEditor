# AMD Vega 56/64 VBIOS 编辑器

一个用纯 Python 编写的 AMD Vega 10 系列（Vega 56 / Vega 64 / Vega Frontier Edition）VBIOS 解析、编辑与导出工具。它读取显卡固件镜像（`.rom` / `.bin`），解析出 PCI ROM 头、PCIR、AtomBIOS 头、主数据表以及 Vega10 PowerPlay 表，并以图形界面展示核心/显存时钟、电压、功耗、风扇等参数，支持直接编辑并导出修改后的镜像。

> ⚠️ **免责声明**：刷写修改后的 VBIOS 存在使显卡无法启动（变砖）的风险。本工具仅供学习研究，作者不对任何因使用本工具造成的硬件损坏、数据丢失或其他后果负责。**刷写前务必备份原始固件，并确认你知道如何恢复。**

---

## ✨ 功能特性

- **结构化解析**：自动识别经典 / 紧凑 AtomBIOS 头，定位主数据表与 PowerPlayInfo 表，无需手动指定偏移。
- **图形化参数浏览**：按下述标签页分类展示全部电源/时钟/电压/风扇参数及它们在镜像中的绝对偏移与原始字节。
- **★ 简易调节**：直接输入「核心最高频率 / 显存最高频率 / 软超频上限 / 电压极限」，一键应用到对应档位，无需懂结构细节。
- **★ 档位调节**：逐档查看与修改 GFXCLK（核心）各档频率、MCLK（显存）各档频率、VDDC 各档电压，自动联动档位索引。
- **参数页细调**：在每个参数标签页中双击任意单元格，做精确到单个字段的编辑。
- **十六进制查看器**：按 2KB 分页查看整段镜像，PPT 区域高亮，方便核对修改字节。
- **保存即校验**：「另存为」导出新镜像时，自动修复 0x21 处 PCI ROM 校验和，并生成 `.diff.txt` 字节差异报告。
- **命令行工具**：`--dump` 打印全部解析参数，`--diff` 比较两个镜像的字节差异，便于脚本与排错。

## 🖥️ 支持的固件

| 型号 | Device ID | GFXCLK 表修订 | 说明 |
|------|-----------|---------------|------|
| AMD RX Vega 56 | `1002:687F` | rev 1（记录 13 字节） | 已逐字节验证 |
| AMD RX Vega 64 | `1002:687F` | rev 1 | 同 Vega10 布局 |
| AMD RX Vega Frontier Edition | `1002:6863` | rev 0（记录 9 字节） | 已验证，自动按 rev 选布局 |

解析逻辑依据内核 `drivers/gpu/drm/amd/pm/powerplay/hwmgr/vega10_pptable.h` 实现，已对真实 XFX RX Vega 56 与 AMD RX Vega FE 固件逐字节校验。GFXCLK 依赖记录的字节数随表修订（rev 0 = 9 字节 / rev 1 = 13 字节）变化，工具会读取表头 rev 自动选择正确的记录布局，避免错位。

---

## 🚀 运行方式

### 方式一：便携 EXE（推荐普通用户）

`dist/` 目录已附带两个绿色单文件（由源码打包，无需安装 Python）：

| 文件 | 说明 |
|------|------|
| `VegaVBIOS编辑器.exe` | 图形界面版，双击即用，无控制台窗口 |
| `VegaVBIOS编辑器_CLI.exe` | 命令行版，保留控制台，用于 `--dump` / `--diff` |

> 首次启动需要几秒解压自身到临时目录，属正常现象。详见 `dist/使用说明.txt`。

### 方式二：Python 源码

要求 **Python 3.8+ 且带有 `tkinter`**（官方 Windows 安装包默认包含）。

```bash
# 直接启动图形界面（可附镜像路径）
python main.py
python main.py path/to/your.rom

# 或使用启动脚本（Windows）
start_editor.bat
```

#### 命令行用法

```bash
# 解析并打印全部参数（不启动界面）
python main.py your.rom --dump
VegaVBIOS编辑器_CLI.exe your.rom --dump

# 比较两个镜像的字节差异
python main.py --diff original.rom modified.rom
VegaVBIOS编辑器_CLI.exe --diff original.rom modified.rom
```

---

## 📖 使用流程

1. **文件 → 打开**，载入 VBIOS 镜像（`.rom` / `.bin`）。
2. 在 **★ 简易调节** 页直接填入核心/显存最高频率、软超频上限、电压极限，点「应用」。
3. 在 **★ 档位调节** 页逐档微调核心频率、显存频率、核心电压；或在各参数标签页**双击单元格**做精确编辑。
4. 切到 **十六进制** 页核对改动字节，确认无误。
5. **文件 → 另存为** 导出新镜像 —— 自动修复校验和并生成 `原名.diff.txt` 差异报告。
6. 用你熟悉的刷写工具（如 amdvbflash / ATI Flash）刷入，**先备份原始固件**。

---

## 🔧 自行打包为 EXE

仓库提供 `build_exe.bat`（Windows），会：

1. 自动查找带 `tkinter` 的 Python；
2. 创建隔离虚拟环境 `.build_env`（不污染系统 Python）；
3. 安装 PyInstaller；
4. 分别打包 GUI 版（无控制台）与 CLI 版（带控制台）到 `dist/`。

```bat
build_exe.bat
```

> 注意：在含中文路径的目录下，PyInstaller 清理上一轮产物时偶发 `SHFileOperationW 失败: 0x2`，脚本已做规避（先手动删除旧 exe）。如遇其它问题，删除 `dist/` 与 `build/` 后重试。

---

## 📂 项目结构

```
vega_vbios_editor/
├── main.py                 # 入口：GUI + CLI（--dump / --diff）
├── start_editor.bat        # 源码启动脚本（Windows）
├── build_exe.bat           # 打包为便携 EXE
├── vbios/                  # 解析/编辑核心库
│   ├── __init__.py         # 版本号
│   ├── fields.py           # FieldDef / FieldValue 声明式字段与读写
│   ├── parser.py           # PCI ROM / PCIR / AtomBIOS 头 / 主数据表解析
│   ├── ppt.py              # Vega10 PowerPlay 表解析（含各子表布局）
│   ├── checksum.py         # 0x21 校验和修复与校验
│   └── gui.py              # Tkinter 图形界面
├── tests/
│   ├── run_tests.py        # 合成 Vega56 ROM 自校验测试
│   └── vega56_sample.rom   # 测试样本
└── dist/                   # 打包产物（GUI/CLI 两个 EXE + 使用说明）
```

---

## 🧩 解析原理（简述）

```
0x55AA 签名
  └─ 0x18   → PCIR 结构（厂商/设备 ID、镜像长度）
  └─ 0x48   → AtomBIOS 头（'ATOM' 签名、固件名）
       └─ 主数据表指针（位置随头版本变化，自动探测：0x30/0x32/0x20/0x22/0x1E）
            └─ 索引 15 = PowerPlayInfo（PPT 基址）
                 └─ Vega10 PPT 头（0x5C）+ 19 个子表指针（相对偏移）
                      ├─ 电源状态表
                      ├─ 核心时钟 GFXCLK 依赖表（按 rev 选 9B/13B 布局）
                      ├─ 显存时钟 MCLK 依赖表
                      ├─ SOCCLK / DCEFCLK / PIXCLK / DISPCLK / PHYCLK
                      ├─ VDDC / VDDMem / VDDCI 电压查找表
                      ├─ 风扇表、PowerTune 表、热控制、PCIe 表
                      └─ MM 依赖表
```

- 时钟原始单位为 **10 kHz**（`scale=100` 换算为 MHz）；电压单位为 **mV**。
- 所有字段用 `FieldDef` 声明式描述，GUI 与 CLI 共用同一套定义与换算规则，确保「显示值」与「写回字节」一致。
- GFXCLK 第 `i` 档的 `vdd_ind = i`，直接映射到 VDDC 查找表第 `i` 档，修改电压时会保持该联动。

---

## ✅ 测试

```bash
python tests/run_tests.py
```

测试会构建一个结构与真实 Vega10 固件一致的合成 64KB ROM，覆盖解析、编辑写回、校验和修复等路径，并验证解析无异常告警（`issues` 为空）。

---

## 📄 许可证

本项目以 **MIT 许可证** 发布。详见 `LICENSE`（如有）。

> 再次提醒：本工具仅用于学习与研究。修改并刷写显卡固件可能使设备失去保修乃至损坏，风险自负。
