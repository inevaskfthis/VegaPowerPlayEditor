"""Vega10 PowerPlay 表(PPT)解析。

布局依据内核 vega10_pptable.h,并已对照真实 XFX RX Vega 56 (Vega10 XLH
NANO) 固件逐字节验证:
- PPT 头共 0x5C 字节,19 个子表指针为相对 PPT 基址的 USHORT 偏移
- GFXCLK 依赖记录 13 字节:clk(4) + vddInd(1) + cksv(2) + avfs(2) + 扩展(4)
- SOCCLK/DCEFCLK/PIXCLK/DISPCLK/PHYCLK 依赖记录 5 字节:clk(4) + vddInd(1)
- MCLK 依赖记录 7 字节:clk(4) + vddInd(1) + vddMemInd(1) + vddciInd(1)
- MM 依赖记录 17 字节:索引(1) + 4 路时钟(4x4)
- 电压查找表记录 2 字节(USHORT mV)
- 风扇表 rev=0x0B 共 32 字节(该版本无 usFanAcousticLimit 字段)
- 时钟原始单位 10 kHz(除以 100 得 MHz);电压单位 mV
"""
import struct
from collections import OrderedDict
from .fields import FieldDef, read
from . import tabs as T


def _u8(d, o):
    return d[o]


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


# ---------- PPT 头(基址 = PowerPlayInfo 表指针,前 4 字节为公共表头) ----------
HEADER_FIELDS = [
    FieldDef("table_rev",   "PPT 修订版本",          0x04, "B", editable=False),
    FieldDef("header_size", "PPT 头结构大小",        0x05, "H", unit=" B", editable=False),
    FieldDef("golden_ppid", "Golden PP ID",          0x07, "I", editable=False),
    FieldDef("golden_rev",  "Golden 修订",           0x0B, "I", editable=False),
    FieldDef("format_id",   "Format ID",             0x0F, "H", editable=False),
    FieldDef("plat_caps",   "平台特性位",            0x11, "I", editable=False),
    FieldDef("max_od_eng",  "最大 OD 核心时钟",      0x15, "I", scale=100, unit=" MHz",
             note="原始单位 10 kHz;软超频上限"),
    FieldDef("max_od_mem",  "最大 OD 显存时钟",      0x19, "I", scale=100, unit=" MHz"),
    FieldDef("pcl",         "功耗控制上限",          0x1D, "H", unit=" %",
             note="PowerTune 可调范围,如 50 = +50%"),
    FieldDef("ulv_off",     "ULV 电压偏移",          0x1F, "H", unit=" mV"),
    FieldDef("ulv_smnclk",  "ULV SMNCLK DID",        0x21, "H"),
    FieldDef("ulv_mp1clk",  "ULV MP1CLK DID",        0x23, "H"),
    FieldDef("ulv_gfx_bp",  "ULV GFXCLK Bypass",     0x25, "H"),
    FieldDef("gfx_slew",    "GFXCLK 压摆率",         0x27, "H"),
    # 电压模式：0=AVFS 插值 1=AVFS 最坏情况 2=静态
    # 实测 6 份原厂 Vega56/64 固件全部一致（GFX/SOC/UCLK/UVD/VCE=0, MP0=2, DCEF=1），
    # 属固件出厂调校，改它没有收益，只会破坏 AVFS 自适应。
    FieldDef("vm_gfx",  "电压模式 GFX (0/1/2)",  0x29, "B",
             note="0=AVFS插值 1=AVFS最坏 2=静态 | 原厂固定 0，⚠不建议改"),
    FieldDef("vm_soc",  "电压模式 SOC (0/1/2)",  0x2A, "B",
             note="0=AVFS插值 1=AVFS最坏 2=静态 | 原厂固定 0，⚠不建议改"),
    FieldDef("vm_uclk", "电压模式 UCLK (0/1/2)", 0x2B, "B",
             note="0=AVFS插值 1=AVFS最坏 2=静态 | 原厂固定 0，⚠不建议改"),
    FieldDef("vm_uvd",  "电压模式 UVD (0/1/2)",  0x2C, "B",
             note="0=AVFS插值 1=AVFS最坏 2=静态 | 原厂固定 0，⚠不建议改"),
    FieldDef("vm_vce",  "电压模式 VCE (0/1/2)",  0x2D, "B",
             note="0=AVFS插值 1=AVFS最坏 2=静态 | 原厂固定 0，⚠不建议改"),
    FieldDef("vm_mp0",  "电压模式 MP0 (0/1/2)",  0x2E, "B",
             note="0=AVFS插值 1=AVFS最坏 2=静态 | 原厂固定 2(静态)，⚠不建议改"),
    FieldDef("vm_dcef", "电压模式 DCEF (0/1/2)", 0x2F, "B",
             note="0=AVFS插值 1=AVFS最坏 2=静态 | 原厂固定 1(最坏)，⚠不建议改"),
    # 19 个子表指针(只读),解析子表时使用同名 key
    FieldDef("state_off",    "状态表偏移",           0x30, "H", editable=False),
    FieldDef("fan_off",      "风扇表偏移",           0x32, "H", editable=False),
    FieldDef("thermal_off",  "热控制器偏移",         0x34, "H", editable=False),
    FieldDef("socclk_off",   "SOCCLK 依赖表偏移",    0x36, "H", editable=False),
    FieldDef("mclk_off",     "MCLK 依赖表偏移",      0x38, "H", editable=False),
    FieldDef("gfxclk_off",   "GFXCLK 依赖表偏移",    0x3A, "H", editable=False),
    FieldDef("dcefclk_off",  "DCEFCLK 依赖表偏移",   0x3C, "H", editable=False),
    FieldDef("vddc_off",     "VDDC 电压表偏移",      0x3E, "H", editable=False),
    FieldDef("vddmem_off",   "显存电压表偏移",       0x40, "H", editable=False),
    FieldDef("mm_off",       "MM 依赖表偏移",        0x42, "H", editable=False),
    FieldDef("vce_off",      "VCE 状态表偏移",       0x44, "H", editable=False),
    FieldDef("reserve_off",  "保留偏移",             0x46, "H", editable=False),
    FieldDef("ptune_off",    "PowerTune 表偏移",     0x48, "H", editable=False),
    FieldDef("hardlim_off",  "硬限制表偏移",         0x4A, "H", editable=False),
    FieldDef("vddci_off",    "VDDCI 电压表偏移",     0x4C, "H", editable=False),
    FieldDef("pcie_off",     "PCIe 表偏移",          0x4E, "H", editable=False),
    FieldDef("pixclk_off",   "PIXCLK 依赖表偏移",    0x50, "H", editable=False),
    FieldDef("dispclk_off",  "DISPCLK 依赖表偏移",   0x52, "H", editable=False),
    FieldDef("phyclk_off",   "PHYCLK 依赖表偏移",    0x54, "H", editable=False),
]

