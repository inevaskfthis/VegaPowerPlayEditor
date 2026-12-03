# -*- coding: utf-8 -*-
"""Vega20(Radeon VII / MI50)的 PowerPlay 表解析。

布局依据内核 `vega20_pptable.h` + `smu11_driver_if.h`，并已对三份真实固件
逐字节验证（Radeon VII ×2、MI50 32GB ×1）：

    +0x000  34 B   主表头 + 功率字段
    +0x022  133 B  PowerSavingClockTable（rev + count + Max[16] + Min[16]）
    +0x0A7  297 B  OverDrive8Table（rev + featCount + caps[32] + setCount + Max[32] + Min[32]）
    +0x1D0  10 B   usReserve[5]
    +0x1DA  1256 B PPTable_t smcPPTable
    +0x6C2        表尾（= 1730）

与 Vega10 的关键差异：
- **扁平布局**，没有 0x30~0x54 那 19 个 USHORT 子表偏移指针
- 时钟表 `FreqTable*` 直接是 MHz，不是 10 kHz（不能沿用 Vega10 的 scale=100）
- 电压是 mV×4（Q2），显示时除以 4
- MI50 的 OverDrive8Table 全 0（服务器卡不暴露调优），但 PPTable_t 照常可改
"""
import ctypes as C
import struct
from collections import OrderedDict

from .fields import FieldDef, FMT_SIZE, read
from . import tabs as T

# ---------------------------------------------------------------- 常量
PPCLK_NAMES = ["GFXCLK", "VCLK", "DCLK", "ECLK", "SOCCLK",
               "UCLK", "FCLK", "DCEFCLK", "DISPCLK", "PIXCLK", "PHYCLK"]
PPCLK_COUNT = 11

OD_FEATURE_NAMES = [
    "GFXCLK 上下限", "GFXCLK 曲线", "UCLK 上限", "功耗上限",
    "风扇声学上限", "风扇最低转速", "风扇目标温度", "系统最高温度",
    "显存时序调优", "风扇零转速",
]

OD_SETTING_NAMES = [
    "GFXCLK 上限", "GFXCLK 下限",
    "VDDGFX 曲线 P1 频率", "VDDGFX 曲线 P1 电压偏移",
    "VDDGFX 曲线 P2 频率", "VDDGFX 曲线 P2 电压偏移",
    "VDDGFX 曲线 P3 频率", "VDDGFX 曲线 P3 电压偏移",
    "UCLK 上限", "功耗百分比",
    "风扇最低 RPM", "风扇声学 RPM", "风扇目标温度", "运行温度上限",
]

OFF_POWER_SAVING = 0x022
OFF_OVERDRIVE8 = 0x0A7
OFF_RESERVE = 0x1D0
OFF_SMC_PPTABLE = 0x1DA

U8, U16, U32, I8, I16 = C.c_uint8, C.c_uint16, C.c_uint32, C.c_int8, C.c_int16


# ---------------------------------------------------------------- 子结构
class QuadraticInt(C.Structure):
    _pack_ = 1
    _fields_ = [("a", U32), ("b", U32), ("c", U32)]


class LinearInt(C.Structure):
    _pack_ = 1
    _fields_ = [("m", U32), ("b", U32)]


class DroopInt(C.Structure):
    _pack_ = 1
    _fields_ = [("a", U32), ("b", U32), ("c", U32)]


class DpmDescriptor(C.Structure):
    _pack_ = 1
    _fields_ = [("VoltageMode", U8), ("SnapToDiscrete", U8),
                ("NumDiscreteLevels", U8), ("padding", U8),
                ("ConversionToAvfsClk", LinearInt), ("SsCurve", QuadraticInt)]


class I2cControllerConfig(C.Structure):
    _pack_ = 1
    _fields_ = [(n, U32) for n in ("Enabled", "SlaveAddress", "ControllerPort",
                                   "ControllerName", "ThermalThrottler",
                                   "I2cProtocol", "I2cSpeed")]


