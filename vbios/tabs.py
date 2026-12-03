# -*- coding: utf-8 -*-
"""标签页名称常量。

解析器产出这些名字，GUI 按名字查找字段。两边必须用同一份常量，
否则改一个显示名就要在多处同步，且拼错时不会报错、只会静默查不到。
"""

# ---- GUI 顶层页 ----
TAB_WELCOME = "开始"
TAB_OVERVIEW = "概览"
TAB_QUICK = "★ 简易调节"
TAB_STAGE = "★ 档位调节"
TAB_HEX = "十六进制"

# ---- 两代共有的子表页 ----
TAB_HEADER = "PPT 基本信息"
TAB_GFXCLK = "核心时钟 (GFXCLK)"
TAB_MCLK = "显存时钟 (MCLK)"
TAB_SOCCLK = "SOCCLK"
TAB_DCEFCLK = "DCEFCLK"
TAB_DISPCLK = "DISPCLK"
TAB_PIXCLK = "PIXCLK"
TAB_PHYCLK = "PHYCLK"
TAB_FAN = "风扇控制"
TAB_POWERTUNE = "功耗 / PowerTune"

# ---- Vega10 专有 ----
TAB_STATE_ARRAY = "电源状态表"
TAB_VDDC = "VDDC 电压查找表"
TAB_VDDMEM = "显存电压查找表 (VDDMem)"
TAB_VDDCI = "VDDCI 电压查找表"
TAB_MM = "MM 依赖表"
TAB_THERMAL = "热控制器 (原始)"
TAB_PCIE = "PCIe 表 (原始)"

# ---- Vega20 专有 ----
TAB_VCLK = "VCLK"
TAB_DCLK = "DCLK"
TAB_ECLK = "ECLK"
TAB_FCLK = "FCLK"
TAB_THERMAL_LIMITS = "温度限制"
TAB_VOLT_LIMITS = "电压限制"
TAB_PS_CLOCKS = "PowerSaving 时钟表"
TAB_OD8 = "OverDrive8 范围"
TAB_MISC = "其他"