# ---------- 记录布局(已对真实 Vega10 固件验证) ----------
STATE_RECORD = [
    FieldDef("soc_hi", "SOCCLK 档(高)", 0,  "B"),
    FieldDef("soc_lo", "SOCCLK 档(低)", 1,  "B"),
    FieldDef("gfx_hi", "GFXCLK 档(高)", 2,  "B"),
    FieldDef("gfx_lo", "GFXCLK 档(低)", 3,  "B"),
    FieldDef("mem_hi", "MCLK 档(高)",   4,  "B"),
    FieldDef("mem_lo", "MCLK 档(低)",   5,  "B"),
    FieldDef("class",  "分类标志",       6,  "H", note="0x0008 通常为引导态"),
    FieldDef("caps",   "能力与设置",     8,  "I"),
    FieldDef("class2", "分类标志 2",     12, "H"),
]
STATE_RECORD_SIZE = 14

# GFXCLK 依赖记录的布局随表修订(rev)变化,必须按 rev 选择:
#   rev 0 ->  9 字节: clk(4) + vddInd(1) + cksv(2) + avfs(2)
#   rev 1 -> 13 字节: 上述 + 4 字节 ACG 扩展
# 实测:XFX RX Vega 56 为 rev 1(13B),AMD RX Vega Frontier Edition 为 rev 0(9B)。
GFXCLK_RECORD_BASE = [
    FieldDef("clk",     "时钟",           0, "I", scale=100, unit=" MHz",
             note="原始单位 10 kHz"),
    FieldDef("vdd_ind", "电压档位索引",   4, "B", note="指向 VDDC 查找表记录号"),
    FieldDef("cksv",    "CKSV 偏移/禁用", 5, "H"),
    FieldDef("avfs",    "AVFS 偏移",      7, "H", unit=" mV"),
]
GFXCLK_RECORD_V0 = GFXCLK_RECORD_BASE                          # 9 字节
GFXCLK_RECORD_V1 = GFXCLK_RECORD_BASE + [
    FieldDef("ext", "扩展/ACG", 9, "I",
             note="rev1 表扩展字段,实测高档位为 1"),
]                                                              # 13 字节
GFXCLK_SIZE_V0 = 9
GFXCLK_SIZE_V1 = 13

