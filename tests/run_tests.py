"""自校验测试:构建合成 Vega56 VBIOS ROM,验证解析 / 编辑 / 校验和。

合成 ROM 采用与真实 Vega10 固件一致的结构:
紧凑 AtomBIOS 头(0x28,主数据表指针在 +0x20)+ 修正后的 Vega10 PPT 布局。

运行: python tests/run_tests.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vbios.parser import VBIOSImage, ParseError
from vbios.ppt import PPT
from vbios.checksum import fix_checksum, checksum_ok
from vbios.fields import write_abs

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "vega56_sample.rom")


def build_sample():
    img = bytearray(0x10000)
    img[0] = 0x55
    img[1] = 0xAA
    img[2] = 0x80  # 64KB

    # PCIR @0x100
    struct.pack_into("<H", img, 0x18, 0x100)
    img[0x100:0x104] = b"PCIR"
    struct.pack_into("<H", img, 0x104, 0x1002)
    struct.pack_into("<H", img, 0x106, 0x687F)  # Vega 10 XL/XT
    struct.pack_into("<H", img, 0x110, 0x80)
    img[0x114] = 0x00
    img[0x115] = 0x80

    # 紧凑 AtomBIOS 头 @0x200(大小 0x28,主数据表指针在 +0x20)
    struct.pack_into("<H", img, 0x48, 0x200)
    struct.pack_into("<H", img, 0x200, 0x28)
    img[0x202], img[0x203] = 2, 2
    img[0x204:0x208] = b"ATOM"
    struct.pack_into("<H", img, 0x20C, 0x2F0)   # config filename
    struct.pack_into("<H", img, 0x210, 0x2E0)   # name string
    img[0x2E0:0x2E0 + 16] = b"113-VEGA56-TEST\x00"
    img[0x2F0:0x2F0 + 11] = b"Vega56Test\x00"
    struct.pack_into("<H", img, 0x220, 0x300)   # +0x20: master data table

    # 主数据表 @0x300: 公共头 + 35 个 USHORT 指针
    struct.pack_into("<H", img, 0x300, 4 + 35 * 2)
    struct.pack_into("<H", img, 0x300 + 4 + 15 * 2, 0x400)  # PowerPlayInfo
    struct.pack_into("<H", img, 0x300 + 4 + 4 * 2, 0x800)   # FirmwareInfo
    struct.pack_into("<H", img, 0x300 + 4 + 22 * 2, 0x840)  # Object_Header
    struct.pack_into("<H", img, 0x300 + 4 + 33 * 2, 0x880)  # VoltageObjectInfo

    # ---------- Vega10 PPT @0x400 ----------
    p = 0x400
    struct.pack_into("<H", img, p + 0x00, 0x3C0)  # 公共头:整表大小
    img[p + 0x02], img[p + 0x03] = 8, 1
    img[p + 0x04] = 0                             # table revision
    struct.pack_into("<H", img, p + 0x05, 0x5C)   # 头结构大小
    struct.pack_into("<I", img, p + 0x07, 1920)   # golden pp id
    struct.pack_into("<I", img, p + 0x0B, 11514)  # golden rev
    struct.pack_into("<H", img, p + 0x0F, 27)     # format id
    struct.pack_into("<I", img, p + 0x11, 72)     # platform caps
    struct.pack_into("<I", img, p + 0x15, 240000) # max OD engine 2400MHz
    struct.pack_into("<I", img, p + 0x19, 150000) # max OD memory 1500MHz
    struct.pack_into("<H", img, p + 0x1D, 50)     # power control limit %
    struct.pack_into("<H", img, p + 0x1F, 8)      # ulv offset
    img[p + 0x2E] = 2                             # mp0 voltage mode
    img[p + 0x2F] = 1                             # dcef voltage mode
    # 19 个子表指针(+0x30 起)
    offs = [0x080, 0x100, 0x3A0, 0x200, 0x140, 0x180, 0x230, 0x0C0, 0x0E0,
            0x2C0, 0x000, 0x000, 0x360, 0x000, 0x0F0, 0x390, 0x280, 0x250,
            0x2B0]
    for i, v in enumerate(offs):
        struct.pack_into("<H", img, p + 0x30 + i * 2, v)

    # 电源状态表 @+0x080: rev2 count2,记录 14 字节
    s = p + 0x080
    img[s], img[s + 1] = 2, 2
    st = [(0, 0, 0, 0, 0, 0, 0x0008, 0, 0),
          (5, 0, 7, 0, 3, 0, 0x0005, 0, 0)]
    for i, (sh, sl, gh, gl, mh, ml, cl, cap, cl2) in enumerate(st):
        rb = s + 2 + i * 14
        img[rb + 0], img[rb + 1], img[rb + 2] = sh, sl, gh
        img[rb + 3], img[rb + 4], img[rb + 5] = gl, mh, ml
        struct.pack_into("<H", img, rb + 6, cl)
        struct.pack_into("<I", img, rb + 8, cap)
        struct.pack_into("<H", img, rb + 12, cl2)

    # 风扇表 @+0x100(32 字节)
    f = p + 0x100
    img[f] = 0x0B
    fan = [4836, 3200, 3200, 75, 30, 852, 400, 400, 400, 400, 400, 400, 400]
    for i, v in enumerate(fan):
        struct.pack_into("<H", img, f + 1 + i * 2, v)
    img[f + 0x1B] = 1                             # zero rpm enable
    struct.pack_into("<H", img, f + 0x1C, 40)     # stop temp
    struct.pack_into("<H", img, f + 0x1E, 50)     # start temp

    # 热控制器 @+0x3A0
    t = p + 0x3A0
    img[t], img[t + 1] = 1, 0x18

    # SOCCLK @+0x200: rev0 count6,5 字节记录
    c = p + 0x200
    img[c], img[c + 1] = 0, 6
    for i, (mhz, vdd) in enumerate([(600, 0), (720, 1), (846, 2), (960, 3),
                                    (1028, 5), (1107, 7)]):
        struct.pack_into("<I", img, c + 2 + i * 5, mhz * 100)
        img[c + 2 + i * 5 + 4] = vdd

    # MCLK @+0x140: rev1 count4,7 字节记录
    m = p + 0x140
    img[m], img[m + 1] = 1, 4
    for i, mhz in enumerate([167, 500, 700, 800]):
        rb = m + 2 + i * 7
        struct.pack_into("<I", img, rb, mhz * 100)
        img[rb + 4], img[rb + 5], img[rb + 6] = i, 0, 0

    # GFXCLK @+0x180: rev1 count8,13 字节记录
    g = p + 0x180
    img[g], img[g + 1] = 1, 8
    sclk = [852, 991, 1138, 1269, 1312, 1474, 1538, 1590]
    for i, mhz in enumerate(sclk):
        rb = g + 2 + i * 13
        struct.pack_into("<I", img, rb, mhz * 100)
        img[rb + 4] = i
        struct.pack_into("<I", img, rb + 9, 1 if i >= 5 else 0)

    # DCEFCLK @+0x230: rev0 count4
    dc = p + 0x230
    img[dc], img[dc + 1] = 0, 4
    for i, mhz in enumerate([600, 720, 846, 900]):
        struct.pack_into("<I", img, dc + 2 + i * 5, mhz * 100)
        img[dc + 2 + i * 5 + 4] = 0

    # VDDC 电压表 @+0x0C0: rev1 count8
    v = p + 0x0C0
    img[v], img[v + 1] = 1, 8
    for i, mv in enumerate([800, 900, 950, 1000, 1050, 1100, 1150, 1200]):
        struct.pack_into("<H", img, v + 2 + i * 2, mv)

    # 显存电压表 @+0x0E0: rev1 count1,1250mV
    vm = p + 0x0E0
    img[vm], img[vm + 1] = 1, 1
    struct.pack_into("<H", img, vm + 2, 1250)

    # VDDCI 电压表 @+0x0F0: rev1 count1,900mV
    vc = p + 0x0F0
    img[vc], img[vc + 1] = 1, 1
    struct.pack_into("<H", img, vc + 2, 900)

    # MM 依赖表 @+0x2C0: rev1 count8,17 字节记录
    mm = p + 0x2C0
    img[mm], img[mm + 1] = 1, 8
    for i in range(8):
        rb = mm + 2 + i * 17
        img[rb] = i
        for j, mhz in enumerate([342 + i * 50, 464 + i * 50, 600, 500]):
            struct.pack_into("<I", img, rb + 1 + j * 4, mhz * 100)

    # PowerTune @+0x360
    pt = p + 0x360
    img[pt] = 7
    ptv = [220, 220, 220, 190, 200, 91, 105, 74, 74, 95, 105, 105, 100, 64]
    for i, val in enumerate(ptv):
        struct.pack_into("<H", img, pt + 1 + i * 2, val)
    img[pt + 0x1D:pt + 0x21] = bytes([0x90, 0x92, 0x97, 0x60])
    struct.pack_into("<H", img, pt + 0x27, 110)

    # PCIe @+0x390
    pc = p + 0x390
    img[pc], img[pc + 1] = 2, 2

    # DISPCLK @+0x250 / PIXCLK @+0x280 / PHYCLK @+0x2B0
    for base, vals in ((0x250, [282, 515, 685, 800, 900, 1029, 1107, 1200]),
                       (0x280, [147, 241, 342, 483, 533, 938, 1042, 1075]),
                       (0x2B0, [810])):
        b = p + base
        img[b], img[b + 1] = 0, len(vals)
        for i, mhz in enumerate(vals):
            struct.pack_into("<I", img, b + 2 + i * 5, mhz * 100)
            img[b + 2 + i * 5 + 4] = min(i, 7)

    fix_checksum(img)
    return bytes(img)


def main():
    # 1. 构建并保存样本 ROM
    raw = build_sample()
    with open(SAMPLE, "wb") as fh:
        fh.write(raw)
    assert checksum_ok(raw), "样本 ROM 校验和应为有效"

    # 2. 解析
    img = VBIOSImage(raw)
    assert img.pcir["vendor_id"] == 0x1002
    assert img.pcir["device_id"] == 0x687F
    assert img.atom["name"] == "113-VEGA56-TEST"
    assert img.ppt_offset == 0x400

    ppt = PPT(img)
    assert not ppt.issues, f"PPT 解析出现警告: {ppt.issues}"
    expected_tabs = {
        "PPT 基本信息", "电源状态表", "核心时钟 (GFXCLK)", "SOCCLK",
        "显存时钟 (MCLK)", "DCEFCLK", "DISPCLK", "PIXCLK", "PHYCLK",
        "VDDC 电压查找表", "显存电压查找表 (VDDMem)", "VDDCI 电压查找表",
        "MM 依赖表", "风扇控制", "功耗 / PowerTune", "热控制器 (原始)",
        "PCIe 表 (原始)"}
    assert set(ppt.tabs) == expected_tabs, set(ppt.tabs) ^ expected_tabs

    gfx = ppt.tabs["核心时钟 (GFXCLK)"]
    assert len(gfx) == 8 * 5
    assert gfx[0][1].raw == 852 * 100 and gfx[0][1].display == "852 MHz"
    assert gfx[35][1].raw == 1590 * 100  # 记录 7 时钟

    mclk = ppt.tabs["显存时钟 (MCLK)"]
    assert len(mclk) == 4 * 4
    assert mclk[12][1].raw == 800 * 100  # 记录 3 时钟

    vddc = ppt.tabs["VDDC 电压查找表"]
    assert len(vddc) == 8 and vddc[0][1].raw == 800 and vddc[7][1].raw == 1200

    fan = dict(ppt.tabs["风扇控制"])
    assert fan["目标温度"].raw == 75
    assert fan["最大转速"].raw == 3200
    assert fan["目标核心时钟"].raw == 852
    assert fan["零转速使能"].raw == 1

    pt = dict(ppt.tabs["功耗 / PowerTune"])
    assert pt["插槽功耗限制"].raw == 220
    assert pt["HotSpot 温度限制"].raw == 105

    state = ppt.tabs["电源状态表"]
    assert len(state) == 2 * 9

    header = dict(ppt.tabs["PPT 基本信息"])
    assert header["最大 OD 核心时钟"].display == "2400 MHz"
    assert header["最大 OD 显存时钟"].display == "1500 MHz"

    # 3. 编辑回写 + 校验和修复
    mod = VBIOSImage(raw)
    ppt2 = PPT(mod)
    fv = ppt2.tabs["核心时钟 (GFXCLK)"][35][1]  # 记录 7 时钟
    write_abs(mod.data, fv, 1700 * 100)
    assert struct.unpack_from("<I", mod.data, fv.abs_offset)[0] == 170000
    assert not checksum_ok(mod.data), "编辑后校验和应失效"
    fix_checksum(mod.data)
    assert checksum_ok(mod.data), "修复后校验和应有效"
    diffs = [i for i in range(len(raw)) if raw[i] != mod.data[i]]
    assert len(diffs) >= 2 and 0x21 in diffs

    # 4. 非法镜像应被拒绝
    try:
        VBIOSImage(b"\x00" * 1024)
        raise AssertionError("非法镜像未被拒绝")
    except ParseError:
        pass

    print("ALL TESTS PASSED")
    print(f"样本 ROM: {SAMPLE}")


if __name__ == "__main__":
    main()