# ---------------------------------------------------------------- PPTable_t
# 字段顺序严格照 smu11_driver_if.h，pack(1)。不要改顺序。
_PPF = []


def _p(t, n, c=1):
    _PPF.append((n, t * c) if c > 1 else (n, t))


_p(U32, "Version"); _p(U32, "FeaturesToRun", 2)
for _i in range(4):
    _p(U16, "SocketPowerLimitAc%d" % _i); _p(U16, "SocketPowerLimitAc%dTau" % _i)
_p(U16, "SocketPowerLimitDc"); _p(U16, "SocketPowerLimitDcTau")
_p(U16, "TdcLimitSoc"); _p(U16, "TdcLimitSocTau")
_p(U16, "TdcLimitGfx"); _p(U16, "TdcLimitGfxTau")
for _n in ("TedgeLimit", "ThotspotLimit", "ThbmLimit", "Tvr_gfxLimit",
           "Tvr_memLimit", "Tliquid1Limit", "Tliquid2Limit", "TplxLimit"):
    _p(U16, _n)
_p(U32, "FitLimit"); _p(U16, "PpmPowerLimit"); _p(U16, "PpmTemperatureThreshold")
_p(U8, "MemoryOnPackage"); _p(U8, "padding8_limits"); _p(U16, "Tvr_SocLimit")
_p(U16, "UlvVoltageOffsetSoc"); _p(U16, "UlvVoltageOffsetGfx")
_p(U8, "UlvSmnclkDid"); _p(U8, "UlvMp1clkDid")
_p(U8, "UlvGfxclkBypass"); _p(U8, "Padding234")
_p(U16, "MinVoltageGfx"); _p(U16, "MinVoltageSoc")
_p(U16, "MaxVoltageGfx"); _p(U16, "MaxVoltageSoc")
_p(U16, "LoadLineResistanceGfx"); _p(U16, "LoadLineResistanceSoc")
_p(DpmDescriptor, "DpmDescriptor", PPCLK_COUNT)
for _n, _c in (("FreqTableGfx", 16), ("FreqTableVclk", 8), ("FreqTableDclk", 8),
               ("FreqTableEclk", 8), ("FreqTableSocclk", 8), ("FreqTableUclk", 4),
               ("FreqTableFclk", 8), ("FreqTableDcefclk", 8), ("FreqTableDispclk", 8),
               ("FreqTablePixclk", 8), ("FreqTablePhyclk", 8)):
    _p(U16, _n, _c)
_p(U16, "DcModeMaxFreq", PPCLK_COUNT); _p(U16, "Padding8_Clks")
_p(U16, "Mp0clkFreq", 2); _p(U16, "Mp0DpmVoltage", 2)
_p(U16, "GfxclkFidle"); _p(U16, "GfxclkSlewRate"); _p(U16, "CksEnableFreq"); _p(U16, "Padding789")
_p(QuadraticInt, "CksVoltageOffset"); _p(U8, "Padding567", 4)
_p(U16, "GfxclkDsMaxFreq"); _p(U8, "GfxclkSource"); _p(U8, "Padding456")
_p(U8, "LowestUclkReservedForUlv"); _p(U8, "Padding8_Uclk", 3)
_p(U8, "PcieGenSpeed", 2); _p(U8, "PcieLaneCount", 2); _p(U16, "LclkFreq", 2)
_p(U16, "EnableTdpm"); _p(U16, "TdpmHighHystTemperature")
_p(U16, "TdpmLowHystTemperature"); _p(U16, "GfxclkFreqHighTempLimit")
_p(U16, "FanStopTemp"); _p(U16, "FanStartTemp")
for _n in ("FanGainEdge", "FanGainHotspot", "FanGainLiquid", "FanGainVrGfx",
           "FanGainVrSoc", "FanGainPlx", "FanGainHbm", "FanPwmMin",
           "FanAcousticLimitRpm", "FanThrottlingRpm", "FanMaximumRpm",
           "FanTargetTemperature", "FanTargetGfxclk"):
    _p(U16, _n)