SIMPLE_CLK_RECORD = [
    FieldDef("clk",     "时钟",           0, "I", scale=100, unit=" MHz"),
    FieldDef("vdd_ind", "电压档位索引",   4, "B"),
]
SIMPLE_CLK_RECORD_SIZE = 5

MCLK_RECORD = [
    FieldDef("clk",      "时钟",            0, "I", scale=100, unit=" MHz"),
    FieldDef("vdd_ind",  "SOC_VDD 档位",    4, "B"),
    FieldDef("vdd_mem",  "MEM_VDD 档位",    5, "B"),
    FieldDef("vddci",    "VDDCI 档位",      6, "B"),
]
MCLK_RECORD_SIZE = 7

VDD_RECORD = [
    FieldDef("vdd", "电压", 0, "H", unit=" mV"),
]
VDD_RECORD_SIZE = 2

MM_RECORD = [
    FieldDef("idx",  "档位索引", 0,  "B"),
    FieldDef("vclk", "VCLK",     1,  "I", scale=100, unit=" MHz"),
    FieldDef("dclk", "DCLK",     5,  "I", scale=100, unit=" MHz"),
    FieldDef("eclk", "ECLK",     9,  "I", scale=100, unit=" MHz"),
    FieldDef("aclk", "ACLK",     13, "I", scale=100, unit=" MHz"),
]
MM_RECORD_SIZE = 17

# 风扇表 rev=0x0B(实测 32 字节,无 usFanAcousticLimit 字段)
FAN_FIELDS = [
    FieldDef("rev",        "修订",            0x00, "B", editable=False),
    FieldDef("sens",       "风扇灵敏度",      0x01, "H"),
    FieldDef("rpm_max",    "最大转速",        0x03, "H", unit=" RPM"),
    FieldDef("rpm_throt",  "节流转速",        0x05, "H", unit=" RPM"),
    FieldDef("target_t",   "目标温度",        0x07, "H", unit=" degC"),
    FieldDef("min_pwm",    "最小 PWM 限制",   0x09, "H", unit=" %"),
    FieldDef("target_clk", "目标核心时钟",    0x0B, "H", unit=" MHz"),
    FieldDef("gain_edge",  "增益 Edge",       0x0D, "H"),
    FieldDef("gain_hot",   "增益 Hotspot",    0x0F, "H"),
    FieldDef("gain_liq",   "增益 Liquid",     0x11, "H"),
    FieldDef("gain_vddc",  "增益 VrVddc",     0x13, "H"),
    FieldDef("gain_mvdd",  "增益 VrMvdd",     0x15, "H"),
    FieldDef("gain_plx",   "增益 Plx",        0x17, "H"),
    FieldDef("gain_hbm",   "增益 Hbm",        0x19, "H"),
    FieldDef("zero_rpm",   "零转速使能",      0x1B, "B", note="0=关闭 1=开启"),
    FieldDef("stop_temp",  "风扇停转温度",    0x1C, "H", unit=" degC"),
    FieldDef("start_temp", "风扇启动温度",    0x1E, "H", unit=" degC"),
]
FAN_TABLE_SIZE = 0x20

