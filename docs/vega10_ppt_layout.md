# Vega 10 PowerPlay 表布局

适用于 Vega 56 / Vega 64 / Vega Frontier Edition / MI25 / WX 8200 / WX 9100。
本文的偏移来自内核 `vega10_pptable.h`（`#pragma pack(push,1)`），并已对 6 份消费卡
+ 2 份 MI25 固件逐字节核对。

## 数据来源

| 项目 | 内容 |
|---|---|
| 结构定义 | 内核 `drivers/gpu/drm/amd/pm/powerplay/hwmgr/vega10_pptable.h` |
| 验证样本 | 6 份 RX Vega 56/64（Asus ×3、PowerColor、Sapphire、测试样本）+ 2 份 MI25 |
| 解析实现 | `vbios/ppt.py`（`class PPT`） |

## 顶层结构

```
PPT 基址 = AtomBIOS 主数据表索引 15（PowerPlayInfo）指向的位置
```

### 头字段（相对 PPT 基址，`pack(1)`）

| 偏移 | 长度 | 字段 |
|---:|---:|---|
| 0x00 | 4 | `sHeader`（`usStructureSize` / `ucTableFormatRevision` / `ucTableContentRevision`） |
| 0x04 | 1 | `ucTableRevision` |
| 0x05 | 2 | `usTableSize` |
| 0x07 | 4 | `ulGoldenPPID` |
| 0x0B | 4 | `ulGoldenRevision` |
| 0x0F | 2 | `usFormatID` |
| 0x11 | 4 | `ulPlatformCaps` |
| 0x15 | 4 | `ulMaxODEngineClock`（10 kHz 单位，÷100 得 MHz） |
| 0x19 | 4 | `ulMaxODMemoryClock` |
| 0x1D | 2 | `usPowerControlLimit`（%） |
| 0x1F | 2 | `usUlvVoltageOffset`（mV） |
| 0x21 | 2 | `usUlvSmnclkDid` |
| 0x23 | 2 | `usUlvMp1clkDid` |
| 0x25 | 2 | `usUlvGfxclkBypass` |
| 0x27 | 2 | `usGfxclkSlewRate` |
| 0x29 | 7 | `ucGfxVoltageMode` … `ucDcefVoltageMode`（7 个 UCHAR） |
| 0x30 | 38 | **19 个 USHORT 子表偏移**（相对 PPT 基址） |

**结构体总长 = 0x56（86 字节）。**

### 19 个子表指针（按声明顺序）

| 偏移 | 字段 | 指向 |
|---:|---|---|
| 0x30 | `usStateArrayOffset` | 电源状态表 |
| 0x32 | `usFanTableOffset` | 风扇表 |
| 0x34 | `usThermalControllerOffset` | 热控制器 |
| 0x36 | `usSocclkDependencyTableOffset` | SOCCLK 依赖表 |
| 0x38 | `usMclkDependencyTableOffset` | MCLK 依赖表 |
| 0x3A | `usGfxclkDependencyTableOffset` | GFXCLK 依赖表 |
| 0x3C | `usDcefclkDependencyTableOffset` | DCEFCLK 依赖表 |
| 0x3E | `usVddcLookupTableOffset` | VDDC 电压表 |
| 0x40 | `usVddmemLookupTableOffset` | VDDMem 电压表 |
| 0x42 | `usMMDependencyTableOffset` | MM 依赖表 |
| 0x44 | `usVCEStateTableOffset` | VCE 状态表 |
| 0x46 | `usReserve` | 保留（Vega10 无 PPM） |
| 0x48 | `usPowerTuneTableOffset` | PowerTune 表 |
| 0x4A | `usHardLimitTableOffset` | 硬限制表 |
| 0x4C | `usVddciLookupTableOffset` | VDDCI 电压表 |
| 0x4E | `usPCIETableOffset` | PCIe 表 |
| 0x50 | `usPixclkDependencyTableOffset` | PIXCLK 依赖表 |
| 0x52 | `usDispClkDependencyTableOffset` | DISPCLK 依赖表 |
| 0x54 | `usPhyClkDependencyTableOffset` | PHYCLK 依赖表 |

## 两种打包方式

同样 17 个子表，不同固件的排布完全不同：

| | RX Vega 56（消费卡） | MI25（服务器卡） |
|---|---|---|
| `usStructureSize` | **960** | **681** |
| 首个子表 `state` | 0x80 | 0x5C |
| 对齐 | 全部 **64 字节对齐** | **无对齐，紧凑排列** |
| 子表偏移示例 | 128 / 192 / 224 / 240 / 256 / 320 | 92 / 122 / 140 / 144 / 148 / 180 |
| 表尾 | 大量 0 填充 | 紧接下一张表 |

**解析方式**：只认子表指针，不假设固定偏移，因此两种打包都能正确处理。

> MI25 的 0x56–0x5B 有 6 字节超出结构体定义的保留数据，首个子表从 0x5C 开始。
> 不要按"结构体 0x56 之后就一定是子表"来硬编码。

## 子表记录布局

| 子表 | 固定头 | 单条记录 | 记录字段 |
|---|---:|---:|---|
| 电源状态表 `state` | 2（rev + count） | **14** | soc_hi/lo, gfx_hi/lo, mem_hi/lo (各 1B), class(2B), caps(4B), class2(2B) |
| GFXCLK 依赖表 | 2 | **9 或 13** | 见下 |
| SOCCLK / DCEFCLK / DISPCLK / PIXCLK / PHYCLK | 2 | **5** | clk(4B) + vddInd(1B) |
| MCLK 依赖表 | 2 | **7** | clk(4B) + vddInd(1B) + vddMemInd(1B) + vddciInd(1B) |
| VDDC / VDDMem / VDDCI 查找表 | 2 | **2** | USHORT mV |
| MM 依赖表 | 2 | **17** | index(1B) + 4×clk(4B) |
| 风扇表 | 1（rev） | **0x20** | 见 `FAN_FIELDS` |
| PowerTune 表 | — | **0x29** | 见 `POWERTUNE_FIELDS` |
| 热控制器 | — | **2** | — |
| PCIe 表 | — | **2** | — |

