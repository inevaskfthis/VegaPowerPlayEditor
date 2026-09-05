"""PCI ROM / AtomBIOS 顶层结构解析。

解析链:
  0x55AA 签名 -> 0x18 PCIR 指针 -> PCIR 结构(厂商/设备 ID、镜像长度)
  0x48 AtomBIOS 头指针 -> 'ATOM' 签名、固件名字符串、0x30 主数据表指针
  主数据表 -> 34 个 USHORT 数据表指针,索引 15 = PowerPlayInfo (PPT)
"""
import struct
from .checksum import checksum_ok, image_size

# 主数据表指针列表(与 atombios.h 中 ATOM_MASTER_LIST_OF_DATA_TABLES 一致)
TABLE_NAMES = [
    "UtilityPipeLine", "MultimediaCapabilityInfo", "MultimediaConfigInfo",
    "StandardVESA_Timing", "FirmwareInfo", "PaletteData", "LCD_Info",
    "DIGTransmitterInfo", "AnalogTV_Info", "SupportedDevicesInfo",
    "GPIO_I2C_Info", "VRAM_UsageByFirmware", "GPIO_Pin_LUT",
    "VESA_ToInternalModeLUT", "ComponentVideoInfo", "PowerPlayInfo",
    "CompassionateData", "SaveRestoreInfo", "PPLL_SS_Info", "OemInfo",
    "XTMDS_Info", "MclkSS_Info", "Object_Header", "IndirectIOAccess",
    "MC_InitParameter", "ASIC_VDDC_Info", "ASIC_InternalSS_Info",
    "TV_VideoMode", "VRAM_Info", "MemoryTrainingInfo",
    "IntegratedSystemInfo", "ASIC_ProfilingInfo", "VoltageObjectInfo",
]

POWERPLAY_INDEX = 15

# 不同版本 AtomBIOS 头中,主数据表指针的位置不同:
# 经典头(结构大小 >=0x34)在 +0x30;紧凑头(结构大小 0x28,如 Vega10)
# 在 +0x20(命令表 +0x1E)。逐个候选位置验证内容,取得分最高者。
_MASTER_TABLE_CANDIDATES = (0x30, 0x32, 0x20, 0x22, 0x1E)


class ParseError(Exception):
    pass


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _score_master_table(d, ptr):
    """校验 ptr 处是否像主数据表(公共头 + USHORT 指针数组)。返回得分,-1 表示无效。"""
    if ptr + 4 > len(d):
        return -1
    size = _u16(d, ptr)
    if size < 4 + 20 * 2 or size > 4 + 40 * 2 or (size - 4) % 2:
        return -1
    count = (size - 4) // 2
    if ptr + 4 + count * 2 > len(d):
        return -1
    nonzero = 0
    for i in range(count):
        off = _u16(d, ptr + 4 + i * 2)
        if off:
            if off < 0x40 or off + 4 > len(d):
                return -1
            nonzero += 1
    return nonzero if nonzero >= 3 else -1


def _find_master_data_table(d, atom_off):
    best, best_score = None, -1
    for rel in _MASTER_TABLE_CANDIDATES:
        if atom_off + rel + 2 > len(d):
            continue
        ptr = _u16(d, atom_off + rel)
        if not ptr:
            continue
        score = _score_master_table(d, ptr)
        if score > best_score:
            best, best_score = ptr, score
    return best


def _cstr(d, o, maxlen=256):
    if o <= 0 or o >= len(d):
        return ""
    end = d.find(b"\x00", o, min(o + maxlen, len(d)))
    if end < 0:
        end = len(d)
    return bytes(d[o:end]).decode("ascii", errors="replace")


class VBIOSImage:
    def __init__(self, data: bytes):
        self.data = bytearray(data)
        self.issues = []
        self.pcir = {}
        self.atom = {}
        self.tables = {}
        self.ppt_offset = None
        self.image_size = 0
        self._parse()

    def _parse(self):
        d = self.data
        if len(d) < 0x50:
            raise ParseError("文件太小,不是有效的 PCI ROM 镜像")
        if d[0] != 0x55 or d[1] != 0xAA:
            raise ParseError("缺少 0x55AA 签名,不是标准 PCI Option ROM")
        self.image_size = image_size(d)

        # ---- PCIR ----
        pcir_off = _u16(d, 0x18)
        if pcir_off + 0x16 <= len(d) and bytes(d[pcir_off:pcir_off + 4]) == b"PCIR":
            self.pcir = {
                "offset": pcir_off,
                "vendor_id": _u16(d, pcir_off + 0x04),
                "device_id": _u16(d, pcir_off + 0x06),
                "class_code": (d[pcir_off + 0x0F] << 16
                               | d[pcir_off + 0x0E] << 8
                               | d[pcir_off + 0x0D]),
                "image_len": _u16(d, pcir_off + 0x10) * 512,
                "code_type": d[pcir_off + 0x14],
                "last_image": bool(d[pcir_off + 0x15] & 0x80),
            }
            if not self.pcir["last_image"]:
                self.issues.append("PCIR 指示此镜像之后还有其他镜像(如 UEFI GOP),"
                                   "本工具仅解析第一个镜像")
        else:
            self.issues.append(f"0x{pcir_off:X} 处未找到 PCIR 结构")

        # ---- AtomBIOS 头 ----
        atom_off = _u16(d, 0x48)
        if not (atom_off + 0x40 <= len(d)
                and bytes(d[atom_off + 4:atom_off + 8]) == b"ATOM"):
            raise ParseError(
                f"0x{atom_off:X} 处未找到 AtomBIOS 头('ATOM' 签名缺失),"
                "该文件可能不是 AMD AtomBIOS 固件")
        self.atom = {
            "offset": atom_off,
            "structure_size": _u16(d, atom_off),
            "format_rev": d[atom_off + 2],
            "content_rev": d[atom_off + 3],
            "name": _cstr(d, _u16(d, atom_off + 0x10)),
            "config_name": _cstr(d, _u16(d, atom_off + 0x0C)),
            "data_tables": 0,
        }

        # ---- 主数据表指针列表(位置随头版本变化,自动探测) ----
        dt = _find_master_data_table(d, atom_off)
        if dt is None:
            self.issues.append("未找到有效的主数据表,无法解析数据表指针")
            return
        self.atom["data_tables"] = dt
        count = (_u16(d, dt) - 4) // 2
        for i in range(count):
            off = _u16(d, dt + 4 + i * 2)
            if off:
                name = TABLE_NAMES[i] if i < len(TABLE_NAMES) else f"Table#{i}"
                self.tables[name] = off
        self.ppt_offset = self.tables.get("PowerPlayInfo")
        if not self.ppt_offset:
            self.issues.append("主数据表中 PowerPlayInfo 指针为空,无法解析电源/时钟参数")

    def checksum_ok(self) -> bool:
        return checksum_ok(self.data)