_p(U8, "FanZeroRpmEnable"); _p(U8, "FanTachEdgePerRev")
_p(I16, "FuzzyFan_ErrorSetDelta"); _p(I16, "FuzzyFan_ErrorRateSetDelta")
_p(I16, "FuzzyFan_PwmSetDelta"); _p(U16, "FuzzyFan_Reserved")
_p(U8, "OverrideAvfsGb", 2); _p(U8, "Padding8_Avfs", 2)
_p(QuadraticInt, "qAvfsGb", 2)
_p(DroopInt, "dBtcGbGfxCksOn"); _p(DroopInt, "dBtcGbGfxCksOff")
_p(DroopInt, "dBtcGbGfxAfll"); _p(DroopInt, "dBtcGbSoc")
_p(LinearInt, "qAgingGb", 2); _p(QuadraticInt, "qStaticVoltageOffset", 2)
_p(U16, "DcTol", 2); _p(U8, "DcBtcEnabled", 2); _p(U8, "Padding8_GfxBtc", 2)
_p(I16, "DcBtcMin", 2); _p(U16, "DcBtcMax", 2)
_p(U8, "XgmiLinkSpeed", 2); _p(U8, "XgmiLinkWidth", 2)
_p(U16, "XgmiFclkFreq", 2); _p(U16, "XgmiUclkFreq", 2)
_p(U16, "XgmiSocclkFreq", 2); _p(U16, "XgmiSocVoltage", 2)
_p(U32, "DebugOverrides")
for _i in range(4):
    _p(QuadraticInt, "ReservedEquation%d" % _i)
_p(U16, "MinVoltageUlvGfx"); _p(U16, "MinVoltageUlvSoc")
_p(U16, "MGpuFanBoostLimitRpm"); _p(U16, "padding16_Fan")
_p(U16, "FanGainVrMem0"); _p(U16, "FanGainVrMem1"); _p(U16, "DcBtcGb", 2)
_p(U32, "Reserved", 11); _p(U32, "Padding32", 3)
_p(U16, "MaxVoltageStepGfx"); _p(U16, "MaxVoltageStepSoc")
_p(U8, "VddGfxVrMapping"); _p(U8, "VddSocVrMapping")
_p(U8, "VddMem0VrMapping"); _p(U8, "VddMem1VrMapping")
_p(U8, "GfxUlvPhaseSheddingMask"); _p(U8, "SocUlvPhaseSheddingMask")
_p(U8, "ExternalSensorPresent"); _p(U8, "Padding8_V")
_p(U16, "GfxMaxCurrent"); _p(I8, "GfxOffset"); _p(U8, "Padding_TelemetryGfx")
_p(U16, "SocMaxCurrent"); _p(I8, "SocOffset"); _p(U8, "Padding_TelemetrySoc")
_p(U16, "Mem0MaxCurrent"); _p(I8, "Mem0Offset"); _p(U8, "Padding_TelemetryMem0")
_p(U16, "Mem1MaxCurrent"); _p(I8, "Mem1Offset"); _p(U8, "Padding_TelemetryMem1")
_p(U8, "AcDcGpio"); _p(U8, "AcDcPolarity"); _p(U8, "VR0HotGpio"); _p(U8, "VR0HotPolarity")
_p(U8, "VR1HotGpio"); _p(U8, "VR1HotPolarity"); _p(U8, "Padding1"); _p(U8, "Padding2")
_p(U8, "LedPin0"); _p(U8, "LedPin1"); _p(U8, "LedPin2"); _p(U8, "padding8_4")
_p(U8, "PllGfxclkSpreadEnabled"); _p(U8, "PllGfxclkSpreadPercent"); _p(U16, "PllGfxclkSpreadFreq")
_p(U8, "UclkSpreadEnabled"); _p(U8, "UclkSpreadPercent"); _p(U16, "UclkSpreadFreq")
_p(U8, "FclkSpreadEnabled"); _p(U8, "FclkSpreadPercent"); _p(U16, "FclkSpreadFreq")
_p(U8, "FllGfxclkSpreadEnabled"); _p(U8, "FllGfxclkSpreadPercent"); _p(U16, "FllGfxclkSpreadFreq")
_p(I2cControllerConfig, "I2cControllers", 7)
_p(U32, "BoardReserved", 10); _p(U32, "MmHubPadding", 8)


