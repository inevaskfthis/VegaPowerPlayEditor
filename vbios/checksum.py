"""VBIOS 镜像校验和。

经典 PCI Option ROM 约定:镜像(按头部声明大小)所有字节之和 mod 256 == 0。
AMD/ATI VBIOS 中校验字节位于镜像偏移 0x21(与 Polaris BIOS Editor 等
社区工具一致)。对含 UEFI GOP 的镜像,该校验通常只覆盖整个镜像声明长度,
本实现按头部声明大小计算,与常见 mod 工具行为一致。
"""

CHECKSUM_OFFSET = 0x21


def image_size(data) -> int:
    """头部第 3 字节为镜像长度(单位 512 字节)。"""
    if len(data) < 3:
        return len(data)
    declared = data[2] * 512
    return min(declared, len(data)) if declared else len(data)


def checksum_ok(data) -> bool:
    size = image_size(data)
    if size == 0:
        return False
    return sum(data[:size]) % 256 == 0


def fix_checksum(buf: bytearray):
    """调整 0x21 处校验字节,使镜像字节和 mod 256 == 0。返回 (旧值, 新值)。"""
    size = image_size(buf)
    old = buf[CHECKSUM_OFFSET]
    buf[CHECKSUM_OFFSET] = 0
    buf[CHECKSUM_OFFSET] = (-sum(buf[:size])) % 256
    return old, buf[CHECKSUM_OFFSET]
