"""声明式字段定义与读写助手。

所有结构都用 FieldDef 列表描述,GUI 与 CLI 共用同一套定义,
保证"显示值"和"写回字节"使用同一套换算规则,避免两边不一致。
"""
import struct
from dataclasses import dataclass

# 小端格式码：无符号 B/H/I，有符号 b/h（Vega20 的 GfxOffset 等字段需要）
FMT_SIZE = {"B": 1, "H": 2, "I": 4, "b": 1, "h": 2}


@dataclass(frozen=True)
class FieldDef:
    key: str          # 内部标识
    name: str         # 界面显示名
    offset: int       # 相对所属表/记录基址的偏移
    fmt: str          # B/H/I=无符号, b/h=有符号 (小端)
    scale: float = 1.0   # 显示值 = 原始值 / scale
    unit: str = ""
    editable: bool = True
    note: str = ""


@dataclass
class FieldValue:
    fdef: FieldDef
    abs_offset: int   # 在镜像文件中的绝对偏移
    raw: int

    @property
    def size(self):
        return FMT_SIZE[self.fdef.fmt]

    @property
    def display(self):
        if self.fdef.scale == 1.0:
            return f"{self.raw}{self.fdef.unit}"
        v = self.raw / self.fdef.scale
        return f"{v:g}{self.fdef.unit}"


def read(data, base: int, fdef: FieldDef) -> FieldValue:
    """在 data 的 base+fdef.offset 处读取一个字段。"""
    raw = struct.unpack_from("<" + fdef.fmt, data, base + fdef.offset)[0]
    return FieldValue(fdef, base + fdef.offset, raw)


def write_abs(buf: bytearray, fv: FieldValue, raw: int):
    """把新原始值写回镜像缓冲区的绝对偏移处。"""
    struct.pack_into("<" + fv.fdef.fmt, buf, fv.abs_offset, raw)
    fv.raw = raw
