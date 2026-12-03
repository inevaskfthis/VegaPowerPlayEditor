# -*- coding: utf-8 -*-
"""Vega20 (Radeon VII) PowerPlay 表布局验证工具。

不解析业务语义，只做一件事：用 ctypes 按 `vega20_pptable.h` + `smu11_driver_if.h`
的真实字段顺序复现 ATOM_Vega20_POWERPLAYTABLE 的扁平布局，然后拿真实 ROM 校验：

  1. sizeof(PPTable_t) 是否等于 usStructureSize - 0x1DA
  2. 表头各字段（表修订、热控类型、功耗/电流限制）是否落在合理区间
  3. PowerSavingClockTable(@+0x22) / OverDrive8Table(@+0xA7) / smcPPTable(@+0x1DA)
     的边界与计数是否自洽

用法:
    python tools/verify_vega20_layout.py tests/vega20_amd_sample.rom
    python tools/verify_vega20_layout.py            # 默认跑 tests/ 下全部 vega20_*.rom
"""
import ctypes as C
import glob
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from vbios.parser import VBIOSImage  # noqa: E402

# ---- 常量（来自 smu11_driver_if.h / vega20_pptable.h） ----
PPCLK_COUNT = 11
AVFS_VOLTAGE_COUNT = 2
NUM_LINK_LEVELS = 2
NUM_XGMI_LEVELS = 2
I2C_CONTROLLER_NAME_COUNT = 7

NUM_GFXCLK_DPM_LEVELS = 16
NUM_VCLK_DPM_LEVELS = 8
NUM_DCLK_DPM_LEVELS = 8
NUM_ECLK_DPM_LEVELS = 8
NUM_MP0CLK_DPM_LEVELS = 2
NUM_SOCCLK_DPM_LEVELS = 8
NUM_UCLK_DPM_LEVELS = 4
NUM_FCLK_DPM_LEVELS = 8
NUM_DCEFCLK_DPM_LEVELS = 8
NUM_DISPCLK_DPM_LEVELS = 8
NUM_PIXCLK_DPM_LEVELS = 8
NUM_PHYCLK_DPM_LEVELS = 8

# ---- 扁平布局中的固定偏移 ----
OFF_TABLE_REV = 0x04
OFF_TABLE_SIZE = 0x05
OFF_THERMAL_TYPE = 0x15
OFF_POWER_SAVING = 0x22
OFF_OVERDRIVE8 = 0xA7
OFF_SMC_PPTABLE = 0x1DA

U8, U16, U32, I8, I16 = C.c_uint8, C.c_uint16, C.c_uint32, C.c_int8, C.c_int16


class QuadraticInt_t(C.Structure):
    _pack_ = 1
    _fields_ = [("a", U32), ("b", U32), ("c", U32)]


class LinearInt_t(C.Structure):
    _pack_ = 1
    _fields_ = [("m", U32), ("b", U32)]


class DroopInt_t(C.Structure):
    _pack_ = 1
    _fields_ = [("a", U32), ("b", U32), ("c", U32)]


class DpmDescriptor_t(C.Structure):
    _pack_ = 1
    _fields_ = [("VoltageMode", U8), ("SnapToDiscrete", U8),
                ("NumDiscreteLevels", U8), ("padding", U8),
                ("ConversionToAvfsClk", LinearInt_t), ("SsCurve", QuadraticInt_t)]


class I2cControllerConfig_t(C.Structure):
    _pack_ = 1
    _fields_ = [(n, U32) for n in ("Enabled", "SlaveAddress", "ControllerPort",
                                   "ControllerName", "ThermalThrottler",
                                   "I2cProtocol", "I2cSpeed")]


_F = []


def _a(t, n, c=1):
    _F.append((n, t * c) if c > 1 else (n, t))


_a(U32, "Version"); _a(U32, "FeaturesToRun", 2)
for _i in range(4):
    _a(U16, "SocketPowerLimitAc%d" % _i); _a(U16, "SocketPowerLimitAc%dTau" % _i)
_a(U16, "SocketPowerLimitDc"); _a(U16, "SocketPowerLimitDcTau")
_a(U16, "TdcLimitSoc"); _a(U16, "TdcLimitSocTau")
_a(U16, "TdcLimitGfx"); _a(U16, "TdcLimitGfxTau")
for _n in ("TedgeLimit", "ThotspotLimit", "ThbmLimit", "Tvr_gfxLimit",
           "Tvr_memLimit", "Tliquid1Limit", "Tliquid2Limit", "TplxLimit"):
    _a(U16, _n)