class PPTable_t(C.Structure):
    _pack_ = 1
    _fields_ = _PPF


PPTABLE_SIZE = C.sizeof(PPTable_t)          # 1256
assert PPTABLE_SIZE == 1256, PPTABLE_SIZE


# ---------------------------------------------------------------- 字段表
def _off(name):
    """PPTable_t 内某字段的相对偏移（ctypes 算，不手写）。"""
    return getattr(PPTable_t, name).offset


def _smc_fields(spec):
    """spec: [(字段名, 显示名, fmt, unit, scale, note, editable)]"""
    out = []
    for name, label, fmt, unit, scale, note, editable in spec:
        out.append(FieldDef(name, label, _off(name), fmt,
                            scale=scale, unit=unit, note=note, editable=editable))
    return out


# 主表（相对 PPT 基址，已实测）
HEADER_FIELDS = [
    FieldDef("fmt_rev",     "表格式修订",        0x02, "B", editable=False),
    FieldDef("content_rev", "表内容修订",        0x03, "B", editable=False),
    FieldDef("table_rev",   "表修订版本",        0x04, "B", editable=False),
    FieldDef("table_size",  "表大小",            0x05, "H", unit=" B", editable=False),
    FieldDef("golden_ppid", "Golden PP ID",      0x07, "I", editable=False),
    FieldDef("golden_rev",  "Golden 修订",       0x0B, "I", editable=False),
    FieldDef("format_id",   "Format ID",         0x0F, "H", editable=False),
    FieldDef("plat_caps",   "平台特性位",        0x11, "I", editable=False),
    FieldDef("thermal",     "热控类型",          0x15, "B", editable=False,
             note="26 = VEGA20"),
    FieldDef("limit1",      "小功耗限制 1",      0x16, "H", unit=" W"),
    FieldDef("limit2",      "小功耗限制 2",      0x18, "H", unit=" W"),
    FieldDef("boost_limit", "Boost 功耗限制",    0x1A, "H", unit=" W"),
    FieldDef("od_turbo",    "OD Turbo 功耗限制", 0x1C, "H", unit=" W"),
    FieldDef("od_psave",    "OD 节能功耗限制",   0x1E, "H", unit=" W"),
    FieldDef("shutdown_t",  "软件关机温度",      0x20, "H", unit=" °C"),
]

