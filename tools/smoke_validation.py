# -*- coding: utf-8 -*-
"""参数页安全边界校验的回归测试（不需要真实弹窗）。

样本自动发现：从 tests/ 里挑第一份 Vega10 和第一份 Vega20，
缺失时跳过对应部分，不视为失败。
"""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import vbios.gui as g  # noqa: E402
from vbios.parser import VBIOSImage  # noqa: E402
from vbios.ppt import open_ppt  # noqa: E402
from vbios import tabs as T  # noqa: E402

LOG = []


class _Ask:
    """模拟 askstring 的返回值。"""
    value = ""


_ask = _Ask()


def _err(title, msg=None, **kw):
    LOG.append(("err", title, msg))


g.messagebox.showerror = _err
g.messagebox.showinfo = lambda *a, **k: LOG.append(("info", a[0] if a else ""))
g.messagebox.askyesno = lambda *a, **k: (LOG.append(("ask", a[0] if a else "")) or True)
g.simpledialog.askstring = lambda *a, **k: _ask.value


def find_sample(wanted):
    """wanted: 'PPT' (Vega10) 或 'Vega20PPT'。"""
    for p in sorted(glob.glob(os.path.join(ROOT, "tests", "vega*_sample.rom"))):
        try:
            img = VBIOSImage(open(p, "rb").read())
        except Exception:
            continue
        if not img.ppt_offset:
            continue
        if type(open_ppt(img)).__name__ == wanted:
            return p
    return None


def try_edit(app, fv, text):
    LOG.clear()
    _ask.value = text
    before = fv.raw
    ok = app._edit_field(fv)
    err = any(x[0] == "err" for x in LOG)
    return ok, err, before, fv.raw


fails = 0
skipped = []
app = g.EditorApp()
app.withdraw()
try:
    # ---------- Vega 10 ----------
    v10 = find_sample("PPT")
    if v10:
        print("=== Vega10 样本:", os.path.basename(v10))
        app.load(v10)
        vddc = app.ppt.tabs[T.TAB_VDDC][-1][1]
        print("  VDDC 末档 =", vddc.display, "scale=", vddc.fdef.scale)
        for val, expect_ok in [("1500", False), ("700", True), ("1100", True)]:
            ok, err, b, a = try_edit(app, vddc, val)
            print("    输入 %-5s -> ok=%-5s err=%-5s (%d -> %d)" % (val, ok, err, b, a))
            if ok != expect_ok:
                print("      !! 预期 %s" % expect_ok); fails += 1
        vddc.raw = 1200
        vm = app.ppt.find_header_field("vm_gfx")
        if vm:
            print("  电压模式 =", vm.display, "(枚举 0-2)")
            for val, expect_ok in [("5", False), ("1", True)]:
                ok, err, b, a = try_edit(app, vm, val)
                print("    输入 %-3s -> ok=%-5s err=%-5s (%d -> %d)" % (val, ok, err, b, a))
                if ok != expect_ok:
                    print("      !! 预期 %s" % expect_ok); fails += 1
    else:
        skipped.append("Vega10")

    # ---------- Vega 20 ----------
    v20 = find_sample("Vega20PPT")
    if v20:
        print("=== Vega20 样本:", os.path.basename(v20))
        app.load(v20)
        mv = app.ppt.find_table_field(T.TAB_VOLT_LIMITS, "MaxVoltageGfx")
        if mv:
            print("  MaxVoltageGfx =", mv.display, "raw=", mv.raw, "scale=", mv.fdef.scale)
            for val, expect_ok in [("2000", False), ("1200", True), ("500", False)]:
                ok, err, b, a = try_edit(app, mv, val)
                print("    输入 %-5s -> ok=%-5s err=%-5s (raw %d -> %d)" % (val, ok, err, b, a))
                if ok != expect_ok:
                    print("      !! 预期 %s" % expect_ok); fails += 1
        temp = app.ppt.tabs[T.TAB_THERMAL_LIMITS][0][1]
        ok, err, b, a = try_edit(app, temp, "200")
        print("  %s 输入 200 -> ok=%s (应拒绝)" % (temp.fdef.name, ok))
        if ok:
            fails += 1
    else:
        skipped.append("Vega20")

    if skipped:
        print("\n跳过（无样本）: %s" % ", ".join(skipped))
    print("\n%s" % ("ALL PASS" if fails == 0 else "FAILED %d 项" % fails))
finally:
    app.destroy()
sys.exit(0 if fails == 0 else 1)