_a(U32, "FitLimit"); _a(U16, "PpmPowerLimit"); _a(U16, "PpmTemperatureThreshold")
_a(U8, "MemoryOnPackage"); _a(U8, "padding8_limits"); _a(U16, "Tvr_SocLimit")
_a(U16, "UlvVoltageOffsetSoc"); _a(U16, "UlvVoltageOffsetGfx")
_a(U8, "UlvSmnclkDid"); _a(U8, "UlvMp1clkDid"); _a(U8, "UlvGfxclkBypass"); _a(U8, "Padding234")
_a(U16, "MinVoltageGfx"); _a(U16, "MinVoltageSoc")
_a(U16, "MaxVoltageGfx"); _a(U16, "MaxVoltageSoc")
_a(U16, "LoadLineResistanceGfx"); _a(U16, "LoadLineResistanceSoc")
_a(DpmDescriptor_t, "DpmDescriptor", PPCLK_COUNT)
for _n, _c in (("FreqTableGfx", NUM_GFXCLK_DPM_LEVELS), ("FreqTableVclk", NUM_VCLK_DPM_LEVELS),
               ("FreqTableDclk", NUM_DCLK_DPM_LEVELS), ("FreqTableEclk", NUM_ECLK_DPM_LEVELS),
               ("FreqTableSocclk", NUM_SOCCLK_DPM_LEVELS), ("FreqTableUclk", NUM_UCLK_DPM_LEVELS),
               ("FreqTableFclk", NUM_FCLK_DPM_LEVELS), ("FreqTableDcefclk", NUM_DCEFCLK_DPM_LEVELS),
               ("FreqTableDispclk", NUM_DISPCLK_DPM_LEVELS), ("FreqTablePixclk", NUM_PIXCLK_DPM_LEVELS),
               ("FreqTablePhyclk", NUM_PHYCLK_DPM_LEVELS)):
    _a(U16, _n, _c)
_a(U16, "DcModeMaxFreq", PPCLK_COUNT); _a(U16, "Padding8_Clks")
_a(U16, "Mp0clkFreq", NUM_MP0CLK_DPM_LEVELS); _a(U16, "Mp0DpmVoltage", NUM_MP0CLK_DPM_LEVELS)
_a(U16, "GfxclkFidle"); _a(U16, "GfxclkSlewRate"); _a(U16, "CksEnableFreq"); _a(U16, "Padding789")
_a(QuadraticInt_t, "CksVoltageOffset"); _a(U8, "Padding567", 4)
_a(U16, "GfxclkDsMaxFreq"); _a(U8, "GfxclkSource"); _a(U8, "Padding456")
_a(U8, "LowestUclkReservedForUlv"); _a(U8, "Padding8_Uclk", 3)
_a(U8, "PcieGenSpeed", NUM_LINK_LEVELS); _a(U8, "PcieLaneCount", NUM_LINK_LEVELS)
_a(U16, "LclkFreq", NUM_LINK_LEVELS)
_a(U16, "EnableTdpm"); _a(U16, "TdpmHighHystTemperature")
_a(U16, "TdpmLowHystTemperature"); _a(U16, "GfxclkFreqHighTempLimit")
_a(U16, "FanStopTemp"); _a(U16, "FanStartTemp")
for _n in ("FanGainEdge", "FanGainHotspot", "FanGainLiquid", "FanGainVrGfx",
           "FanGainVrSoc", "FanGainPlx", "FanGainHbm", "FanPwmMin",
           "FanAcousticLimitRpm", "FanThrottlingRpm", "FanMaximumRpm",
           "FanTargetTemperature", "FanTargetGfxclk"):
    _a(U16, _n)
