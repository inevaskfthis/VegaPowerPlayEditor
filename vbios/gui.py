"""Tkinter 图形界面:参数标签页 + 十六进制查看器 + 导出/差异报告"""
import os
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox

from .parser import VBIOSImage, ParseError
from .ppt import PPT, open_ppt
from . import tabs as T
from . import sppt
from .fields import write_abs, FMT_SIZE
from .checksum import checksum_ok, fix_checksum

PAGE_SIZE = 0x800


class EditorApp(tk.Tk):
    def __init__(self, path=None):
        super().__init__()
        self.title("AMD Vega 56/64 VBIOS 编辑器")
        self.geometry("1180x780")
        self.img = None
        self.ppt = None
        self.original = None
        self.path = None
        self.modified = set()
        self.fv_map = {}
        self.hex_page = 0
        # 简易调节页字段引用(未载入 PP 表时为 None,避免按钮回调取属性报错)
        self.qt_socket_fv = None
        self.qt_pcl_fv = None
        # 数据源:'rom' = VBIOS 镜像文件,'sppt' = 注册表里的软 PP 表
        self.source_kind = "rom"
        self.adapter = None
        self._build_menu()
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        self.status_var = tk.StringVar(
            value="就绪 — 通过「文件 → 打开」载入 VBIOS 镜像")
        ttk.Label(self, textvariable=self.status_var, anchor="w",
                  relief="sunken", padding=(6, 2)).pack(fill="x", side="bottom")
        self._add_welcome_tab()
        if path:
            self.load(path)

    # ---------------- 菜单 ----------------
    def _build_menu(self):
        m = tk.Menu(self)
        fm = tk.Menu(m, tearoff=0)
        fm.add_command(label="打开…", accelerator="Ctrl+O", command=self.open_dialog)
        fm.add_separator()
        fm.add_command(label="从注册表载入 SPPT…", command=self.load_sppt)
        fm.add_command(label="从文件载入 PP 表 (.bin)…", command=self.load_pp_bin)
        fm.add_separator()
        fm.add_command(label="导出 PP 表二进制 (.bin)…", command=self.export_pp_bin)
        fm.add_command(label="另存为镜像…", accelerator="Ctrl+S",
                       command=self.save_as)
        fm.add_separator()
        fm.add_command(label="退出", command=self.destroy)
        m.add_cascade(label="文件", menu=fm)
        tm = tk.Menu(m, tearoff=0)
        tm.add_command(label="修复校验和", command=self.tool_fix_checksum)
        tm.add_command(label="重新解析", command=self.tool_reparse)
        tm.add_command(label="与原始镜像字节差异", command=self.tool_diff)
        tm.add_separator()
        tm.add_command(label="导出 SPPT 注册表文件 (.reg)…",
                       command=self.tool_export_sppt)
        tm.add_command(label="写入 SPPT 到注册表…", command=self.tool_write_sppt)
        tm.add_command(label="与注册表 SPPT 对比…", command=self.tool_compare_sppt)
        tm.add_command(label="删除注册表中的 SPPT…", command=self.tool_delete_sppt)
        m.add_cascade(label="工具", menu=tm)
        hm = tk.Menu(m, tearoff=0)
        hm.add_command(label="关于", command=self._about)
        m.add_cascade(label="帮助", menu=hm)
        self.config(menu=m)
        self.bind("<Control-o>", lambda e: self.open_dialog())
        self.bind("<Control-s>", lambda e: self.save_as())

    def _about(self):
        messagebox.showinfo(
            "关于",
            "AMD Vega 56/64 VBIOS 编辑器 v0.1\n\n"
            "解析 PCI ROM / PCIR / AtomBIOS 头与 Vega10 PowerPlay 表,\n"
            "支持核心/显存时钟、电压、功耗与风扇参数的查看和编辑。\n\n"
            "警告:刷写修改后的 VBIOS 可能导致显卡无法启动,\n"
            "请务必先备份原始固件。", parent=self)

    # ---------------- 文件载入 ----------------
    def open_dialog(self):
        p = filedialog.askopenfilename(
            filetypes=[("VBIOS 镜像", "*.rom *.bin"), ("所有文件", "*.*")])
        if p:
            self.load(p)

    def load(self, path):
        with open(path, "rb") as fh:
            data = fh.read()
        try:
            img = VBIOSImage(data)
        except ParseError as e:
            messagebox.showerror("解析失败", str(e), parent=self)
            return
        self.img = img
        self.path = path
        self.original = bytes(data)
        self.source_kind = "rom"
        self.modified.clear()
        self.hex_page = 0
        self.ppt = open_ppt(img) if img.ppt_offset else None
        self._populate()
        self._update_status()

    # ---------------- 标签页 ----------------
    def _populate(self):
        for tab in self.nb.tabs():
            self.nb.forget(tab)
        self.fv_map.clear()
        self._add_overview_tab()
        self._add_quick_tune_tab()
        self._add_stage_tune_tab()
        if self.ppt and self.ppt.tabs:
            for ti, (title, rows) in enumerate(self.ppt.tabs.items()):
                self._add_group_tab(title, rows, f"p{ti}_")
        self._add_hex_tab()

    def _add_welcome_tab(self):
        fr = ttk.Frame(self.nb)
        self.nb.add(fr, text=T.TAB_WELCOME)
        txt = ("AMD Vega 56/64 VBIOS 编辑器\n\n"
               "1. 文件 → 打开,载入显卡 VBIOS 镜像(.rom / .bin)\n"
               "   (或「文件 → 从注册表载入 SPPT」直接读驱动正在用的软 PP 表)\n"
               "2. 「★ 简易调节」页直接输入最高频率、电压极限、功耗限制,一键应用\n"
               "3. 「★ 档位调节」页逐档查看和修改核心频率、显存频率与电压\n"
               "   (也可在各参数标签页双击单元格做更细的编辑)\n"
               "4. 「十六进制」页按偏移核对原始字节,PPT 区域高亮显示\n"
               "5. 文件 → 另存为 导出新镜像,保存时自动生成字节差异报告\n"
               "6. 想不刷 ROM 就让改动生效:\n"
               "   「文件 → 从注册表载入 SPPT」读出现有软 PP 表 → 改 →\n"
               "   「工具 → 写入 SPPT 到注册表」写回(或用「导出 SPPT」生成 .reg)\n\n"
               "解析对象:PCI ROM 头、PCIR、AtomBIOS 头、主数据表、\n"
               "Vega10 PowerPlay 表(电源状态表、SCLK/MCLK 依赖表、\n"
               "VDDC/VDDGFX 电压查找表、风扇表、PowerTune 表)。\n\n"
               "⚠ 刷写修改后的 VBIOS 存在变砖风险,请先备份原始固件。")
        ttk.Label(fr, text=txt, justify="left", padding=16).pack(anchor="nw")

    def _add_overview_tab(self):
        fr = ttk.Frame(self.nb)
        self.nb.add(fr, text=T.TAB_OVERVIEW)
        tree = ttk.Treeview(fr, columns=("item", "value"), show="headings")
        tree.heading("item", text="项目")
        tree.heading("value", text="值")
        tree.column("item", width=260)
        tree.column("value", width=780)
        tree.pack(fill="both", expand=True)
        img = self.img
        is_sppt = self.source_kind == "sppt"
        is_file = is_sppt and getattr(img, "origin", "registry") == "file"
        rows = [
            ("数据源", "PP 表文件(.bin)" if is_file
                       else (f"注册表 SPPT(适配器 {self.adapter})" if is_sppt
                             else "VBIOS 镜像文件")),
            ("来源", img.origin_name if is_file
                     else (f"{sppt.FULL_PATH}\\{self.adapter}" if is_sppt
                           else (self.path or ""))),
            ("数据大小", f"{len(img.data)} 字节"),
        ]
        if not is_sppt:
            rows += [
                ("头部声明镜像大小", f"{img.image_size} 字节"),
                ("校验和", "有效" if checksum_ok(img.data)
                 else "无效(保存时可自动修复)"),
            ]
        if img.pcir:
            p = img.pcir
            rows += [
                ("PCIR 偏移", f"0x{p['offset']:X}"),
                ("厂商 ID : 设备 ID", f"{p['vendor_id']:04X}:{p['device_id']:04X}"),
                ("类别码", f"0x{p['class_code']:06X}"),
                ("代码类型", {0: "x86 BIOS", 3: "UEFI"}.get(
                    p["code_type"], str(p["code_type"]))),
                ("最后一个镜像", "是" if p["last_image"] else "否"),
            ]
        a = img.atom
        if is_file:
            rows += [("固件名称", a["name"]),
                     ("PP 表基址", f"0x{img.ppt_offset:X}(文件即整块表)")]
        elif is_sppt:
            rows += [
                ("固件名称", a["name"]),
                ("PP 表基址", f"0x{img.ppt_offset:X}(SPPT 即整块数据)"),
            ]
        else:
            rows += [
                ("AtomBIOS 头偏移", f"0x{a['offset']:X}"),
                ("结构大小 / 修订",
                 f"{a['structure_size']} 字节,格式 v{a['format_rev']},"
                 f"内容 v{a['content_rev']}"),
                ("固件名称", a["name"]),
                ("配置文件名", a["config_name"]),
                ("主数据表偏移", f"0x{a['data_tables']:X}"),
                ("PowerPlayInfo 表",
                 f"0x{img.ppt_offset:X}" if img.ppt_offset else "未找到"),
            ]
        for name, off in img.tables.items():
            rows.append((f"数据表 · {name}", f"@0x{off:X}"))
        issues = img.issues + (self.ppt.issues if self.ppt else [])
        for iss in issues:
            rows.append(("! 警告", iss))
        for r in rows:
            tree.insert("", "end", values=r)

    # ---------------- 简易调节页 ----------------
    def _add_quick_tune_tab(self):
        fr = ttk.Frame(self.nb)
        self.nb.add(fr, text=T.TAB_QUICK)
        if not self.ppt or not self.ppt.tabs:
            ttk.Label(fr, text="未找到 PowerPlay 表,无法使用简易调节。",
                      foreground="#C00", padding=16).pack(anchor="nw")
            return
        ppt = self.ppt
        gfx = ppt.gfxclk_max_fv()
        mem = ppt.mclk_max_fv()
        od_gfx = ppt.od_gfx_fv()
        od_mem = ppt.od_mem_fv()
        vddc = ppt.vddc_max_fv()
        if not gfx or not mem:
            ttk.Label(
                fr,
                text="未能定位核心/显存最高档时钟字段。\n"
                     "请检查「概览」页的警告,或在详细参数页核对 GFXCLK/MCLK 表。",
                foreground="#C00", padding=16, justify="left").pack(anchor="nw")
            return

        gfx_n = ppt.record_count(T.TAB_GFXCLK)
        mem_n = ppt.record_count(T.TAB_MCLK)
        body = ttk.Frame(fr, padding=22)
        body.pack(anchor="nw", fill="x")

        ttk.Label(body, text="一键调节核心与显存最高频率",
                  font=("", 15, "bold")).grid(
            row=0, column=0, columnspan=5, sticky="w", pady=(0, 4))
        ttk.Label(body, text=f"固件:{self.img.atom['name']}",
                  foreground="#666").grid(
            row=1, column=0, columnspan=5, sticky="w", pady=(0, 14))

        # ---- 核心最高频率 ----
        ttk.Label(body, text="核心最高频率",
                  font=("", 11, "bold")).grid(
            row=2, column=0, columnspan=5, sticky="w", pady=(8, 2))
        self.qt_gfx_cur = tk.StringVar(
            value=f"{gfx.raw / (gfx.fdef.scale or 1):g} MHz   (GFXCLK 表第 {gfx_n - 1} 档 / 共 {gfx_n} 档)")
        ttk.Label(body, text="当前:").grid(row=3, column=0, sticky="w", padx=(8, 0))
        ttk.Label(body, textvariable=self.qt_gfx_cur).grid(
            row=3, column=1, columnspan=2, sticky="w")
        ttk.Label(body, text="新值(MHz):").grid(row=3, column=2, sticky="e", padx=(20, 4))
        self.qt_gfx_entry = ttk.Entry(body, width=10)
        self.qt_gfx_entry.grid(row=3, column=3, sticky="w")
        ttk.Button(body, text="应用",
                   command=lambda: self._apply_max("gfx")).grid(
            row=3, column=4, padx=8)

        # ---- 显存最高频率 ----
        ttk.Label(body, text="显存最高频率",
                  font=("", 11, "bold")).grid(
            row=4, column=0, columnspan=5, sticky="w", pady=(14, 2))
        self.qt_mem_cur = tk.StringVar(
            value=f"{mem.raw / (mem.fdef.scale or 1):g} MHz   (MCLK 表第 {mem_n - 1} 档 / 共 {mem_n} 档)")
        ttk.Label(body, text="当前:").grid(row=5, column=0, sticky="w", padx=(8, 0))
        ttk.Label(body, textvariable=self.qt_mem_cur).grid(
            row=5, column=1, columnspan=2, sticky="w")
        ttk.Label(body, text="新值(MHz):").grid(row=5, column=2, sticky="e", padx=(20, 4))
        self.qt_mem_entry = ttk.Entry(body, width=10)
        self.qt_mem_entry.grid(row=5, column=3, sticky="w")
        ttk.Button(body, text="应用",
                   command=lambda: self._apply_max("mem")).grid(
            row=5, column=4, padx=8)

        # ---- 软超频上限 ----
        ttk.Separator(body, orient="horizontal").grid(
            row=6, column=0, columnspan=5, sticky="ew", pady=16)
        ttk.Label(body, text="软超频上限 (WattMan / 驱动里可手动拉到的最大值)",
                  font=("", 11, "bold")).grid(
            row=7, column=0, columnspan=5, sticky="w", pady=(0, 2))

        if od_gfx:
            self.qt_odgfx_cur = tk.StringVar(
                value=f"{od_gfx.raw / (od_gfx.fdef.scale or 1):g} MHz")
            ttk.Label(body, text="核心 OD 上限:").grid(row=8, column=0, sticky="w", padx=(8, 0))
            ttk.Label(body, textvariable=self.qt_odgfx_cur).grid(
                row=8, column=1, sticky="w")
            ttk.Label(body, text="新值(MHz):").grid(row=8, column=2, sticky="e", padx=(20, 4))
            self.qt_odgfx_entry = ttk.Entry(body, width=10)
            self.qt_odgfx_entry.grid(row=8, column=3, sticky="w")
            ttk.Button(body, text="应用",
                       command=lambda: self._apply_od("gfx")).grid(
                row=8, column=4, padx=8)
        else:
            self.qt_odgfx_cur = tk.StringVar(value="未找到")
            self.qt_odgfx_entry = None
            ttk.Label(body, text="核心 OD 上限:未找到该字段").grid(
                row=8, column=0, columnspan=2, sticky="w", padx=(8, 0))

        if od_mem:
            self.qt_odmem_cur = tk.StringVar(
                value=f"{od_mem.raw / (od_mem.fdef.scale or 1):g} MHz")
            ttk.Label(body, text="显存 OD 上限:").grid(row=9, column=0, sticky="w", padx=(8, 0))
            ttk.Label(body, textvariable=self.qt_odmem_cur).grid(
                row=9, column=1, sticky="w")
            ttk.Label(body, text="新值(MHz):").grid(row=9, column=2, sticky="e", padx=(20, 4))
            self.qt_odmem_entry = ttk.Entry(body, width=10)
            self.qt_odmem_entry.grid(row=9, column=3, sticky="w")
            ttk.Button(body, text="应用",
                       command=lambda: self._apply_od("mem")).grid(
                row=9, column=4, padx=8)
        else:
            self.qt_odmem_cur = tk.StringVar(value="未找到")
            self.qt_odmem_entry = None
            ttk.Label(body, text="显存 OD 上限:未找到该字段").grid(
                row=9, column=0, columnspan=2, sticky="w", padx=(8, 0))

        # ---- 软超电压极限 ----
        ttk.Separator(body, orient="horizontal").grid(
            row=10, column=0, columnspan=5, sticky="ew", pady=16)
        ttk.Label(body, text="软超电压极限 (核心最高电压天花板)",
                  font=("", 11, "bold")).grid(
            row=11, column=0, columnspan=5, sticky="w", pady=(0, 2))

        vddc_n = ppt.record_count(T.TAB_VDDC) if vddc else 0
        if vddc:
            self.qt_vddc_cur = tk.StringVar(
                value=(f"{vddc.raw / (vddc.fdef.scale or 1):g} mV   "
                   + (f"(VDDC 表第 {vddc_n - 1} 档 / 共 {vddc_n} 档)"
                      if vddc_n else "(Vega20 无逐档表,此为 MaxVoltageGfx)")))
            ttk.Label(body, text="核心电压极限:").grid(
                row=12, column=0, sticky="w", padx=(8, 0))
            ttk.Label(body, textvariable=self.qt_vddc_cur).grid(
                row=12, column=1, columnspan=2, sticky="w")
            ttk.Label(body, text="新值(mV):").grid(
                row=12, column=2, sticky="e", padx=(20, 4))
            self.qt_vddc_entry = ttk.Entry(body, width=10)
            self.qt_vddc_entry.grid(row=12, column=3, sticky="w")
            ttk.Button(body, text="应用",
                       command=self._apply_vddc).grid(
                row=12, column=4, padx=8)
        else:
            self.qt_vddc_cur = tk.StringVar(value="未找到")
            self.qt_vddc_entry = None
            ttk.Label(body, text="核心电压极限:未找到 VDDC 电压表").grid(
                row=12, column=0, columnspan=2, sticky="w", padx=(8, 0))

        # ---- 联动选项 ----
        self.qt_link = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            body,
            text="修改最高频率时自动上调软超频上限(推荐:否则驱动里拉不到新频率)",
            variable=self.qt_link).grid(
            row=13, column=0, columnspan=5, sticky="w", pady=(12, 4))

        # ---- 功耗限制 ----
        ttk.Separator(body, orient="horizontal").grid(
            row=14, column=0, columnspan=5, sticky="ew", pady=16)
        ttk.Label(body, text="功耗限制 (整卡功耗墙 / WattMan 功耗滑块上限)",
                  font=("", 11, "bold")).grid(
            row=15, column=0, columnspan=5, sticky="w", pady=(0, 2))

        socket_pwr = ppt.socket_power_fv()
        pcl = ppt.pcl_fv()

        if socket_pwr:
            self.qt_socket_cur = tk.StringVar(
                value=f"{socket_pwr.raw} W   (PowerTune 插槽功耗限制)")
            ttk.Label(body, text="功耗限制:").grid(
                row=16, column=0, sticky="w", padx=(8, 0))
            ttk.Label(body, textvariable=self.qt_socket_cur).grid(
                row=16, column=1, columnspan=2, sticky="w")
            ttk.Label(body, text="新值(W):").grid(
                row=16, column=2, sticky="e", padx=(20, 4))
            self.qt_socket_entry = ttk.Entry(body, width=10)
            self.qt_socket_entry.grid(row=16, column=3, sticky="w")
            ttk.Button(body, text="应用",
                       command=lambda: self._apply_power("socket")).grid(
                row=16, column=4, padx=8)
        else:
            self.qt_socket_cur = tk.StringVar(value="未找到")
            self.qt_socket_entry = None
            ttk.Label(body, text="功耗限制:未找到 PowerTune 表").grid(
                row=16, column=0, columnspan=2, sticky="w", padx=(8, 0))

        if pcl:
            self.qt_pcl_cur = tk.StringVar(
                value=f"{pcl.raw} %   (出厂默认 50 = 滑块最多 +50%)")
            ttk.Label(body, text="OD 最大功耗限制:").grid(
                row=17, column=0, sticky="w", padx=(8, 0))
            ttk.Label(body, textvariable=self.qt_pcl_cur).grid(
                row=17, column=1, columnspan=2, sticky="w")
            ttk.Label(body, text="新值(%):").grid(
                row=17, column=2, sticky="e", padx=(20, 4))
            self.qt_pcl_entry = ttk.Entry(body, width=10)
            self.qt_pcl_entry.grid(row=17, column=3, sticky="w")
            ttk.Button(body, text="应用",
                       command=lambda: self._apply_power("pcl")).grid(
                row=17, column=4, padx=8)
        else:
            self.qt_pcl_cur = tk.StringVar(value="未找到")
            self.qt_pcl_entry = None
            ttk.Label(body, text="OD 最大功耗限制:未找到该字段").grid(
                row=17, column=0, columnspan=2, sticky="w", padx=(8, 0))

        # ---- 说明 ----
        ttk.Label(body, text=(
            "说明:\n"
            "  · 核心最高频率 = GFXCLK 依赖表最高档时钟,显卡 boost 到的最高值\n"
            "  · 显存最高频率 = MCLK 依赖表最高档时钟,显存运行的最高值\n"
            "  · 软超频上限 = 驱动/WattMan 允许用户手动超到的最大值\n"
            "  · 核心电压极限 = VDDC 电压查找表最高档,决定最高频率档的电压天花板\n"
            "  · 功耗限制 = PowerTune 插槽功耗限制,整卡功耗墙(W)\n"
            "  · OD 最大功耗限制 = PPT 头的功耗控制上限,WattMan 功耗滑块能上浮的百分比\n"
            "    例:50 = 滑块可在出厂功耗墙基础上 +50%;改成 100 则可翻倍\n"
            "  · 刷写改过的 ROM 会被 Vega 卡端签名校验拒绝(黑屏),此时请用\n"
            "    「工具 → 导出 SPPT 注册表文件」把改好的 PP 表交给驱动覆盖\n"
            "  · 修改后请用「文件 → 另存为」保存,保存时自动修复校验和并生成差异报告\n"
            "  ⚠ 超频有风险,建议每次小幅调整(频率 20-50 MHz / 电压 10-20 mV / 功耗 10-20 W)\n"
            "     并充分测试稳定性"
        ), justify="left", foreground="#666").grid(
            row=18, column=0, columnspan=5, sticky="w", pady=(14, 0))

        # 保存当前字段引用,应用时使用
        self.qt_gfx_fv = gfx
        self.qt_mem_fv = mem
        self.qt_odgfx_fv = od_gfx
        self.qt_odmem_fv = od_mem
        self.qt_vddc_fv = vddc
        self.qt_socket_fv = socket_pwr
        self.qt_pcl_fv = pcl

    # 简易调节:解析输入的 MHz 值,按字段 scale 换算成原始值,失败返回 None
    def _parse_mhz(self, entry, lo, hi, name, scale=100):
        if entry is None:
            messagebox.showerror("不可用", f"{name} 字段不可用", parent=self)
            return None
        s = entry.get().strip()
        if not s:
            messagebox.showerror("输入为空", f"请输入 {name}", parent=self)
            return None
        try:
            v = float(s)
        except ValueError:
            messagebox.showerror("无效输入", f"{name} 必须是数字(单位 MHz)", parent=self)
            return None
        if not lo <= v <= hi:
            messagebox.showerror(
                "超出范围",
                f"{name} 必须在 {lo}-{hi} MHz 之间\n"
                f"(你输入的是 {v:g} MHz)", parent=self)
            return None
        return int(round(v * (scale or 1)))

    def _apply_max(self, which):
        if which == "gfx":
            fv = self.qt_gfx_fv
            entry = self.qt_gfx_entry
            cur_var = self.qt_gfx_cur
            name = "核心最高频率"
            lo, hi = 400, 2200
            od_fv = self.qt_odgfx_fv
            od_var = self.qt_odmem_cur if False else self.qt_odgfx_cur
        else:
            fv = self.qt_mem_fv
            entry = self.qt_mem_entry
            cur_var = self.qt_mem_cur
            name = "显存最高频率"
            lo, hi = 400, 1600
            od_fv = self.qt_odmem_fv
            od_var = self.qt_odmem_cur
        scale = fv.fdef.scale or 1
        raw = self._parse_mhz(entry, lo, hi, name, scale)
        if raw is None:
            return
        old = fv.raw
        write_abs(self.img.data, fv, raw)
        self.modified.add(fv.abs_offset)
        gfx_n = self.ppt.record_count(T.TAB_GFXCLK) if which == "gfx" else self.ppt.record_count(T.TAB_MCLK)
        cur_var.set(
            f"{raw / scale:g} MHz   (GFXCLK 表第 {gfx_n - 1} 档 / 共 {gfx_n} 档)"
            if which == "gfx" else
            f"{raw / scale:g} MHz   (MCLK 表第 {gfx_n - 1} 档 / 共 {gfx_n} 档)")
        linked = ""
        if self.qt_link.get() and od_fv is not None:
            od_scale = od_fv.fdef.scale or 1
            od_raw = int(round(raw / scale * od_scale))
            if od_fv.raw < od_raw:
                write_abs(self.img.data, od_fv, od_raw)
                self.modified.add(od_fv.abs_offset)
                od_var.set(f"{od_raw / od_scale:g} MHz")
                linked = f"\n已联动上调软超频上限至 {od_raw / od_scale:g} MHz"
        self._update_status()
        self._render_hex()
        messagebox.showinfo(
            "已应用",
            f"{name}: {old / scale:g} → {raw / scale:g} MHz\n"
            f"(绝对偏移 0x{fv.abs_offset:X}){linked}\n\n"
            "请通过「文件 → 另存为」保存修改。",
            parent=self)

    def _apply_od(self, which):
        if which == "gfx":
            fv = self.qt_odgfx_fv
            entry = self.qt_odgfx_entry
            cur_var = self.qt_odgfx_cur
            name = "核心 OD 上限"
            lo, hi = 400, 2200
        else:
            fv = self.qt_odmem_fv
            entry = self.qt_odmem_entry
            cur_var = self.qt_odmem_cur
            name = "显存 OD 上限"
            lo, hi = 400, 1600
        if fv is None:
            messagebox.showerror("不可用", f"未找到 {name} 字段", parent=self)
            return
        scale = fv.fdef.scale or 1
        raw = self._parse_mhz(entry, lo, hi, name, scale)
        if raw is None:
            return
        old = fv.raw
        write_abs(self.img.data, fv, raw)
        self.modified.add(fv.abs_offset)
        cur_var.set(f"{raw / scale:g} MHz")
        self._update_status()
        self._render_hex()
        messagebox.showinfo(
            "已应用",
            f"{name}: {old / scale:g} → {raw / scale:g} MHz\n"
            f"(绝对偏移 0x{fv.abs_offset:X})",
            parent=self)

    def _apply_vddc(self):
        fv = self.qt_vddc_fv
        entry = self.qt_vddc_entry
        cur_var = self.qt_vddc_cur
        name = "核心电压极限"
        if fv is None:
            messagebox.showerror("不可用", "未找到 VDDC 电压表最高档", parent=self)
            return
        if entry is None:
            messagebox.showerror("不可用", f"{name} 字段不可用", parent=self)
            return
        s = entry.get().strip()
        if not s:
            messagebox.showerror("输入为空", f"请输入 {name}", parent=self)
            return
        try:
            v = int(round(float(s)))
        except ValueError:
            messagebox.showerror("无效输入", f"{name} 必须是数字(单位 mV)",
                                 parent=self)
            return
        lo, hi = 600, 1300
        if not lo <= v <= hi:
            messagebox.showerror(
                "超出范围",
                f"{name} 必须在 {lo}-{hi} mV 之间\n"
                f"(你输入的是 {v} mV)\n\n"
                "⚠ 超过 1200 mV 有损坏显卡的风险!",
                parent=self)
            return
        if v > 1200:
            if not messagebox.askyesno(
                "高压警告",
                f"你设置的电压 {v} mV 超过了 1200 mV!\n\n"
                "过压可能导致显卡永久损坏,确定要继续吗?",
                parent=self):
                return
        old = fv.raw
        vscale = fv.fdef.scale or 1
        write_abs(self.img.data, fv, int(round(v * vscale)))
        self.modified.add(fv.abs_offset)
        vddc_n = self.ppt.record_count(T.TAB_VDDC)
        cur_var.set(
            f"{v} mV   " + (f"(VDDC 表第 {vddc_n - 1} 档 / 共 {vddc_n} 档)"
                            if vddc_n else "(Vega20: 核心电压上限)"))
        self._update_status()
        self._render_hex()
        messagebox.showinfo(
            "已应用",
            f"{name}: {old / vscale:g} → {v} mV\n"
            f"(绝对偏移 0x{fv.abs_offset:X})\n\n"
            "请通过「文件 → 另存为」保存修改。",
            parent=self)

    # 简易调节:解析整数类输入(W / % / mV,无需换算),失败返回 None
    def _parse_num(self, entry, lo, hi, name, unit):
        if entry is None:
            messagebox.showerror("不可用", f"{name} 字段不可用", parent=self)
            return None
        s = entry.get().strip()
        if not s:
            messagebox.showerror("输入为空", f"请输入 {name}", parent=self)
            return None
        try:
            v = int(round(float(s)))
        except ValueError:
            messagebox.showerror("无效输入", f"{name} 必须是数字(单位 {unit})",
                                 parent=self)
            return None
        if not lo <= v <= hi:
            messagebox.showerror(
                "超出范围",
                f"{name} 必须在 {lo}-{hi} {unit} 之间\n"
                f"(你输入的是 {v} {unit})", parent=self)
            return None
        return v

    def _apply_power(self, which):
        """which = 'socket' 功耗限制(W) / 'pcl' OD 最大功耗限制(%)。"""
        if which == "socket":
            fv = self.qt_socket_fv
            entry = self.qt_socket_entry
            cur_var = self.qt_socket_cur
            name, unit = "功耗限制", "W"
            lo, hi, warn_at = 50, 500, 300
            suffix = "   (PowerTune 插槽功耗限制)"
        else:
            fv = self.qt_pcl_fv
            entry = self.qt_pcl_entry
            cur_var = self.qt_pcl_cur
            name, unit = "OD 最大功耗限制", "%"
            lo, hi, warn_at = 0, 100, 50
            suffix = "   (WattMan 功耗滑块上限)"
        if fv is None:
            messagebox.showerror("不可用", f"未找到{name}字段", parent=self)
            return
        v = self._parse_num(entry, lo, hi, name, unit)
        if v is None:
            return
        if v > warn_at:
            if which == "socket":
                msg = (f"你设置的功耗墙 {v} W 超过了 {warn_at} W。\n\n"
                       "整卡功耗过高会大幅增加供电模块与电源负担,\n"
                       "可能导致电源过流保护关机、VRM 过热甚至硬件损坏。\n\n"
                       "确定要继续吗?")
            else:
                msg = (f"你设置的上限 {v}% 超过了出厂常见的 {warn_at}%。\n\n"
                       "这会让 WattMan 功耗滑块能拉到出厂功耗墙之上,\n"
                       "实际功耗由电源与供电模块承受,风险自负。\n\n"
                       "确定要继续吗?")
            if not messagebox.askyesno("功耗警告", msg, parent=self):
                return
        old = fv.raw
        write_abs(self.img.data, fv, v)
        self.modified.add(fv.abs_offset)
        cur_var.set(f"{v} {unit}{suffix}")
        self._update_status()
        self._render_hex()
        extra = ""
        if which == "socket":
            extra = f"\n(该值为整卡功耗墙;实际限制还会受 TDC/EDC 与温度限制约束)"
        else:
            base = self.qt_socket_fv.raw if self.qt_socket_fv else None
            if base:
                extra = (f"\n(按当前功耗墙 {base} W 计算,滑块最高约 "
                         f"{base * (100 + v) / 100:g} W)")
        messagebox.showinfo(
            "已应用",
            f"{name}: {old} → {v} {unit}\n"
            f"(绝对偏移 0x{fv.abs_offset:X}){extra}\n\n"
            "请通过「文件 → 另存为」保存,或用「工具 → 导出 SPPT」交给驱动覆盖。",
            parent=self)

    # ---------------- 档位调节页 ----------------
    def _add_stage_tune_tab(self):
        fr = ttk.Frame(self.nb, padding=16)
        self.nb.add(fr, text=T.TAB_STAGE)
        if not self.ppt or not self.ppt.tabs:
            ttk.Label(fr, text="未找到 PowerPlay 表,无法使用档位调节。",
                      foreground="#C00").pack(anchor="nw")
            return
        ppt = self.ppt
        gfx_n = ppt.record_count(T.TAB_GFXCLK)
        mem_n = ppt.record_count(T.TAB_MCLK)
        vddc = ppt.vddc_records()
        vddc_n = len(vddc)
        if not gfx_n and not mem_n and not vddc_n:
            ttk.Label(fr, text="未能定位 GFXCLK / MCLK / VDDC 表。",
                      foreground="#C00").pack(anchor="nw")
            return

        ttk.Label(fr, text="各阶段核心频率 / 显存频率 / 电压",
                  font=("", 15, "bold")).pack(anchor="w", pady=(0, 2))
        ttk.Label(fr, text=f"固件:{self.img.atom['name']}",
                  foreground="#666").pack(anchor="w", pady=(0, 2))
        ttk.Label(fr, text="双击任意数值单元格进行修改;修改后请用「文件 → 另存为」保存。",
                  foreground="#666").pack(anchor="w", pady=(0, 6))

        # ---- 核心频率档位 ----
        if gfx_n:
            def build_gfx(i):
                clk = ppt.find_record_field(T.TAB_GFXCLK, i, "clk")
                vind = ppt.find_record_field(T.TAB_GFXCLK, i, "vdd_ind")
                v = (vddc[vind.raw]
                     if (vind is not None and 0 <= vind.raw < len(vddc)) else None)
                vals = (i, f"{clk.raw / (clk.fdef.scale or 1):g}",
                        str(vind.raw) if vind else "—",
                        f"{v.raw}" if v else "—", f"0x{clk.abs_offset:X}")
                return vals, {"clk": clk, "vind": vind, "volt": v}
            rev = ppt.table_revs.get(T.TAB_GFXCLK)
            self._stage_table(
                fr, f"核心频率档位 (GFXCLK) — 共 {gfx_n} 档"
                    + (f",表 rev {rev}" if rev is not None else ""),
                [("idx", "档位", 60), ("clk", "时钟 (MHz)", 130),
                 ("vind", "电压档", 100), ("volt", "电压 (mV)", 120),
                 ("off", "时钟偏移", 130)],
                gfx_n, build_gfx, "gfx")

        # ---- 显存频率档位 ----
        if mem_n:
            def build_mem(i):
                clk = ppt.find_record_field(T.TAB_MCLK, i, "clk")
                sv = ppt.find_record_field(T.TAB_MCLK, i, "vdd_ind")
                mv = ppt.find_record_field(T.TAB_MCLK, i, "vdd_mem")
                vals = (i, f"{clk.raw / (clk.fdef.scale or 1):g}",
                        f"档 {sv.raw}" if sv else "—",
                        f"档 {mv.raw}" if mv else "—",
                        f"0x{clk.abs_offset:X}")
                return vals, {"clk": clk}
            self._stage_table(
                fr, f"显存频率档位 (MCLK) — 共 {mem_n} 档",
                [("idx", "档位", 60), ("clk", "时钟 (MHz)", 130),
                 ("socv", "SOC 电压档", 120), ("memv", "显存电压档", 120),
                 ("off", "时钟偏移", 130)],
                mem_n, build_mem, "mem")

        # ---- 核心电压档位 ----
        if vddc_n:
            def build_vddc(i):
                v = vddc[i]
                vals = (i, f"{v.raw}", f"0x{v.abs_offset:X}")
                return vals, {"volt": v}
            self._stage_table(
                fr, f"核心电压档位 (VDDC) — 共 {vddc_n} 档",
                [("idx", "档位", 60), ("volt", "电压 (mV)", 130),
                 ("off", "偏移", 130)],
                vddc_n, build_vddc, "vddc")

        ttk.Label(fr, text=(
            "说明:\n"
            "  · 核心频率档位的「电压」由该档的电压档索引指向 VDDC 表对应档\n"
            "  · 在核心频率表改电压 = 改 VDDC 表那一档,会影响引用同一电压档的其他频率档\n"
            "  · 若要单独调整某一电压档,请在最下方的「核心电压档位」表中修改\n"
            "  · 档位按升序排列,档号越大频率/电压越高;修改后校验和会失效,保存时自动修复"
        ), justify="left", foreground="#666").pack(anchor="w", pady=(16, 0))

    def _stage_table(self, parent, title, cols, n_rows, build_row, prefix,
                     max_show=12):
        """生成一个档位表格。build_row(i) -> (values, {col_id: FieldValue})"""
        ttk.Label(parent, text=title, font=("", 11, "bold")).pack(
            anchor="w", pady=(14, 4))
        tbl = ttk.Frame(parent)
        tbl.pack(fill="x", padx=(4, 0))
        tree = ttk.Treeview(tbl, columns=[c[0] for c in cols], show="headings",
                            height=min(max(n_rows, 1), max_show))
        for cid, name, w in cols:
            tree.heading(cid, text=name)
            tree.column(cid, width=w, anchor="w")
        tree.pack(side="left", fill="x", expand=True)
        if n_rows > max_show:
            vsb = ttk.Scrollbar(tbl, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=vsb.set)
            vsb.pack(side="right", fill="y")
        cid_by_idx = {i + 1: c[0] for i, c in enumerate(cols)}
        for i in range(n_rows):
            vals, fvs = build_row(i)
            tree.insert("", "end", iid=f"{prefix}{i}", values=vals)
            self.fv_map[f"{prefix}{i}"] = fvs
        tree.bind("<Double-1>",
                  lambda e, t=tree, m=cid_by_idx, b=build_row, p=prefix:
                  self._on_stage_edit(e, t, m, b, p))
        return tree

    def _on_stage_edit(self, event, tree, cid_by_idx, build_row, prefix):
        iid = tree.identify_row(event.y)
        col = tree.identify_column(event.x)
        if not iid or not col:
            return
        col_id = cid_by_idx.get(int(col[1:]))
        fv = (self.fv_map.get(iid) or {}).get(col_id) if col_id else None
        if fv is None:
            self.bell()
            self._flash_status("该列不可编辑(仅数值列可双击修改)")
            return
        row_idx = int(iid[len(prefix):])
        try:
            if not self._edit_field(fv):
                return
            # 该档其他列可能因联动(如电压档对应的 mV)变化,整行重算
            vals, new_fvs = build_row(row_idx)
            tree.item(iid, values=vals)
            self.fv_map[iid] = new_fvs
        except Exception as e:
            import traceback
            messagebox.showerror("编辑出错", traceback.format_exc(), parent=self)
            return
        self._update_status()
        self._render_hex()

    def _add_group_tab(self, title, rows, prefix="p"):
        fr = ttk.Frame(self.nb)
        self.nb.add(fr, text=title)
        cols = ("field", "offset", "raw", "value", "note")
        heads = ("字段", "绝对偏移", "原始值", "当前值", "说明")
        widths = (250, 100, 110, 130, 330)
        tree = ttk.Treeview(fr, columns=cols, show="headings")
        for c, h, w in zip(cols, heads, widths):
            tree.heading(c, text=h)
            tree.column(c, width=w, anchor="w")
        vsb = ttk.Scrollbar(fr, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        # iid 必须带本表唯一前缀:多个 Treeview 若都用自动 iid("I001"...),
        # 会互相覆盖 self.fv_map,导致双击编辑改错字段或完全无反应。
        for i, (label, fv) in enumerate(rows):
            iid = f"{prefix}{i}"
            tree.insert("", "end", iid=iid, values=(
                label, f"0x{fv.abs_offset:X}",
                f"0x{fv.raw:0{FMT_SIZE[fv.fdef.fmt] * 2}X}",
                fv.display,
                fv.fdef.note + ("" if fv.fdef.editable else "  [只读]")))
            self.fv_map[iid] = fv
        tree.bind("<Double-1>", lambda e, t=tree: self._on_edit(t))
        ttk.Label(fr, text="双击行进行编辑",
                  foreground="#666").pack(side="bottom", anchor="w")

    # ---------------- 编辑 ----------------
    # 按字段语义给出的安全边界（显示值）。返回 None 表示不额外限制。
    # 改这些值超出了硬件/固件的合理区间，轻则驱动不加载，重则需安全模式回滚。
    _KEY_BOUNDS = {
        # 电压偏移类：允许 0 到较大正值，不允许负值（字段是无符号 H）
        "avfs":   (0, 300),
        "cksv":   (0, 300),
        "ulv_off": (0, 300),
        "UlvVoltageOffsetSoc": (0, 300),
        "UlvVoltageOffsetGfx": (0, 300),
        # 步进/ULV 下限：0 是合法值（表示未启用）
        "MaxVoltageStepGfx": (0, 1400),
        "MaxVoltageStepSoc": (0, 1400),
        "MinVoltageUlvGfx":  (0, 1400),
        "MinVoltageUlvSoc":  (0, 1400),
        # 档位索引
        "vdd_ind":  (0, 15),
        "vdd_mem":  (0, 15),
        "vddci":    (0, 15),
        "soc_hi":   (0, 15), "soc_lo": (0, 15),
        "gfx_hi":   (0, 15), "gfx_lo": (0, 15),
        "mem_hi":   (0, 15), "mem_lo": (0, 15),
    }
    # 单位兜底边界
    _UNIT_BOUNDS = {
        " mV": (600, 1400),
        " °C": (0, 150),
        " W":  (0, 1000),
        " A":  (0, 1000),
        " RPM": (0, 10000),
        # 实测 6 份原厂 Vega56/64：GFXCLK 852-1630、MCLK 167-945、OD 上限 2400
        " MHz": (0, 2500),
        " ms": (0, 100000),
    }
    # 语义上是枚举/开关、改错会让驱动行为异常的字段，写入前二次确认
    _DANGEROUS_KEYS = {
        "vm_gfx", "vm_soc", "vm_uclk", "vm_uvd", "vm_vce", "vm_mp0", "vm_dcef",
        "cksv", "GfxclkSource", "EnableTdpm", "LowestUclkReservedForUlv",
        "SnapToDiscrete", "VoltageMode",
    }

    def _bounds_for(self, f):
        """返回该字段显示值的 (lo, hi)，无限制返回 None。"""
        if f.key in self._KEY_BOUNDS:
            return self._KEY_BOUNDS[f.key]
        if f.key.startswith("vm_"):
            return (0, 2)
        return self._UNIT_BOUNDS.get(f.unit)

    # 弹出输入框修改单个字段,成功返回 True(已写回镜像并记录偏移)
    def _edit_field(self, fv):
        f = fv.fdef
        if not f.editable:
            self.bell()
            return False
        cur = f"{fv.raw / f.scale:g}"
        s = simpledialog.askstring(
            "编辑参数",
            f"{f.name}\n"
            f"绝对偏移: 0x{fv.abs_offset:X}    宽度: {fv.size} 字节\n"
            f"当前值: {fv.display}    (原始 0x{fv.raw:X})\n\n"
            "输入新值(显示单位;以 0x 开头则按原始值输入):",
            initialvalue=cur, parent=self)
        if s is None:
            return False
        try:
            s = s.strip()
            if s.lower().startswith("0x"):
                raw = int(s, 16)
            else:
                raw = int(round(float(s) * f.scale))
            if not 0 <= raw <= (1 << (8 * fv.size)) - 1:
                raise ValueError
        except ValueError:
            messagebox.showerror("无效输入", "请输入合法且在字段宽度内的数值",
                                 parent=self)
            return False
        # ---- 安全边界校验（按显示值，自动适配 Vega10 的 mV 与 Vega20 的 Q2）----
        disp = raw / (f.scale or 1)
        b = self._bounds_for(f)
        if b and not (b[0] <= disp <= b[1]):
            messagebox.showerror(
                "超出安全范围",
                f"{f.name}\n\n"
                f"输入值: {disp:g}{f.unit}\n"
                f"允许范围: {b[0]:g} - {b[1]:g}{f.unit}\n"
                f"当前值: {fv.display}\n\n"
                "越界写入可能导致驱动无法加载（黑屏 / 代码 43）。\n"
                "如确实需要，请先导出备份并确认回滚方式。",
                parent=self)
            return False
        if f.key in self._DANGEROUS_KEYS:
            if f.key.startswith("vm_"):
                reason = (
                    "这是电压调节算法选择，不是电压数值。\n"
                    "0=AVFS 插值 / 1=AVFS 最坏情况 / 2=静态\n\n"
                    "实测 6 份原厂 Vega56/64 固件完全一致：\n"
                    "  GFX/SOC/UCLK/UVD/VCE = 0，MP0 = 2，DCEF = 1\n"
                    "这是固件出厂调校。改它没有性能收益，\n"
                    "只会破坏 AVFS 自适应（要么变热，要么失去降压）。")
            else:
                reason = ("这是枚举/开关类字段，不是普通数值。\n"
                          "改成语义之外的值可能让驱动按错误模式运行。")
            if not messagebox.askyesno(
                "⚠ 不建议改动",
                f"{f.name}\n\n"
                f"当前: {fv.display}\n"
                f"新值: {disp:g}{f.unit}\n\n"
                f"{reason}\n\n确定写入？",
                parent=self):
                return False
        write_abs(self.img.data, fv, raw)
        self.modified.add(fv.abs_offset)
        return True

    def _on_edit(self, tree):
        sel = tree.selection()
        if not sel:
            self._flash_status("未选中行:请双击行上的文字区域(行末空白处双击不会选中)")
            return
        fv = self.fv_map.get(sel[0])
        if fv is None:
            return
        try:
            if not self._edit_field(fv):
                return
        except Exception:
            import traceback
            messagebox.showerror("编辑出错", traceback.format_exc(), parent=self)
            return
        tree.set(sel[0], "raw", f"0x{fv.raw:0{fv.size * 2}X}")
        tree.set(sel[0], "value", fv.display)
        self._update_status()
        self._render_hex()

    # ---------------- 十六进制查看器 ----------------
    def _add_hex_tab(self):
        fr = ttk.Frame(self.nb)
        self.nb.add(fr, text=T.TAB_HEX)
        bar = ttk.Frame(fr)
        bar.pack(fill="x")
        ttk.Button(bar, text="上一页",
                   command=lambda: self._hex_nav(-1)).pack(side="left")
        ttk.Button(bar, text="下一页",
                   command=lambda: self._hex_nav(1)).pack(side="left")
        ttk.Button(bar, text="定位 PPT",
                   command=self._goto_ppt).pack(side="left")
        ttk.Button(bar, text="刷新",
                   command=self._render_hex).pack(side="left")
        ttk.Label(bar, text="跳转(十六进制偏移):").pack(side="left", padx=(12, 2))
        self.hex_entry = ttk.Entry(bar, width=10)
        self.hex_entry.pack(side="left")
        ttk.Button(bar, text="跳转", command=self._hex_jump).pack(side="left")
        ttk.Label(bar, text="  黄底 = PPT 区域,红字 = 已修改",
                  foreground="#666").pack(side="left", padx=12)
        self.hex_text = tk.Text(fr, font=("Consolas", 10), wrap="none")
        vsb = ttk.Scrollbar(fr, orient="vertical", command=self.hex_text.yview)
        self.hex_text.configure(yscrollcommand=vsb.set)
        self.hex_text.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.hex_text.tag_config("ppt", background="#FFF3C4")
        self.hex_text.tag_config("mod", foreground="#C00000", underline=True)
        self._render_hex()

    def _hex_nav(self, d):
        if not self.img:
            return
        n = len(self.img.data)
        self.hex_page = min(max(self.hex_page + d * PAGE_SIZE, 0),
                            (max(n - 1, 0) // PAGE_SIZE) * PAGE_SIZE)
        self._render_hex()

    def _hex_jump(self):
        try:
            off = int(self.hex_entry.get().strip(), 16)
        except ValueError:
            return
        self.hex_page = (off // PAGE_SIZE) * PAGE_SIZE
        self._render_hex()

    def _goto_ppt(self):
        if self.img and self.img.ppt_offset:
            self.hex_page = (self.img.ppt_offset // PAGE_SIZE) * PAGE_SIZE
            self._render_hex()

    def _render_hex(self):
        if not hasattr(self, "hex_text") or not self.img:
            return
        data = self.img.data
        t = self.hex_text
        t.config(state="normal")
        t.delete("1.0", "end")
        start = self.hex_page
        end = min(start + PAGE_SIZE, len(data))
        pr = self.ppt.range if self.ppt else None
        for line in range(start, end, 16):
            chunk = bytes(data[line:line + 16])
            hexs = " ".join(f"{b:02X}" for b in chunk)
            text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            t.insert("end", f"{line:08X}  {hexs:<47}  {text}\n")
            lineno = int(t.index("end-2c").split(".")[0])
            if pr and pr[0] <= line < pr[1]:
                t.tag_add("ppt", f"{lineno}.0", f"{lineno}.end")
            if any(line <= m < line + 16 for m in self.modified):
                t.tag_add("mod", f"{lineno}.0", f"{lineno}.end")
        t.config(state="disabled")

    # ---------------- 工具 ----------------
    def tool_fix_checksum(self):
        if not self.img:
            return
        if self.source_kind == "sppt":
            messagebox.showinfo(
                "不适用",
                "SPPT 是注册表里的一块 PP 表二进制,不属于 PCI ROM 镜像,\n"
                "没有 0x21 处的校验和,不需要也不应该修复。", parent=self)
            return
        old, new = fix_checksum(self.img.data)
        self.modified.add(0x21)
        self._update_status()
        self._render_hex()
        messagebox.showinfo(
            "校验和",
            f"已修复:0x{old:02X} → 0x{new:02X}(镜像字节和 mod 256 = 0)",
            parent=self)

    def tool_reparse(self):
        if not self.img:
            return
        if self.source_kind == "sppt":
            self.img = sppt.SPPTImage(bytes(self.img.data), self.adapter, "")
            self.ppt = open_ppt(self.img)
            self._populate()
            messagebox.showinfo("完成", "已按当前缓冲区重新解析 SPPT。",
                                parent=self)
            return
        try:
            img = VBIOSImage(bytes(self.img.data))
        except ParseError as e:
            messagebox.showerror("解析失败", str(e), parent=self)
            return
        self.img = img
        self.ppt = open_ppt(img) if img.ppt_offset else None
        self._populate()
        messagebox.showinfo("完成", "已按当前缓冲区重新解析。", parent=self)

    def _diffs(self):
        a, b = self.original, self.img.data
        n = min(len(a), len(b))
        return [(i, a[i], b[i]) for i in range(n) if a[i] != b[i]]

    def tool_diff(self):
        if not self.img or self.original is None:
            return
        diffs = self._diffs()
        top = tk.Toplevel(self)
        top.title("字节差异(当前缓冲区 vs 打开时的镜像)")
        top.geometry("620x480")
        t = tk.Text(top, font=("Consolas", 10))
        t.pack(fill="both", expand=True)
        t.insert("end", f"共 {len(diffs)} 个字节不同\n\n偏移       原值  新值\n")
        for off, o, n in diffs:
            t.insert("end", f"0x{off:06X}  0x{o:02X}  0x{n:02X}\n")
        t.config(state="disabled")

    # ---------------- SPPT:注册表 <-> 编辑器 ----------------
    def _current_blob(self):
        """当前 PP 表的完整二进制(ROM 模式取 PP 表区间,SPPT 模式即全量)。"""
        return self.ppt.sppt_blob() if self.ppt else None

    def _require_blob(self):
        blob = self._current_blob()
        if not blob:
            messagebox.showerror("不可用", "当前没有可用的 PowerPlay 表。",
                                 parent=self)
        return blob

    def _pick_adapter(self, title="选择显卡适配器", hint=""):
        """枚举并让用户挑选适配器;返回 sppt.Adapter,取消或失败返回 None。"""
        try:
            items = sppt.enum_adapters()
        except sppt.SPPTError as e:
            messagebox.showerror("注册表读取失败", str(e), parent=self)
            return None
        if not items:
            messagebox.showerror(
                "没有适配器",
                f"在\n{sppt.FULL_PATH}\n下没有找到显示适配器子项。", parent=self)
            return None
        return self._choose_adapter(items, title, hint)

    def _choose_adapter(self, items, title="选择显卡适配器", hint=""):
        """适配器选择对话框;返回 sppt.Adapter,取消返回 None。"""
        top = tk.Toplevel(self)
        top.title(title)
        top.geometry("780x340")
        top.transient(self)
        ttk.Label(
            top,
            text=hint or ("用 GPU-Z 的 DeviceLocation 或注册表里的 "
                          "MatchingDeviceId 核对\n(找 VEN_1002&DEV_687F 那一项)"),
            justify="left", padding=(10, 8)).pack(anchor="w")
        lb = tk.Listbox(top, font=("Consolas", 10))
        lb.pack(fill="both", expand=True, padx=10)
        for a in items:
            flag = f"   [已有 SPPT {a.sppt_size} 字节]" if a.has_sppt else ""
            lb.insert("end", f"[{a.key}]  {a.desc}   {a.hwid}{flag}")
        var = tk.StringVar(value=items[0].key)

        def on_sel(_e=None):
            sel = lb.curselection()
            if sel:
                var.set(items[sel[0]].key)
        lb.bind("<<ListboxSelect>>", on_sel)
        lb.selection_set(0)

        holder = {}
        bar = ttk.Frame(top)
        bar.pack(fill="x", padx=10, pady=10)
        ttk.Label(bar, text="适配器编号:").pack(side="left")
        ttk.Entry(bar, textvariable=var, width=8).pack(side="left", padx=4)

        def ok():
            holder["pick"] = var.get().strip().upper()
            top.destroy()
        ttk.Button(bar, text="取消", command=top.destroy).pack(side="right")
        ttk.Button(bar, text="确定", command=ok).pack(side="right", padx=6)
        top.grab_set()
        self.wait_window(top)
        key = holder.get("pick")
        if not key:
            return None
        for a in items:
            if a.key == key:
                return a
        return sppt.Adapter(key=key, desc="(手动输入)", hwid="")

    # ---- 从注册表载入 ----
    def load_sppt(self):
        """读取注册表里的 PP_PhmSoftPowerPlayTable 并载入编辑器。"""
        if self.modified and not messagebox.askyesno(
                "未保存的改动",
                "当前缓冲区有未保存的改动,载入 SPPT 会丢弃它们。\n确定继续吗?",
                parent=self):
            return
        ad = self._pick_adapter(
            "从注册表载入 SPPT",
            "选择要读取的显卡。带 [已有 SPPT] 标记的项表示注册表里已存在软 PP 表。")
        if ad is None:
            return
        try:
            blob = sppt.read_sppt(ad.key)
        except sppt.SPPTError as e:
            messagebox.showerror("读取失败", str(e), parent=self)
            return
        if blob is None:
            messagebox.showinfo(
                "没有 SPPT",
                f"适配器 {ad.key} 的注册表项里没有 {sppt.VALUE_NAME}。\n\n"
                "说明这张卡还没写过软 PP 表,驱动正使用固件里的那张表。\n"
                "你可以先打开一份 VBIOS 镜像,改完后用\n"
                "「工具 → 写入 SPPT 到注册表」创建它。", parent=self)
            return
        issues = sppt.check_blob(blob)
        if issues and not messagebox.askyesno(
                "SPPT 自检未通过",
                "读出的 PP 表有以下异常:\n  · "
                + "\n  · ".join(issues) + "\n\n仍要载入吗?", parent=self):
            return
        self._load_blob(blob, "registry", adapter=ad.key)

    # ---- 从文件载入(.bin,不依赖显卡与注册表) ----
    def load_pp_bin(self):
        if self.modified and not messagebox.askyesno(
                "未保存的改动",
                "当前缓冲区有未保存的改动,载入新数据会丢弃它们。\n确定继续吗?",
                parent=self):
            return
        path = filedialog.askopenfilename(
            filetypes=[("PP 表二进制", "*.bin"), ("所有文件", "*.*")],
            parent=self)
        if not path:
            return
        with open(path, "rb") as fh:
            blob = fh.read()
        name = os.path.basename(path)
        issues = sppt.check_blob(blob)
        if issues and not messagebox.askyesno(
                "自检未通过",
                f"{name}({len(blob)} 字节)有以下异常:\n  · "
                + "\n  · ".join(issues) + "\n\n仍要载入吗?", parent=self):
            return
        self._load_blob(blob, "file", origin_name=name)

    # ---- 导出 PP 表二进制 ----
    def export_pp_bin(self):
        blob = self._require_blob()
        if not blob:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".bin",
            filetypes=[("PP 表二进制", "*.bin"), ("所有文件", "*.*")],
            initialfile="pp_table.bin", parent=self)
        if not path:
            return
        with open(path, "wb") as fh:
            fh.write(blob)
        self._update_status()
        messagebox.showinfo(
            "已导出",
            f"PP 表 {len(blob)} 字节 -> {path}\n\n"
            "这份文件可以:\n"
            "  · 用「文件 → 从文件载入 PP 表」再打开编辑\n"
            "  · 用「工具 → 写入 SPPT 到注册表」写到任意一张卡\n"
            "  · 用 CLI:`VegaVBIOS编辑器_CLI.exe --sppt-write 0003 "
            + os.path.basename(path) + "`", parent=self)

    def _load_blob(self, blob, origin, origin_name="", adapter=""):
        """把一块 PP 表二进制装进编辑器(origin='registry' 或 'file')。"""
        self.img = sppt.SPPTImage(blob, adapter, "", origin, origin_name)
        self.ppt = open_ppt(self.img)
        self.original = bytes(blob)
        self.path = None
        self.adapter = adapter
        self.source_kind = "sppt"
        self.modified.clear()
        self.hex_page = 0
        self._populate()
        self._update_status()
        head = (f"注册表 SPPT · 适配器 {adapter}" if origin == "registry"
                else f"PP 表文件 {origin_name}")
        msg = f"已载入:{head}\n{len(blob)} 字节"
        if self.ppt.issues:
            messagebox.showwarning(
                "已载入(有解析提示)",
                msg + "\n\n解析提示:\n  · " + "\n  · ".join(self.ppt.issues),
                parent=self)
        else:
            messagebox.showinfo(
                "已载入", msg + "\n\n改动后可以:\n"
                "  · 工具 → 写入 SPPT 到注册表(直接生效)\n"
                "  · 工具 → 导出 SPPT 注册表文件(.reg)\n"
                "  · 文件 → 导出 PP 表二进制(.bin)", parent=self)

    # ---- 导出 .reg ----
    def tool_export_sppt(self):
        blob = self._require_blob()
        if not blob:
            return
        ad = self._pick_adapter("导出 SPPT 到 .reg")
        if ad is None:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".reg",
            filetypes=[("注册表文件", "*.reg"), ("所有文件", "*.*")],
            initialfile=f"vega_sppt_{ad.key}.reg", parent=self)
        if not path:
            return
        with open(path, "w", encoding="ascii", newline="\r\n") as fh:
            fh.write(sppt.reg_text(ad.key, blob))
        rm_path = (path[:-4] + "_remove.reg"
                   if path.lower().endswith(".reg") else path + "_remove.reg")
        with open(rm_path, "w", encoding="ascii", newline="\r\n") as fh:
            fh.write(sppt.reg_remove_text(ad.key))
        messagebox.showinfo(
            "已导出",
            f"SPPT 已写入:{path}\n"
            f"PP 表:{len(blob)} 字节    目标项:…\\{ad.key}\n\n"
            "使用方法:\n"
            "1. 双击导入该 .reg(需要管理员权限)\n"
            "2. 重启,或在设备管理器里禁用再启用显卡\n"
            "3. 用 GPU-Z / WattMan 确认参数已变化\n\n"
            f"恢复:导入 {rm_path} 可删除该值,回到固件默认表。\n\n"
            "⚠ 若表结构与当前驱动不匹配,可能出现驱动加载失败(黑屏/代码 43)。\n"
            "   出现问题时进安全模式导入 *_remove.reg 即可恢复。",
            parent=self)

    # ---- 直接写入注册表 ----
    def tool_write_sppt(self):
        blob = self._require_blob()
        if not blob:
            return
        ad = self._pick_adapter(
            "写入 SPPT 到注册表",
            "选择要写入的显卡。写入需要管理员权限,失败时会提示改用 .reg 导入。")
        if ad is None:
            return
        try:
            old = sppt.read_sppt(ad.key)
        except sppt.SPPTError:
            old = None
        warn = ""
        if old is not None:
            n = sum(1 for i in range(min(len(old), len(blob)))
                    if old[i] != blob[i])
            warn = (f"该适配器已有 SPPT({len(old)} 字节),将被覆盖;\n"
                    f"与注册表现有值有 {n} 个字节不同。\n\n")
        if not messagebox.askyesno(
                "确认写入注册表",
                warn + f"即将把 {len(blob)} 字节的 PP 表写入:\n"
                       f"{sppt.FULL_PATH}\\{ad.key}\n"
                       f"{sppt.VALUE_NAME}\n\n"
                       "写入后需重启(或禁用/启用显卡)才生效。\n"
                       "建议先用「工具 → 导出 SPPT 注册表文件」留一份备份。\n\n"
                       "确定写入吗?", parent=self):
            return
        try:
            sppt.write_sppt(ad.key, blob)
        except sppt.SPPTError as e:
            messagebox.showerror(
                "写入失败",
                f"{e}\n\n"
                "若提示权限不足,请用管理员身份运行本程序,\n"
                "或改用「工具 → 导出 SPPT 注册表文件」再手动导入。",
                parent=self)
            return
        if self.source_kind == "sppt" and self.adapter == ad.key:
            self.original = bytes(blob)      # 缓冲区与注册表已一致
            self.modified.clear()
        else:
            self.adapter = ad.key
        self._update_status()
        messagebox.showinfo(
            "已写入",
            f"已把 {len(blob)} 字节的 PP 表写入:\n"
            f"{sppt.FULL_PATH}\\{ad.key}\n\n"
            "重启(或禁用/启用显卡)后生效。\n"
            "若驱动起不来(黑屏/代码 43),进安全模式用\n"
            "「工具 → 删除注册表中的 SPPT」恢复。",
            parent=self)

    # ---- 删除 ----
    def tool_delete_sppt(self):
        ad = self._pick_adapter("删除注册表中的 SPPT")
        if ad is None:
            return
        try:
            old = sppt.read_sppt(ad.key)
        except sppt.SPPTError as e:
            messagebox.showerror("读取失败", str(e), parent=self)
            return
        if old is None:
            messagebox.showinfo("无需删除",
                                f"适配器 {ad.key} 当前没有 {sppt.VALUE_NAME} 值。",
                                parent=self)
            return
        if not messagebox.askyesno(
                "确认删除",
                f"将删除 {sppt.FULL_PATH}\\{ad.key} 下的\n"
                f"{sppt.VALUE_NAME}({len(old)} 字节)。\n\n"
                "删除后驱动会回到固件(VBIOS)里的默认表。\n确定吗?",
                parent=self):
            return
        try:
            sppt.delete_sppt(ad.key)
        except sppt.SPPTError as e:
            messagebox.showerror("删除失败", str(e), parent=self)
            return
        messagebox.showinfo("已删除",
                            "已删除该值,重启后驱动回到固件默认表。", parent=self)

    # ---- 与注册表现有 SPPT 对比 ----
    def tool_compare_sppt(self):
        """把当前缓冲区的 PP 表与注册表里现有的 SPPT 逐字节对比。"""
        blob = self._require_blob()
        if not blob:
            return
        ad = self._pick_adapter("与注册表 SPPT 对比")
        if ad is None:
            return
        try:
            old = sppt.read_sppt(ad.key)
        except sppt.SPPTError as e:
            messagebox.showerror("读取失败", str(e), parent=self)
            return
        if old is None:
            messagebox.showinfo("无对比对象",
                                f"适配器 {ad.key} 当前没有 {sppt.VALUE_NAME} 值。",
                                parent=self)
            return
        n = min(len(old), len(blob))
        diffs = [(i, old[i], blob[i]) for i in range(n) if old[i] != blob[i]]
        top = tk.Toplevel(self)
        top.title("当前 PP 表 vs 注册表 SPPT")
        top.geometry("700x520")
        t = tk.Text(top, font=("Consolas", 10))
        t.pack(fill="both", expand=True)
        t.insert("end",
                 f"适配器 {ad.key}\n"
                 f"注册表 SPPT : {len(old)} 字节\n"
                 f"当前缓冲区  : {len(blob)} 字节\n"
                 f"共 {len(diffs)} 个字节不同\n\n"
                 "表内偏移    注册表    当前\n")
        for off, x, y in diffs:
            t.insert("end", f"0x{off:04X}      0x{x:02X}     0x{y:02X}\n")
        if len(old) != len(blob):
            t.insert("end", f"\n! 两者长度不同,只比较了前 {n} 字节\n")
        if not diffs:
            t.insert("end", "\n(两者完全一致)\n")
        t.config(state="disabled")

    # ---------------- 保存 ----------------
    def save_as(self):
        if not self.img:
            return
        if self.source_kind == "sppt":
            messagebox.showinfo(
                "当前数据源是注册表 SPPT",
                "你现在编辑的是一块单独的 PowerPlay 表(来自注册表 SPPT 或 .bin 文件),\n"
                "它不是 ROM 镜像,不能另存为 .rom。\n\n"
                "要让它生效请改用:\n"
                "  · 工具 → 写入 SPPT 到注册表(立即生效,需管理员权限)\n"
                "  · 工具 → 导出 SPPT 注册表文件(生成 .reg 手动导入)\n"
                "  · 文件 → 导出 PP 表二进制(存成 .bin 带走)\n\n"
                "若想把改好的 PP 表回填进 ROM 镜像,请先「文件 → 打开」该 ROM,\n"
                "再用「与注册表 SPPT 对比」逐字节核对偏移后手动改。",
                parent=self)
            return
        ans = messagebox.askyesnocancel(
            "保存选项",
            "保存前是否自动修复镜像校验和(0x21)?\n\n"
            "是 = 修复后保存\n否 = 按原样保存\n取消 = 中止",
            parent=self)
        if ans is None:
            return
        if ans:
            fix_checksum(self.img.data)
        path = filedialog.asksaveasfilename(
            defaultextension=".rom",
            filetypes=[("VBIOS 镜像", "*.rom *.bin"), ("所有文件", "*.*")],
            parent=self)
        if not path:
            return
        diffs = self._diffs()
        with open(path, "wb") as fh:
            fh.write(bytes(self.img.data))
        if diffs:
            with open(path + ".diff.txt", "w", encoding="utf-8") as fh:
                fh.write(f"相对原始镜像共 {len(diffs)} 字节不同\n")
                fh.write("偏移       原值 -> 新值\n")
                for off, o, n in diffs:
                    fh.write(f"0x{off:06X}  0x{o:02X} -> 0x{n:02X}\n")
        self.original = bytes(self.img.data)
        self.modified.clear()
        self._update_status()
        self._render_hex()
        messagebox.showinfo(
            "已保存",
            f"已写入:{path}\n相对原始镜像共 {len(diffs)} 字节被修改。\n"
            + (f"完整字节差异已保存为 {path}.diff.txt" if diffs else ""),
            parent=self)

    # ---------------- 状态栏 ----------------
    def _update_status(self):
        if not self.img:
            return
        if self.source_kind == "sppt":
            if getattr(self.img, "origin", "registry") == "file":
                src = f"数据源: PP 表文件 {self.img.origin_name}"
            else:
                src = f"数据源: 注册表 SPPT …\\{self.adapter}"
            tail = "PP 表(无 ROM 校验和)"
        else:
            src = f"文件: {self.path}"
            tail = "校验和: " + ("有效" if checksum_ok(self.img.data) else "无效")
        self.status_var.set(
            f"{src}    大小: {len(self.img.data)} 字节    "
            f"已修改字段: {len(self.modified)}    {tail}")

    def _flash_status(self, msg):
        """在状态栏显示一条即时提示(编辑出错/只读等)。"""
        self.status_var.set(msg)
