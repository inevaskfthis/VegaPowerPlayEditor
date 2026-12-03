# Vega 20 (Radeon VII) PowerPlay 表布局

本文是从内核头文件 + 两份真实 Radeon VII 固件逐字节核实出来的布局参考，用于实现 Vega20 解析器。
所有偏移均已用 `tools/verify_vega20_layout.py` 复现验证。

## 数据来源

| 项目 | 内容 |
|---|---|
| 结构定义 | `docs/vega20_pptable.h`（`ATOM_Vega20_POWERPLAYTABLE`） |
| SMU 表定义 | `docs/smu11_driver_if.h`（`PPTable_t`，`#pragma pack(push,1)`） |
| 验证样本 | `tests/vega20_amd_sample.rom` / `tests/vega20_sapphire_sample.rom` |
| 样本大小 | 524288 字节（0x80000），PCIR 后有 UEFI GOP 第二镜像 |
| AtomBIOS 名 | `Vega20 A1 XT MOONSHOT D36002 16GB 1000m` |
| **PowerPlayInfo** | **0xCEF4**（两份样本一致） |
| 表总长 | **1730 字节（0x6C2）** |

两份样本的 PPT 区间逐字节完全相同，差异只在 0x20000 之后的填充区（FF vs 00）。

## 顶层：扁平结构，没有子表指针

与 Vega10 最大的区别：**不存在 0x30–0x54 那 19 个 `USHORT` 子表偏移**。
所有内容按顺序内嵌，最后接 `PPTable_t smcPPTable`。

| 偏移 | 长度 | 字段 |
|---:|---:|---|
| 0x000 | 4 | `sHeader`（`usStructureSize` / `ucTableFormatRevision` / `ucTableContentRevision`） |
| 0x004 | 1 | `ucTableRevision` |
| 0x005 | 2 | `usTableSize` |
| 0x007 | 4 | `ulGoldenPPID` |
| 0x00B | 4 | `ulGoldenRevision` |
| 0x00F | 2 | `usFormatID` |
| 0x011 | 4 | `ulPlatformCaps` |
| 0x015 | 1 | `ucThermalControllerType` |
| 0x016 | 2 | `usSmallPowerLimit1` |
| 0x018 | 2 | `usSmallPowerLimit2` |
| 0x01A | 2 | `usBoostPowerLimit` |
| 0x01C | 2 | `usODTurboPowerLimit` |
| 0x01E | 2 | `usODPowerSavePowerLimit` |
| 0x020 | 2 | `usSoftwareShutdownTemp` |
| **0x022** | **133** | `PowerSavingClockTable` |
| **0x0A7** | **297** | `OverDrive8Table` |
| 0x1D0 | 10 | `usReserve[5]` |
| **0x1DA** | **1256** | `PPTable_t smcPPTable` |
| 0x6C2 | — | 表尾（= 1730） |

> 0x1DA 与 overclock.net 上 Vento041 在 2019 年给出的实测值一致，本次由结构体大小独立复算确认。

### 关键字段实测值（两份样本相同）

| 字段 | 值 |
|---|---|
| `sHeader.usStructureSize` | 1730 |
| `ucTableFormatRevision` | **11** = `ATOM_Vega20_TABLE_REVISION_VEGA20` |
| `ucTableContentRevision` | 0 |
| `ucTableRevision` | **2**（注意：不是 11） |
| `usTableSize` | 1730 |
| `ulGoldenPPID` | 0x834 |
| `ulGoldenRevision` | 0x35A4 |
| `usFormatID` | 0x7C |
| `ulPlatformCaps` | 0x9（POWERPLAY 0x1 \| BACO 0x8） |
| `ucThermalControllerType` | **26** = `ATOM_VEGA20_PP_THERMALCONTROLLER_VEGA20` |
| `usSmallPowerLimit1/2` | 250 / 250 W |
| `usBoostPowerLimit` | 250 W |
| `usODTurboPowerLimit` | 0 |
| `usODPowerSavePowerLimit` | 0 |
| `usSoftwareShutdownTemp` | 118 °C |

> ⚠️ 易错点：`ATOM_Vega20_TABLE_REVISION_VEGA20 = 11` 对应的是 **`ucTableFormatRevision`（+0x02）**，
> 不是 `ucTableRevision`（+0x04，实测为 2）。

## PowerSavingClockTable @ +0x22（133 字节）