POWER_FIELDS = _smc_fields([
    ("SocketPowerLimitAc0",    "插座功耗上限 AC0",   "H", " W", 1, "整卡功耗墙", True),
    ("SocketPowerLimitAc0Tau", "AC0 时间常数",       "H", " ms", 1, "", True),
    ("SocketPowerLimitAc1",    "插座功耗上限 AC1",   "H", " W", 1, "", True),
    ("SocketPowerLimitAc1Tau", "AC1 时间常数",       "H", " ms", 1, "", True),
    ("SocketPowerLimitAc2",    "插座功耗上限 AC2",   "H", " W", 1, "", True),
    ("SocketPowerLimitAc2Tau", "AC2 时间常数",       "H", " ms", 1, "", True),
    ("SocketPowerLimitAc3",    "插座功耗上限 AC3",   "H", " W", 1, "", True),
    ("SocketPowerLimitAc3Tau", "AC3 时间常数",       "H", " ms", 1, "", True),
    ("SocketPowerLimitDc",     "插座功耗上限 DC",    "H", " W", 1, "直流供电时的功耗墙", True),
    ("SocketPowerLimitDcTau",  "DC 时间常数",        "H", " ms", 1, "", True),
    ("TdcLimitSoc",            "SoC 电流限制",       "H", " A", 1, "别乱调", True),
    ("TdcLimitSocTau",         "SoC 电流时间常数",   "H", " ms", 1, "", True),
    ("TdcLimitGfx",            "GFX 电流限制",       "H", " A", 1, "", True),
    ("TdcLimitGfxTau",         "GFX 电流时间常数",   "H", " ms", 1, "", True),
    ("PpmPowerLimit",          "PPM 功耗上限",       "H", "",  1, "", True),
    ("PpmTemperatureThreshold", "PPM 温度阈值",      "H", " °C", 1, "", True),
])

THERMAL_FIELDS = _smc_fields([
    ("TedgeLimit",    "边缘温度上限",   "H", " °C", 1, "", True),
    ("ThotspotLimit", "热点温度上限",   "H", " °C", 1, "", True),
    ("ThbmLimit",     "HBM 温度上限",   "H", " °C", 1, "", True),
    ("Tvr_gfxLimit",  "GFX 供电温度上限", "H", " °C", 1, "", True),
    ("Tvr_memLimit",  "显存供电温度上限", "H", " °C", 1, "", True),
    ("Tliquid1Limit", "液冷 1 温度上限", "H", " °C", 1, "", True),
    ("Tliquid2Limit", "液冷 2 温度上限", "H", " °C", 1, "", True),
    ("TplxLimit",     "PLX 温度上限",   "H", " °C", 1, "", True),
    ("Tvr_SocLimit",  "SoC 供电温度上限", "H", " °C", 1, "", True),
    ("FitLimit",      "FIT 限制",       "I", "",   1, "", True),
])

VOLT_FIELDS = _smc_fields([
    ("MinVoltageGfx", "核心最低电压", "H", " mV", 4, "原始值为 mV×4(Q2)", True),
    ("MaxVoltageGfx", "核心最高电压", "H", " mV", 4, "原始值为 mV×4(Q2)", True),
    ("MinVoltageSoc", "SoC 最低电压", "H", " mV", 4, "", True),
    ("MaxVoltageSoc", "SoC 最高电压", "H", " mV", 4, "", True),
    ("MaxVoltageStepGfx", "核心电压步进上限", "H", " mV", 4, "", True),
    ("MaxVoltageStepSoc", "SoC 电压步进上限", "H", " mV", 4, "", True),
    ("LoadLineResistanceGfx", "核心负载线电阻", "H", "", 1, "", True),
    ("LoadLineResistanceSoc", "SoC 负载线电阻", "H", "", 1, "", True),
    ("MinVoltageUlvGfx", "ULV 核心最低电压", "H", " mV", 4, "", True),
    ("MinVoltageUlvSoc", "ULV SoC 最低电压", "H", " mV", 4, "", True),
])