POWERTUNE_FIELDS = [
    FieldDef("rev",        "修订",               0x00, "B", editable=False),
    FieldDef("socket_pwr", "插槽功耗限制",       0x01, "H", unit=" W",
             note="整卡功耗墙 Socket Power Limit"),
    FieldDef("bat_pwr",    "电池功耗限制",       0x03, "H", unit=" W"),
    FieldDef("small_pwr",  "Small Power Limit",  0x05, "H", unit=" W"),
    FieldDef("tdc",        "TDC 电流限制",       0x07, "H", unit=" A"),
    FieldDef("edc",        "EDC 电流限制",       0x09, "H", unit=" A"),
    FieldDef("soft_sd",    "软件关断温度",       0x0B, "H", unit=" degC"),
    FieldDef("tj_hotspot", "HotSpot 温度限制",   0x0D, "H", unit=" degC"),
    FieldDef("tj_liq1",    "Liquid1 温度限制",   0x0F, "H", unit=" degC"),
    FieldDef("tj_liq2",    "Liquid2 温度限制",   0x11, "H", unit=" degC"),
    FieldDef("tj_hbm",     "HBM 温度限制",       0x13, "H", unit=" degC"),
    FieldDef("tj_vrsoc",   "VR SOC 温度限制",    0x15, "H", unit=" degC"),
    FieldDef("tj_vrmem",   "VR MEM 温度限制",    0x17, "H", unit=" degC"),
    FieldDef("tj_plx",     "PLX 温度限制",       0x19, "H", unit=" degC"),
    FieldDef("loadline",   "负载线电阻",         0x1B, "H", unit=" mOhm"),
    FieldDef("i2c_liq1",   "Liquid1 I2C 地址",   0x1D, "B", editable=False),
    FieldDef("i2c_liq2",   "Liquid2 I2C 地址",   0x1E, "B", editable=False),
    FieldDef("i2c_vr",     "VR I2C 地址",        0x1F, "B", editable=False),
    FieldDef("i2c_plx",    "PLX I2C 地址",       0x20, "B", editable=False),
    FieldDef("tj_tedge",   "Tedge 温度限制",     0x27, "H", unit=" degC"),
]
POWERTUNE_SIZE = 0x29

THERMAL_FIELDS = [
    FieldDef("rev",  "修订",      0x00, "B", editable=False),
    FieldDef("type", "控制器类型", 0x01, "B", editable=False,
             note="热控制器其余字段未逐字节解析"),
]
THERMAL_SIZE = 2

PCIE_FIELDS = [
    FieldDef("rev",   "修订",   0x00, "B", editable=False),
    FieldDef("count", "条目数", 0x01, "B", editable=False,
             note="PCIe 速率条目未逐字节解析"),
]
PCIE_SIZE = 2

_MAX_ENTRIES = 16  # 记录数合理性上限,防止指针错位导致越界读取