| 相对偏移 | 长度 | 字段 |
|---:|---:|---|
| 0x00 | 1 | `ucTableRevision`（实测 1） |
| 0x01 | 4 | `PowerSavingClockCount`（实测 **11**） |
| 0x05 | 64 | `PowerSavingClockMax[16]`（ULONG × 16，MHz） |
| 0x45 | 64 | `PowerSavingClockMin[16]`（ULONG × 16，MHz） |

索引顺序 = `ATOM_VEGA20_PPCLOCK_ID`：
`0 GFXCLK / 1 VCLK / 2 DCLK / 3 ECLK / 4 SOCCLK / 5 UCLK / 6 FCLK / 7 DCEFCLK / 8 DISPCLK / 9 PIXCLK / 10 PHYCLK`

实测：

```
Max[0..10] = 1801, 1134, 972, 972, 972, 1000, 1225, 1134, 1134, 1076, 810
Min[0..10] =  700,  358, 310, 310, 310,  350,  550,  358,  358,  147, 270
```

（GFXCLK 上限 1801 MHz、UCLK 上限 1000 MHz，与 Radeon VII 规格吻合。）

## OverDrive8Table @ +0xA7（297 字节）

| 相对偏移 | 长度 | 字段 |
|---:|---:|---|
| 0x00 | 1 | `ucODTableRevision`（实测 1） |
| 0x01 | 4 | `ODFeatureCount`（实测 **14**） |
| 0x05 | 32 | `ODFeatureCapabilities[32]` |
| 0x25 | 4 | `ODSettingCount`（实测 **29**） |
| 0x29 | 128 | `ODSettingsMax[32]`（ULONG） |
| 0xA9 | 128 | `ODSettingsMin[32]`（ULONG） |

`ODFeatureCapabilities` 实测：`1,1,1,1,1,1,1,1,1,0,1,1,1,1,0,0,...`
索引含义见 `ATOM_VEGA20_ODFEATURE_ID`（0=GFXCLK Limits, 1=GFXCLK Curve, 2=UCLK Max,
3=Power Limit, 4=Fan Acoustic, 5=Fan Min, 6=Fan Target Temp, 7=System Temp,
8=Memory Timing Tune, 9=Fan Zero RPM, …）。**索引 9 = 0，即 Radeon VII 不支持零转速风扇**。

`ODSettings` 前 14 项实测（索引见 `ATOM_VEGA20_ODSETTING_ID`）：

```
Max[0..13] = 2200, 2200, 2200, 1218, 2200, 1218, 2200, 1218, 1200, 20, 3850, 3850, 95, 110
Min[0..13] =  808,  808,  808,  738,  808,  738,  808,  738,  350, 20,  450,  450, 25,  50
```

第 3/5/7 项是 **VDDGFX 曲线 P1/P2/P3 的电压偏移上限（mV）**——这正是 Vega20 的 SPPT
能直接设电压、而 Vega10 不能的原因。

## PPTable_t smcPPTable @ +0x1DA（1256 字节）

`#pragma pack(push,1)`，首字段为 `uint32_t Version`（实测 **3**）。

关键字段相对偏移（绝对地址 = 0xCEF4 + 0x1DA + 本表偏移 = **0xD0CE + 本表偏移**）：

| 相对偏移 | 字段 |
|---:|---|
| +0x0000 | `Version` |
| +0x000C | `SocketPowerLimitAc0` |
| +0x0024 | `TdcLimitGfx` |
| +0x0058 | `DpmDescriptor[11]`（每项 24 字节） |
| +0x0160 | `FreqTableGfx[16]` |
| +0x01C0 | `FreqTableUclk[4]` |
| +0x0280 | `FanMaximumRpm` |
| +0x04A0 | `BoardReserved[10]` |
| +0x04C8 | `MmHubPadding[8]` |

实测关键值：

