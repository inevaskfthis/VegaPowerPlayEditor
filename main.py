"""AMD Vega 56/64 VBIOS 编辑器 — 入口

用法:
  python main.py                    启动图形界面
  python main.py file.rom           启动图形界面并载入镜像
  python main.py file.rom --dump    仅解析并打印全部参数(不启动界面)
  python main.py --diff A.rom B.rom 比较两个镜像的字节差异
"""
import argparse
import sys

from vbios.parser import VBIOSImage, ParseError
from vbios.ppt import PPT
from vbios.checksum import checksum_ok


def cli_dump(path):
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        img = VBIOSImage(data)
    except ParseError as e:
        print(f"解析失败: {e}")
        sys.exit(1)
    print(f"文件: {path}   大小: {len(data)} 字节   "
          f"声明镜像大小: {img.image_size} 字节")
    print(f"校验和: {'有效' if checksum_ok(data) else '无效'}")
    if img.pcir:
        p = img.pcir
        print(f"PCIR @0x{p['offset']:X}: 厂商 {p['vendor_id']:04X}  "
              f"设备 {p['device_id']:04X}  类别码 0x{p['class_code']:06X}")
    a = img.atom
    print(f"AtomBIOS @0x{a['offset']:X}: \"{a['name']}\"  配置 \"{a['config_name']}\"")
    print("\n数据表指针:")
    for k, v in img.tables.items():
        mark = "  <== PowerPlayInfo" if k == "PowerPlayInfo" else ""
        print(f"  {k:<28} @0x{v:05X}{mark}")
    if img.ppt_offset:
        ppt = PPT(img)
        for tab, rows in ppt.tabs.items():
            print(f"\n[{tab}]")
            for label, fv in rows:
                print(f"  {label:<26} @0x{fv.abs_offset:06X}  "
                      f"raw=0x{fv.raw:0{fv.size * 2}X}  {fv.display}")
        for iss in ppt.issues:
            print(f"! {iss}")
    for iss in img.issues:
        print(f"! {iss}")


def cli_diff(path_a, path_b):
    with open(path_a, "rb") as fh:
        a = fh.read()
    with open(path_b, "rb") as fh:
        b = fh.read()
    n = min(len(a), len(b))
    diffs = [(i, a[i], b[i]) for i in range(n) if a[i] != b[i]]
    print(f"A: {path_a} ({len(a)} 字节)")
    print(f"B: {path_b} ({len(b)} 字节)")
    if len(a) != len(b):
        print(f"! 文件长度不同:{len(a)} vs {len(b)}")
    print(f"共 {len(diffs)} 个字节不同\n")
    print("偏移       A     B")
    for off, x, y in diffs[:2000]:
        print(f"0x{off:06X}  0x{x:02X}  0x{y:02X}")
    if len(diffs) > 2000:
        print(f"... 其余 {len(diffs) - 2000} 处省略")


def main():
    ap = argparse.ArgumentParser(
        prog="vega-vbios-editor",
        description="AMD Vega 56/64 VBIOS 编辑器")
    ap.add_argument("file", nargs="?", help="VBIOS 镜像文件(.rom/.bin)")
    ap.add_argument("--dump", action="store_true",
                    help="仅解析并打印全部参数,不启动界面")
    ap.add_argument("--diff", nargs=2, metavar=("A", "B"),
                    help="比较两个镜像的字节差异")
    args = ap.parse_args()

    if args.diff:
        cli_diff(*args.diff)
        return
    if args.dump:
        if not args.file:
            ap.error("--dump 需要指定镜像文件")
        cli_dump(args.file)
        return

    from vbios.gui import EditorApp
    app = EditorApp(args.file)
    app.mainloop()


if __name__ == "__main__":
    main()
