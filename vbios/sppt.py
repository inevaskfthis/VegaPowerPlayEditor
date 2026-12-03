"""SPPT(Soft PowerPlay Table)的注册表读写。

背景
----
Vega 卡端在 POST 时校验 ROM 签名,改过的 ROM 刷入会黑屏;而驱动会优先使用
注册表里的 ``PP_PhmSoftPowerPlayTable`` 覆盖固件中的那张表。于是
"读注册表 → 在编辑器里改 → 写回注册表" 就成了不刷 ROM 也能让改动生效的
完整闭环(即 MorePowerTool 的思路)。

本模块只负责"搬运":
  * 枚举显示适配器、读/写/删 SPPT 值;
  * 把读出的二进制包装成 :class:`SPPTImage`,直接交给 ``vbios.ppt.PPT`` 解析,
    从而完全复用现有的字段定义、档位表与编辑逻辑;
  * 生成 .reg 文本(导入/删除各一份)。
"""
from dataclasses import dataclass

try:                       # 仅 Windows
    import winreg
except ImportError:
    winreg = None

# 显示适配器类 GUID(Control\Class 下的"显示适配器"类)
CLASS_GUID = "{4d36e968-e325-11ce-bfc1-08002be10318}"
CLASS_PATH = r"SYSTEM\CurrentControlSet\Control\Class" + "\\" + CLASS_GUID
FULL_PATH = "HKEY_LOCAL_MACHINE\\" + CLASS_PATH
VALUE_NAME = "PP_PhmSoftPowerPlayTable"


class SPPTError(Exception):
    """注册表操作失败(不存在 / 权限不足 / 非 Windows 等)。"""


@dataclass
class Adapter:
    """一个显示适配器注册表子项。"""
    key: str            # 子项名,如 '0003'
    desc: str = ""      # DriverDesc
    hwid: str = ""      # MatchingDeviceId,如 PCI\VEN_1002&DEV_687F
    has_sppt: bool = False
    sppt_size: int = 0


class SPPTImage:
    """把注册表里读出的 PP 表二进制伪装成"镜像",供 PPT 解析复用。

    PPT 只用到 ``img.data`` 与 ``img.ppt_offset``;这里额外补齐概览页、
    十六进制页、差异报告会读到的属性,好让 GUI 无需为 SPPT 单独分支。
    """

    def __init__(self, blob, adapter="", desc="", origin="registry",
                 origin_name=""):
        self.data = bytearray(blob)
        self.ppt_offset = 0            # 表就从 blob 的 0 偏移开始
        self.adapter = adapter
        self.desc = desc
        self.origin = origin           # 'registry' = 来自注册表,'file' = 来自文件
        self.origin_name = origin_name
        self.image_size = len(blob)
        self.tables = {"PowerPlayInfo": 0}
        self.pcir = None
        self.issues = []
        title = (f"注册表 SPPT · 适配器 {adapter}" if origin == "registry"
                 else f"PP 表文件 · {origin_name or 'pp_table.bin'}")
        self.atom = {
            "offset": 0,
            "structure_size": 0,
            "format_rev": 0,
            "content_rev": 0,
            "name": title + (f" ({desc})" if desc else ""),
            "config_name": "—(单独一块 PP 表,无 AtomBIOS 头)",
            "data_tables": 0,
        }
        # SPPT 是注册表里的一块二进制,没有 PCI ROM 校验和
        self.has_checksum = False


# ---------------- 基础 ----------------
def available():
    """本机是否具备注册表访问能力(即是否为 Windows)。"""
    return winreg is not None


def valid_key(adapter):
    return (isinstance(adapter, str) and len(adapter) == 4
            and all(c in "0123456789abcdefABCDEF" for c in adapter))


def _open(adapter, access):
    if winreg is None:
        raise SPPTError("当前不是 Windows,无法访问注册表")
    if not valid_key(adapter):
        raise SPPTError(f"适配器编号必须是 4 位十六进制(如 0003),收到: {adapter!r}")
    try:
        return winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                              CLASS_PATH + "\\" + adapter, 0, access)
    except FileNotFoundError:
        raise SPPTError(f"注册表项不存在:\n{FULL_PATH}\\{adapter}")
    except PermissionError:
        raise SPPTError("权限不足,请以管理员身份运行")