FAN_FIELDS = _smc_fields([
    ("FanStopTemp",         "风扇停转温度",   "H", " °C", 1, "", True),
    ("FanStartTemp",        "风扇启动温度",   "H", " °C", 1, "", True),
    ("FanPwmMin",           "风扇最低 PWM",   "H", "",    1, "", True),
    ("FanAcousticLimitRpm", "声学转速上限",   "H", " RPM", 1, "", True),
    ("FanThrottlingRpm",    "强制降频转速",   "H", " RPM", 1, "", True),
    ("FanMaximumRpm",       "风扇最高转速",   "H", " RPM", 1, "", True),
    ("FanTargetTemperature", "风扇目标温度",  "H", " °C", 1, "", True),
    ("FanTargetGfxclk",     "目标核心频率",   "H", " MHz", 1, "", True),
    ("FanZeroRpmEnable",    "零转速风扇启用", "B", "",    1, "MI50 固件不支持", True),
    ("FanGainEdge",         "边缘温控增益",   "H", "",    1, "", True),
    ("FanGainHotspot",      "热点温控增益",   "H", "",    1, "", True),
    ("FanGainLiquid",       "液冷温控增益",   "H", "",    1, "", True),
    ("FanGainVrGfx",        "GFX 供电温控增益", "H", "",  1, "", True),
    ("FanGainVrSoc",        "SoC 供电温控增益", "H", "",  1, "", True),
    ("FanGainPlx",          "PLX 温控增益",   "H", "",    1, "", True),
    ("FanGainHbm",          "HBM 温控增益",   "H", "",    1, "", True),
    ("FanGainVrMem0",       "显存供电 0 增益", "H", "",   1, "", True),
    ("FanGainVrMem1",       "显存供电 1 增益", "H", "",   1, "", True),
])

# 频率表：(Tab 名, PPTable_t 字段, 槽位数)
CLK_TABLES = [
    (T.TAB_GFXCLK, "FreqTableGfx", 16),
    (T.TAB_MCLK,   "FreqTableUclk", 4),
    (T.TAB_SOCCLK, "FreqTableSocclk", 8),
    (T.TAB_VCLK,   "FreqTableVclk", 8),
    (T.TAB_DCLK,   "FreqTableDclk", 8),
    (T.TAB_ECLK,   "FreqTableEclk", 8),
    (T.TAB_FCLK,   "FreqTableFclk", 8),
    (T.TAB_DCEFCLK, "FreqTableDcefclk", 8),
    (T.TAB_DISPCLK, "FreqTableDispclk", 8),
    (T.TAB_PIXCLK,  "FreqTablePixclk", 8),
    (T.TAB_PHYCLK,  "FreqTablePhyclk", 8),
]


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