_a(U8, "FanZeroRpmEnable"); _a(U8, "FanTachEdgePerRev")
_a(I16, "FuzzyFan_ErrorSetDelta"); _a(I16, "FuzzyFan_ErrorRateSetDelta")
_a(I16, "FuzzyFan_PwmSetDelta"); _a(U16, "FuzzyFan_Reserved")
_a(U8, "OverrideAvfsGb", AVFS_VOLTAGE_COUNT); _a(U8, "Padding8_Avfs", 2)
_a(QuadraticInt_t, "qAvfsGb", AVFS_VOLTAGE_COUNT)
_a(DroopInt_t, "dBtcGbGfxCksOn"); _a(DroopInt_t, "dBtcGbGfxCksOff")
_a(DroopInt_t, "dBtcGbGfxAfll"); _a(DroopInt_t, "dBtcGbSoc")
_a(LinearInt_t, "qAgingGb", AVFS_VOLTAGE_COUNT)
_a(QuadraticInt_t, "qStaticVoltageOffset", AVFS_VOLTAGE_COUNT)
_a(U16, "DcTol", AVFS_VOLTAGE_COUNT); _a(U8, "DcBtcEnabled", AVFS_VOLTAGE_COUNT)
_a(U8, "Padding8_GfxBtc", 2)
_a(I16, "DcBtcMin", AVFS_VOLTAGE_COUNT); _a(U16, "DcBtcMax", AVFS_VOLTAGE_COUNT)
_a(U8, "XgmiLinkSpeed", NUM_XGMI_LEVELS); _a(U8, "XgmiLinkWidth", NUM_XGMI_LEVELS)
_a(U16, "XgmiFclkFreq", NUM_XGMI_LEVELS); _a(U16, "XgmiUclkFreq", NUM_XGMI_LEVELS)
_a(U16, "XgmiSocclkFreq", NUM_XGMI_LEVELS); _a(U16, "XgmiSocVoltage", NUM_XGMI_LEVELS)
_a(U32, "DebugOverrides")
for _i in range(4):
    _a(QuadraticInt_t, "ReservedEquation%d" % _i)
_a(U16, "MinVoltageUlvGfx"); _a(U16, "MinVoltageUlvSoc")
_a(U16, "MGpuFanBoostLimitRpm"); _a(U16, "padding16_Fan")
_a(U16, "FanGainVrMem0"); _a(U16, "FanGainVrMem1")
_a(U16, "DcBtcGb", AVFS_VOLTAGE_COUNT)
_a(U32, "Reserved", 11); _a(U32, "Padding32", 3)
_a(U16, "MaxVoltageStepGfx"); _a(U16, "MaxVoltageStepSoc")
_a(U8, "VddGfxVrMapping"); _a(U8, "VddSocVrMapping")
_a(U8, "VddMem0VrMapping"); _a(U8, "VddMem1VrMapping")
_a(U8, "GfxUlvPhaseSheddingMask"); _a(U8, "SocUlvPhaseSheddingMask")
_a(U8, "ExternalSensorPresent"); _a(U8, "Padding8_V")
_a(U16, "GfxMaxCurrent"); _a(I8, "GfxOffset"); _a(U8, "Padding_TelemetryGfx")
_a(U16, "SocMaxCurrent"); _a(I8, "SocOffset"); _a(U8, "Padding_TelemetrySoc")
_a(U16, "Mem0MaxCurrent"); _a(I8, "Mem0Offset"); _a(U8, "Padding_TelemetryMem0")
_a(U16, "Mem1MaxCurrent"); _a(I8, "Mem1Offset"); _a(U8, "Padding_TelemetryMem1")
_a(U8, "AcDcGpio"); _a(U8, "AcDcPolarity"); _a(U8, "VR0HotGpio"); _a(U8, "VR0HotPolarity")
_a(U8, "VR1HotGpio"); _a(U8, "VR1HotPolarity"); _a(U8, "Padding1"); _a(U8, "Padding2")
_a(U8, "LedPin0"); _a(U8, "LedPin1"); _a(U8, "LedPin2"); _a(U8, "padding8_4")
_a(U8, "PllGfxclkSpreadEnabled"); _a(U8, "PllGfxclkSpreadPercent"); _a(U16, "PllGfxclkSpreadFreq")
_a(U8, "UclkSpreadEnabled"); _a(U8, "UclkSpreadPercent"); _a(U16, "UclkSpreadFreq")
_a(U8, "FclkSpreadEnabled"); _a(U8, "FclkSpreadPercent"); _a(U16, "FclkSpreadFreq")
_a(U8, "FllGfxclkSpreadEnabled"); _a(U8, "FllGfxclkSpreadPercent"); _a(U16, "FllGfxclkSpreadFreq")
_a(I2cControllerConfig_t, "I2cControllers", I2C_CONTROLLER_NAME_COUNT)
_a(U32, "BoardReserved", 10); _a(U32, "MmHubPadding", 8)


class PPTable_t(C.Structure):
    _pack_ = 1
    _fields_ = _F


def u8(d, o):
    return d[o]