def _get_str(key, name):
    try:
        v, _ = winreg.QueryValueEx(key, name)
        return str(v)
    except OSError:
        return ""


def _query_blob(key):
    """读 PP_PhmSoftPowerPlayTable;不存在返回 None。"""
    try:
        v, _t = winreg.QueryValueEx(key, VALUE_NAME)
    except FileNotFoundError:
        return None
    if not isinstance(v, bytes):
        return None
    return bytes(v)


# ---------------- 枚举 / 读 / 写 / 删 ----------------
def enum_adapters():
    """枚举显示适配器子项,返回 [Adapter]。"""
    if winreg is None:
        raise SPPTError("当前不是 Windows,无法访问注册表")
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CLASS_PATH) as root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                if not (len(sub) == 4 and sub.isdigit()):
                    continue              # 跳过 Properties 等非编号子项
                try:
                    with winreg.OpenKey(root, sub) as k:
                        desc = _get_str(k, "DriverDesc")
                        hwid = _get_str(k, "MatchingDeviceId")
                        blob = _query_blob(k)
                except OSError:
                    desc, hwid, blob = "", "", None
                out.append(Adapter(sub, desc, hwid,
                                   blob is not None,
                                   len(blob) if blob else 0))
    except FileNotFoundError:
        raise SPPTError(f"注册表项不存在:\n{FULL_PATH}")
    return out


def read_sppt(adapter):
    """读取 SPPT 二进制;该值不存在时返回 None。"""
    with _open(adapter, winreg.KEY_READ) as k:
        return _query_blob(k)


def write_sppt(adapter, blob):
    """写入 SPPT(REG_BINARY);需要管理员权限。"""
    with _open(adapter, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_BINARY, bytes(blob))


def delete_sppt(adapter):
    """删除 SPPT 值,让驱动回到固件默认表。"""
    with _open(adapter, winreg.KEY_SET_VALUE) as k:
        winreg.DeleteValue(k, VALUE_NAME)


# ---------------- 自检与 .reg 文本 ----------------
def check_blob(blob):
    """校验 PP 表二进制的自洽性,返回问题描述列表(空列表表示正常)。"""
    if not blob:
        return ["数据为空"]
    issues = []
    if len(blob) < 0x56:
        issues.append(f"长度 {len(blob)} 字节,小于 PPT 头所需的最小 0x56 字节")
        return issues
    declared = int.from_bytes(blob[0:2], "little")
    if declared != len(blob):
        issues.append(
            f"表头声明大小 {declared} 与实际长度 {len(blob)} 不一致\n"
            f"    (驱动按声明大小读取,长度不符可能导致驱动加载失败)")
    return issues


def reg_text(adapter, blob):
    """生成导入用的 .reg 文本(纯 ASCII,便于 regedit 直接导入)。"""
    per = 24                            # 每行 24 字节,与 regedit 导出风格一致
    chunks = [",".join(f"{b:02X}" for b in blob[i:i + per])
              for i in range(0, len(blob), per)]
    parts = [c + ("\\" if i < len(chunks) - 1 else "")
             for i, c in enumerate(chunks)]
    val = "hex:" + "\n  ".join(parts)
    return (
        "Windows Registry Editor Version 5.00\r\n\r\n"
        "; Vega PowerPlay table (SPPT) generated by AMD Vega VBIOS Editor\r\n"
        f"; Adapter key ....: {adapter}\r\n"
        f"; PPT size .......: {len(blob)} bytes (0x{len(blob):X})\r\n"
        ";\r\n"
        "; Import this file then reboot (or disable/enable the adapter)\r\n"
        "; so the driver picks up PP_PhmSoftPowerPlayTable.\r\n"
        "; To revert, import the *_remove.reg file.\r\n\r\n"
        f"[{FULL_PATH}\\{adapter}]\r\n"
        f'"{VALUE_NAME}"={val}\r\n')


def reg_remove_text(adapter):
    """生成删除 SPPT 的 .reg 文本(回滚用)。"""
    return (
        "Windows Registry Editor Version 5.00\r\n\r\n"
        "; Remove the soft PowerPlay table, back to VBIOS defaults.\r\n\r\n"
        f"[{FULL_PATH}\\{adapter}]\r\n"
        f'"{VALUE_NAME}"=-\r\n')
