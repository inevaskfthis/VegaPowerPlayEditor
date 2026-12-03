"""AMD Vega 56/64 VBIOS 编辑器 — 入口

用法:
  python main.py                       启动图形界面
  python main.py file.rom              启动图形界面并载入镜像
  python main.py file.rom --dump       仅解析并打印全部参数(不启动界面)
  python main.py --diff A.rom B.rom    比较两个镜像的字节差异

SPPT(注册表里的软 PowerPlay 表,不刷 ROM 的改动路线):
  python main.py --sppt-list                    列出显示适配器及是否已有 SPPT
  python main.py --sppt-dump 0003               解析注册表里的 SPPT 并打印参数
  python main.py --sppt-read 0003 out.bin       把 SPPT 导出成文件
  python main.py --sppt-write 0003 in.bin       把文件写回注册表的 SPPT
  python main.py --sppt-delete 0003             删除注册表中的 SPPT(回滚)
"""
import argparse
import sys

from vbios.parser import VBIOSImage, ParseError
from vbios.ppt import PPT, open_ppt
from vbios import sppt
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
        ppt = open_ppt(img)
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


# ---------------- SPPT(注册表软 PowerPlay 表) ----------------
def cli_sppt_list():
    try:
        items = sppt.enum_adapters()
    except sppt.SPPTError as e:
        print(f"失败: {e}")
        sys.exit(1)
    if not items:
        print("未找到显示适配器子项")
        return
    print(f"注册表路径: {sppt.FULL_PATH}\n")
    for a in items:
        flag = f"已有 SPPT {a.sppt_size} 字节" if a.has_sppt else "无 SPPT"
        print(f"[{a.key}]  {flag:<20}  {a.desc}")
        if a.hwid:
            print(f"        {a.hwid}")


def _sppt_read_or_die(adapter):
    try:
        blob = sppt.read_sppt(adapter)
    except sppt.SPPTError as e:
        print(f"读取失败: {e}")
        sys.exit(1)
    if blob is None:
        print(f"适配器 {adapter} 没有 {sppt.VALUE_NAME} 值。\n"
              "该卡尚未写入软 PP 表,驱动正在使用固件里的表。")
        sys.exit(1)
    return blob


def cli_sppt_dump(adapter):
    blob = _sppt_read_or_die(adapter)
    print(f"适配器 {adapter}   SPPT {len(blob)} 字节")
    for iss in sppt.check_blob(blob):
        print(f"! {iss}")
    ppt = open_ppt(sppt.SPPTImage(blob, adapter))
    for tab, rows in ppt.tabs.items():
        print(f"\n[{tab}]")
        for label, fv in rows:
            print(f"  {label:<26} @0x{fv.abs_offset:06X}  "
                  f"raw=0x{fv.raw:0{fv.size * 2}X}  {fv.display}")
    for iss in ppt.issues:
        print(f"! {iss}")


def cli_sppt_read(adapter, path):
    blob = _sppt_read_or_die(adapter)
    with open(path, "wb") as fh:
        fh.write(blob)
    print(f"已写出 {len(blob)} 字节 -> {path}")


def cli_sppt_write(adapter, path):
    with open(path, "rb") as fh:
        blob = fh.read()
    issues = sppt.check_blob(blob)
    for iss in issues:
        print(f"! {iss}")
    if issues:
        if input("自检未通过,仍要写入吗? [y/N] ").strip().lower() != "y":
            print("已取消")
            return
    try:
        sppt.write_sppt(adapter, blob)
    except sppt.SPPTError as e:
        print(f"写入失败: {e}\n(若权限不足,请用管理员身份运行)")
        sys.exit(1)
    print(f"已把 {len(blob)} 字节写入 {sppt.FULL_PATH}\\{adapter}\n"
          "重启(或禁用/启用显卡)后生效。")


def cli_sppt_delete(adapter):
    try:
        sppt.delete_sppt(adapter)
    except sppt.SPPTError as e:
        print(f"删除失败: {e}")
        sys.exit(1)
    print(f"已删除 {sppt.FULL_PATH}\\{adapter} 下的 {sppt.VALUE_NAME}\n"
          "重启后驱动回到固件默认表。")


def main():
    ap = argparse.ArgumentParser(
        prog="vega-vbios-editor",
        description="AMD Vega 56/64 VBIOS 编辑器")
    ap.add_argument("file", nargs="?", help="VBIOS 镜像文件(.rom/.bin)")
    ap.add_argument("--dump", action="store_true",
                    help="仅解析并打印全部参数,不启动界面")
    ap.add_argument("--diff", nargs=2, metavar=("A", "B"),
                    help="比较两个镜像的字节差异")
    ap.add_argument("--sppt-list", action="store_true",
                    help="列出显示适配器及是否已有 SPPT")
    ap.add_argument("--sppt-dump", metavar="ADAPTER",
                    help="解析并打印注册表里的 SPPT(如 0003)")
    ap.add_argument("--sppt-read", nargs=2, metavar=("ADAPTER", "OUT"),
                    help="把注册表 SPPT 导出成文件")
    ap.add_argument("--sppt-write", nargs=2, metavar=("ADAPTER", "IN"),
                    help="把文件写回注册表的 SPPT")
    ap.add_argument("--sppt-delete", metavar="ADAPTER",
                    help="删除注册表中的 SPPT(回滚到固件默认表)")
    args = ap.parse_args()

    if args.sppt_list:
        cli_sppt_list()
        return
    if args.sppt_dump:
        cli_sppt_dump(args.sppt_dump)
        return
    if args.sppt_read:
        cli_sppt_read(*args.sppt_read)
        return
    if args.sppt_write:
        cli_sppt_write(*args.sppt_write)
        return
    if args.sppt_delete:
        cli_sppt_delete(args.sppt_delete)
        return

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