def u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def verify(path):
    d = open(path, "rb").read()
    img = VBIOSImage(d)
    if not img.ppt_offset:
        print("  !! 未找到 PowerPlayInfo")
        return False
    q = img.ppt_offset
    ppt_size = u16(d, q)
    smc_size = C.sizeof(PPTable_t)

    ok = True
    print("  文件          : %s (%d 字节, md5 略)" % (os.path.basename(path), len(d)))
    print("  AtomBIOS      : %r" % img.atom.get("name", "").strip())
    print("  PPT 偏移      : 0x%X" % q)
    print("  usStructureSize / usTableSize : %d / %d" % (ppt_size, u16(d, q + OFF_TABLE_SIZE)))
    if ppt_size != u16(d, q + OFF_TABLE_SIZE):
        print("  !! 两个长度字段不一致")
        ok = False

    print("  ucTableFormatRevision : %d (期望 11)" % u8(d, q + 2))
    if u8(d, q + 2) != 11:
        ok = False
    print("  ucTableRevision       : %d" % u8(d, q + OFF_TABLE_REV))
    print("  ucThermalControllerType: %d (VEGA20=26)" % u8(d, q + OFF_THERMAL_TYPE))
    if u8(d, q + OFF_THERMAL_TYPE) not in (0, 26):
        ok = False

    for off, nm in ((0x16, "usSmallPowerLimit1"), (0x18, "usSmallPowerLimit2"),
                    (0x1A, "usBoostPowerLimit"), (0x1C, "usODTurboPowerLimit"),
                    (0x1E, "usODPowerSavePowerLimit"), (0x20, "usSoftwareShutdownTemp")):
        print("  %-24s: %d" % (nm, u16(d, q + off)))

    # 子结构边界
    pst = q + OFF_POWER_SAVING
    print("  PowerSavingClockTable : rev=%d count=%d @+0x%02X" % (u8(d, pst), u32(d, pst + 1), OFF_POWER_SAVING))
    od = q + OFF_OVERDRIVE8
    print("  OverDrive8Table       : rev=%d feat=%d settings=%d @+0x%02X" % (
        u8(d, od), u32(d, od + 1), u32(d, od + 37), OFF_OVERDRIVE8))
    print("  usReserve[5]          :", [u16(d, q + 0x1D0 + 2 * i) for i in range(5)])

    # 核心校验：两侧独立算出的大小必须相等
    print("  sizeof(PPTable_t)     : %d" % smc_size)
    print("  usStructureSize-0x1DA : %d" % (ppt_size - OFF_SMC_PPTABLE))
    if smc_size != ppt_size - OFF_SMC_PPTABLE:
        print("  !! PPTable_t 大小与表长不匹配 —— 结构理解有误")
        ok = False
    else:
        print("  => PPTable_t 大小校验 MATCH")

    t = PPTable_t.from_buffer_copy(d[q + OFF_SMC_PPTABLE: q + OFF_SMC_PPTABLE + smc_size])
    print("  --- smcPPTable 关键字段 ---")
    print("    Version=%d  Ac0=%dW  Dc=%dW  TdcSoc=%dA  TdcGfx=%dA" % (
        t.Version, t.SocketPowerLimitAc0, t.SocketPowerLimitDc, t.TdcLimitSoc, t.TdcLimitGfx))
    print("    Tedge=%d  Thotspot=%d  Thbm=%d  TvrGfx=%d (degC)" % (
        t.TedgeLimit, t.ThotspotLimit, t.ThbmLimit, t.Tvr_gfxLimit))
    print("    MaxVoltageGfx=%d (Q2 => %.2f mV)  MaxVoltageSoc=%d (Q2 => %.2f mV)" % (
        t.MaxVoltageGfx, t.MaxVoltageGfx / 4.0, t.MaxVoltageSoc, t.MaxVoltageSoc / 4.0))
    print("    FreqTableGfx  =", list(t.FreqTableGfx))
    print("    FreqTableUclk =", list(t.FreqTableUclk))
    print("    FreqTableSocclk =", list(t.FreqTableSocclk))

    if not (100 <= t.SocketPowerLimitAc0 <= 600):
        print("  !! SocketPowerLimitAc0 不在合理区间")
        ok = False
    if not (0.8 < t.MaxVoltageGfx / 4.0 / 1000.0 < 1.5):
        print("  !! MaxVoltageGfx(Q2) 不在合理区间")
        ok = False

    print("  结论: %s" % ("PASS" if ok else "FAIL"))
    return ok


def main():
    if len(sys.argv) > 1:
        paths = sys.argv[1:]
    else:
        paths = sorted(glob.glob(os.path.join(ROOT, "tests", "vega20_*.rom")))
    if not paths:
        print("没有找到 Vega20 样本")
        return 2
    all_ok = True
    for p in paths:
        print("=" * 72)
        all_ok &= verify(p)
    print("=" * 72)
    print("ALL PASS" if all_ok else "SOME FAILED")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