| 字段 | 原始值 | 含义 |
|---|---:|---|
| `Version` | 3 | PPTable 结构版本 |
| `FeaturesToRun[0]` | 0x39F4EFFF | SMU 特性位图 |
| `FeaturesToRun[1]` | 0x00000000 | |
| `SocketPowerLimitAc0` | 250 | W |
| `SocketPowerLimitDc` | 250 | W |
| `TdcLimitSoc` | 50 | A |
| `TdcLimitGfx` | 330 | A |
| `TedgeLimit` | 100 | °C |
| `ThotspotLimit` | 110 | °C |
| `ThbmLimit` | 94 | °C |
| `Tvr_gfxLimit` | 115 | °C |
| `MaxVoltageGfx` | 4875 | **mV×4（Q2）→ 1218.75 mV** |
| `MaxVoltageSoc` | 4675 | Q2 → 1168.75 mV |
| `FanMaximumRpm` | 3850 | RPM |
| `FanTargetTemperature` | 95 | °C |
| `FanStopTemp` / `FanStartTemp` | 0 / 0 | 未启用 |

频率表（MHz，未用槽位为 0）：

```
FreqTableGfx    [16] = 700, 808, 1134, 1372, 1546, 1683, 1749, 1773, 1801, 0×7
FreqTableUclk   [ 4] = 350, 800, 1000, 1000
FreqTableSocclk [ 8] = 310, 524, 567, 619, 680, 756, 850, 972
FreqTableVclk   [ 8] = 358, 486, 619, 756, 850, 972, 1134, 1134
```

> `SocketPowerLimitAc0=250` / `TdcLimitGfx=330` / `TdcLimitSoc=50` 三个值与 overclock.net
> 上 Vento041 的 Radeon VII 实测记录完全一致，可作独立交叉验证。

## 单位约定

| 类型 | 编码 |
|---|---|
| 频率（PPTable_t 内 `FreqTable*`） | 直接 MHz（`uint16`），未用槽位填 0 |
| 频率（`PowerSavingClock*`） | 直接 MHz（`uint32`） |
| 电压（`MinVoltage*` / `MaxVoltage*` / `DcTol` 等） | **mV × 4（Q2 定点）** |
| 温度 | °C |
| 功耗 | W |
| 电流 | A |
| `Tau` 类字段 | 毫秒级时间常数 |

⚠️ Vega10 的时钟是 **10 kHz 单位、需除以 100**；Vega20 的 `FreqTable*` 是 **直接 MHz**。
不要沿用 Vega10 的 `scale=100`。

## 与 Vega10 的差异对照

| 维度 | Vega10 | Vega20 |
|---|---|---|
| 布局 | 头部 0x5C + 19 个 `USHORT` 子表偏移 | 完全扁平，无指针 |
| PPT 头长度 | 0x5C（92 B） | 0x22（34 B）到第一个内嵌结构 |
| 表总长（样本） | 960 B | 1730 B |
| 主要 DPM 档位 | GFXCLK 8 档（rev0/rev1 记录 9/13 B） | GFXCLK 16 槽、UCLK 4 档 |
| 时钟单位 | 10 kHz（`÷100` → MHz） | MHz |
| 电压可调 | SPPT 不支持 | **支持**（`VDDGFXCURVEVOLTAGEOFFSET_P1/P2/P3`） |
| 最大 OD 核心频率 | PPT 头 `max_od_eng` | `OverDrive8Table.ODSettingsMax[GFXCLKFMAX]` |
| 功耗墙 | PowerTune 子表 `socket_pwr` | `PPTable_t.SocketPowerLimitAc0/Dc` |
| 风扇零转 | 有独立风扇表 | `ODFeatureCapabilities[9]`（Radeon VII = 0，不支持） |

## 复现验证

```bash
python tools/verify_vega20_layout.py
# 或指定样本
python tools/verify_vega20_layout.py tests/vega20_amd_sample.rom
```

工具会断言：

1. `sizeof(PPTable_t) == usStructureSize - 0x1DA`（1256 == 1256）
2. `ucTableFormatRevision == 11`
3. `ucThermalControllerType ∈ {0, 26}`
4. `SocketPowerLimitAc0` 在 100–600 W
5. `MaxVoltageGfx / 4` 在 0.8–1.5 V

当前结果：两份样本均 **PASS**。

## 尚未核实

- `PPTable_t` 中 `I2cControllers[7]` 之后到表尾的字段未逐项对照（大小已由 1256 的总长间接约束）。
- 只验证了 `ucTableRevision = 2` / `Version = 3` 这一种组合；其他 BIOS 版本（如 2019-01 的
  `016.004.000.030.011639`）是否同构，需要再下样本对比。
- Vega20 的 SPPT 实际生效范围（哪些字段驱动会采纳）尚未在真机验证——本机没有 Radeon VII。