class PPT:
    """解析后的 Vega10 PowerPlay 表。tabs: 标签页名 -> [(显示名, FieldValue)]"""

    def __init__(self, img):
        self.img = img
        self.base = img.ppt_offset
        self.issues = []
        self.tabs = OrderedDict()
        self.range = None
        self.table_size = 0
        self.table_revs = {}   # 表名 -> 该表头中的 rev,用于按修订选择记录布局
        if self.base is None:
            self.issues.append("未找到 PowerPlayInfo 表")
            return
        d = img.data
        if self.base + 0x56 >= len(d):
            self.issues.append("PPT 头越界,镜像可能被截断")
            return
        # 公共表头中的结构大小 = 整个 PPT 表大小
        self.table_size = _u16(d, self.base)
        self.range = (self.base, min(self.base + self.table_size, len(d)))

        self.tabs[T.TAB_HEADER] = [
            (f.name, read(d, self.base, f)) for f in HEADER_FIELDS
        ]
        off = {f.key: _u16(d, self.base + f.offset)
               for f in HEADER_FIELDS if f.key.endswith("_off")}

        self._parse_records(d, off["state_off"], T.TAB_STATE_ARRAY,
                            STATE_RECORD, STATE_RECORD_SIZE)
        # GFXCLK 记录布局随 rev 变化,必须按 rev 选择(见 GFXCLK_RECORD_V0/V1)
        self._parse_records(
            d, off["gfxclk_off"], T.TAB_GFXCLK,
            GFXCLK_RECORD_V1, GFXCLK_SIZE_V1,
            size_map={0: (GFXCLK_RECORD_V0, GFXCLK_SIZE_V0),
                      1: (GFXCLK_RECORD_V1, GFXCLK_SIZE_V1)})
        self._parse_records(d, off["socclk_off"], T.TAB_SOCCLK,
                            SIMPLE_CLK_RECORD, SIMPLE_CLK_RECORD_SIZE)
        self._parse_records(d, off["mclk_off"], T.TAB_MCLK,
                            MCLK_RECORD, MCLK_RECORD_SIZE)
        self._parse_records(d, off["dcefclk_off"], T.TAB_DCEFCLK,
                            SIMPLE_CLK_RECORD, SIMPLE_CLK_RECORD_SIZE)
        self._parse_records(d, off["dispclk_off"], T.TAB_DISPCLK,
                            SIMPLE_CLK_RECORD, SIMPLE_CLK_RECORD_SIZE)
        self._parse_records(d, off["pixclk_off"], T.TAB_PIXCLK,
                            SIMPLE_CLK_RECORD, SIMPLE_CLK_RECORD_SIZE)
        self._parse_records(d, off["phyclk_off"], T.TAB_PHYCLK,
                            SIMPLE_CLK_RECORD, SIMPLE_CLK_RECORD_SIZE)
        self._parse_records(d, off["vddc_off"], T.TAB_VDDC,
                            VDD_RECORD, VDD_RECORD_SIZE)
        self._parse_records(d, off["vddmem_off"], T.TAB_VDDMEM,
                            VDD_RECORD, VDD_RECORD_SIZE)
        self._parse_records(d, off["vddci_off"], T.TAB_VDDCI,
                            VDD_RECORD, VDD_RECORD_SIZE)
        self._parse_records(d, off["mm_off"], T.TAB_MM,
                            MM_RECORD, MM_RECORD_SIZE)
        self._parse_fixed(d, off["fan_off"], T.TAB_FAN,
                          FAN_FIELDS, FAN_TABLE_SIZE)
        self._parse_fixed(d, off["ptune_off"], T.TAB_POWERTUNE,
                          POWERTUNE_FIELDS, POWERTUNE_SIZE)
        self._parse_fixed(d, off["thermal_off"], T.TAB_THERMAL,
                          THERMAL_FIELDS, THERMAL_SIZE)
        self._parse_fixed(d, off["pcie_off"], T.TAB_PCIE,
                          PCIE_FIELDS, PCIE_SIZE)

    # ---------- 简易调节辅助:定位最高档与 OD 上限字段 ----------
    def record_count(self, tab_title):
        """依赖表的记录数(按 '记录 N · ' 前缀统计最大 N+1)。"""
        n = 0
        for lab, _ in self.tabs.get(tab_title, []):
            if lab.startswith("记录 "):
                try:
                    idx = int(lab.split(" ", 2)[1])
                    if idx + 1 > n:
                        n = idx + 1
                except (IndexError, ValueError):
                    pass
        return n

    def find_record_field(self, tab_title, rec_idx, field_key):
        """返回 tab_title 中第 rec_idx 条记录里 key 等于 field_key 的 FieldValue。"""
        target = f"记录 {rec_idx} · "
        for lab, fv in self.tabs.get(tab_title, []):
            if lab.startswith(target) and fv.fdef.key == field_key:
                return fv
        return None

    def find_header_field(self, field_key):
        """在 PPT 头标签页里按 key 找字段(如 max_od_eng / max_od_mem)。"""
        for _, fv in self.tabs.get(T.TAB_HEADER, []):
            if fv.fdef.key == field_key:
                return fv
        return None

    def find_table_field(self, tab_title, field_key):
        """在任意子表标签页里按 key 找字段(如 PowerTune 的 socket_pwr)。"""
        for _, fv in self.tabs.get(tab_title, []):
            if fv.fdef.key == field_key:
                return fv
        return None

    def socket_power_fv(self):
        """PowerTune 表的插槽功耗限制(整卡功耗墙,单位 W)。"""
        return self.find_table_field(T.TAB_POWERTUNE, "socket_pwr")

    def pcl_fv(self):
        """PPT 头里的功耗控制上限(WattMan 功耗滑块最大幅度,如 50 = +50%)。"""
        return self.find_header_field("pcl")

    def sppt_blob(self):
        """整块 PP 表二进制(含公共表头与全部子表),可直接作为 SPPT 写入注册表。

        Vega 卡端硬件在 POST 时校验 ROM 镜像签名,改过的 ROM 刷入会无显示;
        而驱动会优先使用注册表 PP_PhmSoftPowerPlayTable 覆盖固件表,因此把
        改好的整块 PP 表导成 SPPT 是绕开签名、让改动真正生效的唯一可行路径。
        """
        if self.base is None or not self.table_size:
            return None
        end = min(self.base + self.table_size, len(self.img.data))
        if end <= self.base:
            return None
        return bytes(self.img.data[self.base:end])

    def clk_records(self, tab_title):
        """返回 tab_title 各档的 clk FieldValue(升序)。"""
        n = self.record_count(tab_title)
        return [self.find_record_field(tab_title, i, "clk") for i in range(n)]

    def gfxclk_max_fv(self):
        recs = self.clk_records(T.TAB_GFXCLK)
        return recs[-1] if recs else None

    def mclk_max_fv(self):
        recs = self.clk_records(T.TAB_MCLK)
        return recs[-1] if recs else None

    def vddc_records(self):
        """返回 VDDC 电压查找表各档的 vdd FieldValue(升序)。"""
        n = self.record_count(T.TAB_VDDC)
        return [self.find_record_field(T.TAB_VDDC, i, "vdd")
                for i in range(n)]

    def vddc_max_fv(self):
        recs = self.vddc_records()
        return recs[-1] if recs else None

    def od_gfx_fv(self):
        return self.find_header_field("max_od_eng")

    def od_mem_fv(self):
        return self.find_header_field("max_od_mem")

    # ---------- 内部 ----------
    def _table_abs(self, rel):
        if not rel:
            return None
        abs_off = self.base + rel
        if abs_off + 2 > len(self.img.data):
            self.issues.append(f"子表偏移 0x{rel:X} 越界,已跳过")
            return None
        return abs_off

    def _parse_records(self, d, rel, title, record, rec_size, size_map=None):
        """解析"公共头(rev,count) + 定长记录数组"形式的依赖表。

        size_map 不为 None 时,按表头 rev 选择 (record, rec_size),
        用于 GFXCLK 这类记录布局随修订变化的表。
        """
        base = self._table_abs(rel)
        if base is None:
            if not rel:
                self.issues.append(f"{title}: 指针为空,已跳过")
            return
        rev = _u8(d, base)
        count = _u8(d, base + 1)
        self.table_revs[title] = rev
        if size_map is not None:
            chosen = size_map.get(rev)
            if chosen is None:
                self.issues.append(
                    f"{title}: 表修订 rev={rev} 不在已知范围内"
                    f"({sorted(size_map)}),无法确定记录布局,已跳过")
                return
            record, rec_size = chosen
        if count == 0 or count > _MAX_ENTRIES:
            self.issues.append(
                f"{title}: 记录数 {count} 不合理(0..{_MAX_ENTRIES}),已跳过;"
                "可能是表指针与布局不匹配")
            return
        if base + 2 + count * rec_size > len(d):
            self.issues.append(f"{title}: 记录数组越界,已跳过")
            return
        rows = []
        for i in range(count):
            rb = base + 2 + i * rec_size
            for f in record:
                rows.append((f"记录 {i} · {f.name}", read(d, rb, f)))
        self.tabs[title] = rows

    def _parse_fixed(self, d, rel, title, fields, size):
        base = self._table_abs(rel)
        if base is None:
            if not rel:
                self.issues.append(f"{title}: 指针为空,已跳过")
            return
        if base + size > len(d):
            self.issues.append(f"{title}: 表越界,已跳过")
            return
        self.tabs[title] = [(f.name, read(d, base, f)) for f in fields]


def open_ppt(img):
    """按 PPT 表头自动选择解析器。

    Vega10: ucTableFormatRevision = 8,  表长 960
    Vega20: ucTableFormatRevision = 11, 表长 1730（扁平布局，PPTable_t @ +0x1DA）
    """
    d = img.data
    base = getattr(img, "ppt_offset", None)
    if not base or base + 0x56 > len(d):
        return PPT(img)
    fmt_rev = d[base + 0x02]
    size = struct.unpack_from("<H", d, base)[0]
    if fmt_rev == 11 and size >= 0x1DA + 1256:
        from .ppt_vega20 import Vega20PPT
        return Vega20PPT(img)
    return PPT(img)