class Vega20PPT:
    """Vega20 PowerPlay 表。接口与 Vega10 的 PPT 保持一致，供 GUI/CLI 复用。"""

    def __init__(self, img):
        self.img = img
        self.base = img.ppt_offset
        self.issues = []
        self.tabs = OrderedDict()
        self.range = None
        self.table_size = 0
        self.table_revs = {}
        self.is_vega20 = True
        if self.base is None:
            self.issues.append("未找到 PowerPlayInfo 表")
            return

        d = img.data
        if self.base + OFF_SMC_PPTABLE + PPTABLE_SIZE > len(d):
            self.issues.append("Vega20 PPT 越界，镜像可能被截断")
            return

        self.table_size = _u16(d, self.base)
        self.range = (self.base, min(self.base + self.table_size, len(d)))

        # ---- 主表头 ----
        self.tabs[T.TAB_HEADER] = [(f.name, read(d, self.base, f))
                                     for f in HEADER_FIELDS]

        smc = self.base + OFF_SMC_PPTABLE
        self._smc_base = smc

        # ---- PPTable_t 内各段 ----
        self.tabs[T.TAB_POWERTUNE] = [(f.name, read(d, smc, f))
                                         for f in POWER_FIELDS]
        self.tabs[T.TAB_THERMAL_LIMITS] = [(f.name, read(d, smc, f)) for f in THERMAL_FIELDS]
        self.tabs[T.TAB_VOLT_LIMITS] = [(f.name, read(d, smc, f)) for f in VOLT_FIELDS]
        self.tabs[T.TAB_FAN] = [(f.name, read(d, smc, f)) for f in FAN_FIELDS]

        # ---- 频率表：只列非零槽位，避免 GUI 里出现一堆 0 MHz ----
        for title, fld, count in CLK_TABLES:
            base_off = _off(fld)
            rows = []
            for i in range(count):
                fd = FieldDef("clk", "时钟", base_off + 2 * i, "H", unit=" MHz")
                fv = read(d, smc, fd)
                if fv.raw == 0:
                    continue
                rows.append(("记录 %d · 时钟" % i, fv))
            self.tabs[title] = rows

        # ---- PowerSavingClockTable ----
        ps = self.base + OFF_POWER_SAVING
        ps_rows = []
        cnt = _u32(d, ps + 1)
        if cnt > 16:
            self.issues.append("PowerSavingClockCount=%d 超出 16 槽上限" % cnt)
            cnt = 16
        ps_rows.append(("表修订", read(d, ps, FieldDef("rev", "PowerSaving 表修订",
                                                       0, "B", editable=False))))
        ps_rows.append(("有效项数", read(d, ps, FieldDef("cnt", "PowerSaving 有效项数",
                                                         1, "I", editable=False))))
        for i in range(min(cnt, len(PPCLK_NAMES))):
            ps_rows.append(("%s 上限" % PPCLK_NAMES[i],
                            read(d, ps, FieldDef("max%d" % i, "%s 上限" % PPCLK_NAMES[i],
                                                 5 + 4 * i, "I", unit=" MHz"))))
        for i in range(min(cnt, len(PPCLK_NAMES))):
            ps_rows.append(("%s 下限" % PPCLK_NAMES[i],
                            read(d, ps, FieldDef("min%d" % i, "%s 下限" % PPCLK_NAMES[i],
                                                 5 + 64 + 4 * i, "I", unit=" MHz"))))
        self.tabs[T.TAB_PS_CLOCKS] = ps_rows

        # ---- OverDrive8Table（只读） ----
        od = self.base + OFF_OVERDRIVE8
        od_rows = [
            ("OD 表修订", read(d, od, FieldDef("odrev", "OD 表修订", 0, "B", editable=False))),
            ("OD 功能数", read(d, od, FieldDef("odf", "OD 功能数", 1, "I", editable=False))),
            ("OD 设置数", read(d, od, FieldDef("ods", "OD 设置数", 37, "I", editable=False))),
        ]
        for i, nm in enumerate(OD_FEATURE_NAMES):
            od_rows.append(("功能 · %s" % nm,
                            read(d, od, FieldDef("cap%d" % i, "功能 · %s" % nm,
                                                 5 + i, "B", editable=False,
                                                 note="1=支持 0=不支持"))))
        for i, nm in enumerate(OD_SETTING_NAMES):
            od_rows.append(("上限 · %s" % nm,
                            read(d, od, FieldDef("max%d" % i, "上限 · %s" % nm,
                                                 41 + 4 * i, "I", editable=False))))
        for i, nm in enumerate(OD_SETTING_NAMES):
            od_rows.append(("下限 · %s" % nm,
                            read(d, od, FieldDef("min%d" % i, "下限 · %s" % nm,
                                                 169 + 4 * i, "I", editable=False))))
        self.tabs[T.TAB_OD8] = od_rows

        # ---- 其他 ----
        misc = _smc_fields([
            ("Version", "PPTable 版本", "I", "", 1, "", False),
            ("GfxclkFidle", "空闲核心频率", "H", " MHz", 1, "", True),
            ("GfxclkSlewRate", "核心频率压摆率", "H", "", 1, "", True),
            ("GfxclkDsMaxFreq", "深度睡眠最高频率", "H", " MHz", 1, "", True),
            ("EnableTdpm", "启用 TDPM", "H", "", 1, "", True),
            ("GfxMaxCurrent", "核心最大电流", "H", " A", 1, "", True),
            ("SocMaxCurrent", "SoC 最大电流", "H", " A", 1, "", True),
            ("Mem0MaxCurrent", "显存 0 最大电流", "H", " A", 1, "", True),
            ("Mem1MaxCurrent", "显存 1 最大电流", "H", " A", 1, "", True),
            ("GfxOffset", "核心电流偏置", "b", "", 1, "", True),
            ("SocOffset", "SoC 电流偏置", "b", "", 1, "", True),
        ])
        rows = [(f.name, read(d, smc, f)) for f in misc]
        # FeaturesToRun 是 2 个 uint32 的数组，插在 Version 后面
        ftr_off = _off("FeaturesToRun")
        rows.insert(1, ("SMU 特性位 0",
                        read(d, smc, FieldDef("ftr0", "SMU 特性位 0", ftr_off,
                                              "I", editable=False))))
        rows.insert(2, ("SMU 特性位 1",
                        read(d, smc, FieldDef("ftr1", "SMU 特性位 1", ftr_off + 4,
                                              "I", editable=False))))
        self.tabs[T.TAB_MISC] = rows

        # OD 表是否真的可用（MI50 全 0）
        self.od_available = any(d[od + 5 + i] for i in range(32))

    # ------------------------------------------------------------ 查询辅助
    def record_count(self, tab_title):
        n = 0
        for lab, _ in self.tabs.get(tab_title, []):
            if lab.startswith("记录 "):
                try:
                    n = max(n, int(lab[3:].split(" ·")[0]) + 1)
                except ValueError:
                    pass
        return n

    def find_record_field(self, tab_title, rec_idx, field_key):
        prefix = "记录 %d · " % rec_idx
        for lab, fv in self.tabs.get(tab_title, []):
            if lab.startswith(prefix) and fv.fdef.key == field_key:
                return fv
        return None

    def find_header_field(self, field_key):
        for _, fv in self.tabs.get(T.TAB_HEADER, []):
            if fv.fdef.key == field_key:
                return fv
        return None

    def find_table_field(self, tab_title, field_key):
        for _, fv in self.tabs.get(tab_title, []):
            if fv.fdef.key == field_key:
                return fv
        return None

    def socket_power_fv(self):
        """整卡功耗墙（AC0）。"""
        return self.find_table_field(T.TAB_POWERTUNE, "SocketPowerLimitAc0")

    def pcl_fv(self):
        """Vega20 主表没有 Vega10 那种 pcl 百分比字段；返回 None 由 GUI 隐藏。"""
        return None

    def sppt_blob(self):
        if self.base is None or not self.table_size:
            return None
        end = min(self.base + self.table_size, len(self.img.data))
        if end <= self.base:
            return None
        return bytes(self.img.data[self.base:end])

    # ---- 简易调节页依赖 ----
    def gfxclk_max_fv(self):
        n = self.record_count(T.TAB_GFXCLK)
        return self.find_record_field(T.TAB_GFXCLK, n - 1, "clk") if n else None

    def mclk_max_fv(self):
        n = self.record_count(T.TAB_MCLK)
        return self.find_record_field(T.TAB_MCLK, n - 1, "clk") if n else None

    def vddc_max_fv(self):
        """Vega20 没有 VDDC 查找表，用 MaxVoltageGfx 代表电压天花板。"""
        return self.find_table_field("电压限制", "MaxVoltageGfx")

    def vddc_records(self):
        """Vega20 没有逐档 VDDC 表；返回空列表，GUI 会跳过电压档位区。"""
        return []

    def od_gfx_fv(self):
        if not self.od_available:
            return None
        for lab, fv in self.tabs.get("OverDrive8 范围", []):
            if lab == "上限 · GFXCLK 上限":
                return fv
        return None

    def od_mem_fv(self):
        if not self.od_available:
            return None
        for lab, fv in self.tabs.get("OverDrive8 范围", []):
            if lab == "上限 · UCLK 上限":
                return fv
        return None

    def clk_records(self, tab_title):
        rows = []
        n = self.record_count(tab_title)
        for i in range(n):
            fv = self.find_record_field(tab_title, i, "clk")
            if fv:
                rows.append((i, fv))
        return rows
