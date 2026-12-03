# -*- coding: utf-8 -*-
"""GUI 冒烟测试：自动发现 tests/ 下的样本，逐个载入并检查控件与单位显示。

样本缺失时直接跳过（真实固件不入库，见 .gitignore），不视为失败。
"""
import glob
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from vbios.gui import EditorApp  # noqa: E402


def find_samples():
    return sorted(glob.glob(os.path.join(ROOT, "tests", "vega*_sample.rom")))


paths = find_samples()
if not paths:
    print("未找到样本（tests/vega*_sample.rom），跳过 GUI 冒烟测试。")
    sys.exit(0)

print("发现 %d 份样本" % len(paths))
app = EditorApp()
app.withdraw()
try:
    for path in paths:
        tag = os.path.basename(path)
        print("=" * 60)
        print(tag)
        app.load(path)
        app.update_idletasks()
        print("  标签页 %d 个" % len(app.nb.tabs()))
        print("  解析器:", type(app.ppt).__name__, " issues:", app.ppt.issues or "无")
        print("  当前核心:", app.qt_gfx_cur.get())
        print("  当前显存:", app.qt_mem_cur.get())
        print("  功耗墙  :", app.qt_socket_cur.get())
        print("  电压上限:", app.qt_vddc_cur.get())
        print("  OD 控件 :", "无(未找到)" if app.qt_odgfx_entry is None else "可用")
        assert "MHz" in app.qt_gfx_cur.get()
        if app.qt_socket_entry is not None:
            app.qt_socket_entry.delete(0, "end")
            app.qt_socket_entry.insert(0, "260")
            import tkinter.messagebox as mb
            mb.showinfo = lambda *a, **k: None
            mb.askyesno = lambda *a, **k: True
            app._apply_power("socket")
            print("  写 260W ->", app.qt_socket_fv.raw, "W")
            assert app.qt_socket_fv.raw == 260
    print("\nSMOKE OK")
except Exception:
    traceback.print_exc()
    print("\nSMOKE FAILED")
    sys.exit(1)
finally:
    app.destroy()