### GFXCLK 记录的两种修订

节点的 rev 在依赖表头部（+1），决定单条记录长度：

```
rev 0 →  9 字节: clk(4) + vddInd(1) + cksv(2) + avfs(2)
rev 1 → 13 字节: 上述 + ext(4, ACG 扩展)
```

| 样本 | GDP rev | 记录长度 |
|---|---|---|
| XFX RX Vega 56 | 1 | 13 |
| AMD RX Vega Frontier Edition | 0 | 9 |
| MI25 | 0 | 9 |

**按 rev 选布局，否则整表错位。** 实测 Vega FE 与 MI25 都是 rev 0，Vega 56 是 rev 1。

## 电压体系

三层结构，不是"一个电压值"：

```
VDDC 查找表（8 档离散 mV）
        ↑ vddInd 索引
GFXCLK 记录 ── clk / vddInd / cksv / avfs
                     └── avfs: 该档的 AVFS 电压偏移（mV）
```

### 三个电压表

| 表 | 典型长度 | 作用 |
|---|---|---|
| VDDC | 8 档 | 核心电压，被 GFXCLK 的 `vddInd` 索引 |
| VDDMem | **1 档** | 显存电压，所有 MCLK 记录都指向索引 0 |
| VDDCI | **1 档** | 显存接口电压，同上 |

MCLK 记录里的 `vddInd` 字段名为 **SOC_VDD**，指向的是 **VDDC 表**——Vega10 没有独立的 SoC 电压表。

### 电压模式 `uc*VoltageMode`

`vega10_pptable.h` L69–71：

```c
#define ATOM_Vega10_VoltageMode_AVFS_Interpolate   0
#define ATOM_Vega10_VoltageMode_AVFS_WorstCase     1
#define ATOM_Vega10_VoltageMode_Static             2
```

| 值 | 含义 |
|---|---|
| 0 | 按 AVFS 曲线插值（最省电） |
| 1 | AVFS 最坏情况（保守，电压偏高） |
| 2 | 静态，直接用 VDDC 表值（不走 AVFS） |

**实测 6 份消费卡 + 2 份 MI25，全部一致**：

```
GFX / SOC / UCLK / UVD / VCE = 0
MP0 = 2（管理核用静态电压）
DCEF = 1（显示引擎用最坏情况，保证能点亮）
```

属固件出厂调校，**不建议改动**。

## 实测基准

| 项 | RX Vega 56 | RX Vega 64 | MI25 |
|---|---|---|---|
| VDDC 八档 | 800/900/950/1000/1050/1100/1150/1200 | 同左 | 2017 版同左；**2019 版 800/950/1000/1050/1100/1150/1200/1250** |
| VDDMem | 1250 | **1350** | 1350 |
| VDDCI | 900 | 900 | 900 |
| GFXCLK 最高 | 1590 | **1630** | 1500 |
| MCLK 最高 | 800 | **945** | 945 |
| 功耗墙 | 185 / 220 / 240 / 260（不同厂商） | 260 | 220 |
| OD 核心/显存上限 | 2400 / 1500 | 2400 / 1500 | **0 / 0**（不暴露） |

六份消费卡的 VDDC 表**完全一样**，区别只在 VDDMem、频率和功耗墙。

## 与 Vega20 的对照

| 维度 | Vega 10 | Vega 20 |
|---|---|---|
| 布局 | 头 0x56 + 19 个 USHORT 偏移（子表独立） | 完全扁平，无指针 |
| 表长 | 681 / 960（取决于打包） | 1730（固定） |
| 时钟单位 | **10 kHz**（÷100 → MHz） | **直接 MHz** |
| 电压编码 | 直接 mV | **mV×4（Q2）** |
| 显存电压 | 独立 VDDMem 表（1 档） | 未暴露 |
| VDDCI | 有（1 档） | 无 |
| SoC 电压 | 复用 VDDC 表 | 独立 Min/Max |
| 电压曲线 | 无（离散表 + 每档 avfs 偏移） | 有（OD 曲线 P1/P2/P3） |
| 电压模式枚举 | AVFS插值 / AVFS最坏 / 静态 | AVFS only / min(AVFS,SS) / SS only |
| DPM 档位 | 8 | 16 |

**两代最容易被搞混的两件事**：时钟单位（10 kHz vs MHz）和电压编码（mV vs Q2）。
解析器靠 `FieldDef.scale` 区分，GUI 的换算也统一走 `fdef.scale`，不要写死 `/100`。

## 校验边界（`vbios/gui.py`）

| 类别 | 范围 |
|---|---|
| 绝对电压（mV） | 600 – 1400（实测 800–1350） |
| 电压偏移（avfs/cksv/ulv） | 0 – 300 |
| 频率（MHz） | 0 – 2500（实测最高 1630，OD 上限 2400） |
| 温度（°C） | 0 – 150 |
| 功耗（W）/ 电流（A） | 0 – 1000 |
| 转速（RPM） | 0 – 10000 |
| 电压模式 `vm_*` | 0 – 2 |

越界会被拒绝；`vm_*`、`cksv`、`GfxclkSource` 等枚举/开关字段写入前二次确认。

## 验证

```bash
python main.py tests/vega56_sample.rom --dump
python main.py <mi25.rom> --dump
python tools/smoke_validation.py
```
