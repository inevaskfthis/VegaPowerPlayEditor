# AMD Vega 56/64 VBIOS Editor

A pure-Python tool for parsing, editing, and exporting AMD Vega 10 series (Vega 56 / Vega 64 / Vega Frontier Edition) VBIOS firmware images. It reads a graphics-card firmware image (`.rom` / `.bin`), parses the PCI ROM header, PCIR, AtomBIOS header, master data table, and the Vega10 PowerPlay table, then presents core/memory clocks, voltages, power limits, and fan parameters in a GUI — with full editing and re-export support.

> ⚠️ **Disclaimer**: Flashing a modified VBIOS carries the risk of bricking your graphics card (rendering it unbootable). This tool is provided for learning and research purposes only. The author is not responsible for any hardware damage, data loss, or other consequences arising from its use. **Always back up the original firmware before flashing, and make sure you know how to recover.**

---

## ✨ Features

- **Structured parsing**: Automatically detects classic vs. compact AtomBIOS headers, locates the master data table and PowerPlayInfo table — no manual offset entry required.
- **Graphical parameter browser**: All power/clock/voltage/fan parameters are shown categorized by tab, along with their absolute file offsets and raw bytes.
- **★ Quick Tune**: Directly enter *max core clock / max memory clock / soft overclock ceiling / voltage ceiling* and apply in one click — no need to understand the table internals.
- **★ Stage Tune**: View and edit each GFXCLK (core) stage frequency, MCLK (memory) stage frequency, and VDDC stage voltage per-stage, with automatic index linkage.
- **Fine-grained per-field editing**: Double-click any cell in a parameter tab to edit down to a single field.
- **Hex viewer**: Browse the entire image in 2 KB pages with the PPT region highlighted, for verifying edited bytes.
- **Save with checksum fix**: "Save As" exports the new image, automatically repairs the 0x21 PCI ROM checksum byte, and generates a `.diff.txt` byte-difference report.
- **Command-line tool**: `--dump` prints all parsed parameters; `--diff` compares two images byte-by-byte — handy for scripting and troubleshooting.

## 🖥️ Supported Firmware

| Model | Device ID | GFXCLK table rev | Notes |
|-------|-----------|------------------|-------|
| AMD RX Vega 56 | `1002:687F` | rev 1 (13-byte records) | Verified byte-by-byte |
| AMD RX Vega 64 | `1002:687F` | rev 1 | Same Vega10 layout |
| AMD RX Vega Frontier Edition | `1002:6863` | rev 0 (9-byte records) | Verified; layout auto-selected by rev |

The parsing logic follows the kernel's `drivers/gpu/drm/amd/pm/powerplay/hwmgr/vega10_pptable.h` and has been byte-verified against real XFX RX Vega 56 and AMD RX Vega FE firmware. The GFXCLK dependent-record byte size changes with the table revision (rev 0 = 9 bytes / rev 1 = 13 bytes); the tool reads the table-header rev and automatically picks the correct record layout to avoid misalignment.

---

## 🚀 How to Run

### Option 1: Portable EXE (recommended for most users)

The `dist/` folder already ships two green single-file executables (built from source, no Python install needed):

| File | Description |
|------|-------------|
| `VegaVBIOS编辑器.exe` | GUI version — double-click to run, no console window |
| `VegaVBIOS编辑器_CLI.exe` | CLI version — keeps the console, for `--dump` / `--diff` |

> On first launch the executable extracts itself to a temp directory, which takes a few seconds — this is normal. See `dist/使用说明.txt` (Chinese usage notes) for details.

### Option 2: Python source

Requires **Python 3.8+ with `tkinter`** (the official Windows installer includes it by default).

```bash
# Launch the GUI directly (optionally with an image path)
python main.py
python main.py path/to/your.rom

# Or use the launcher script (Windows)
start_editor.bat
```

#### Command-line usage

```bash
# Parse and print all parameters (no GUI)
python main.py your.rom --dump
VegaVBIOS编辑器_CLI.exe your.rom --dump

# Compare the byte differences between two images
python main.py --diff original.rom modified.rom
VegaVBIOS编辑器_CLI.exe --diff original.rom modified.rom
```

---

## 📖 Usage Workflow

1. **File → Open** and load the VBIOS image (`.rom` / `.bin`).
2. On the **★ Quick Tune** tab, fill in the max core clock, max memory clock, soft overclock ceiling, and voltage ceiling, then click "Apply".
3. On the **★ Stage Tune** tab, fine-tune core/memory frequencies and core voltage per-stage; or **double-click a cell** in any parameter tab for precise edits.
4. Switch to the **Hex** tab to verify the changed bytes.
5. **File → Save As** to export the new image — the checksum is auto-fixed and a `originalname.diff.txt` report is generated.
6. Flash it with your preferred tool (e.g. amdvbflash / ATI Flash) — **back up the original first**.

---

## 🔧 Build the EXE Yourself

The repo includes `build_exe.bat` (Windows), which will:

1. Auto-detect a Python interpreter that has `tkinter`;
2. Create an isolated virtual environment `.build_env` (does not pollute the system Python);
3. Install PyInstaller;
4. Package both a GUI build (no console) and a CLI build (with console) into `dist/`.

```bat
build_exe.bat
```

> Note: Under paths containing Chinese characters, PyInstaller may occasionally fail while cleaning the previous build (`SHFileOperationW 失败: 0x2`); the script works around this by deleting the old exe first. If you hit other issues, delete `dist/` and `build/` and retry.

---

## 📂 Project Structure

```
vega_vbios_editor/
├── main.py                 # Entry point: GUI + CLI (--dump / --diff)
├── start_editor.bat        # Source launcher script (Windows)
├── build_exe.bat           # Build portable EXE
├── vbios/                  # Core parsing/editing library
│   ├── __init__.py         # Version
│   ├── fields.py           # FieldDef / FieldValue declarative fields and I/O
│   ├── parser.py           # PCI ROM / PCIR / AtomBIOS header / master data table parsing
│   ├── ppt.py              # Vega10 PowerPlay table parsing (with sub-table layouts)
│   ├── checksum.py         # 0x21 checksum repair and validation
│   └── gui.py              # Tkinter GUI
├── tests/
│   ├── run_tests.py        # Synthetic Vega56 ROM self-test
│   └── vega56_sample.rom   # Test sample
└── dist/                   # Build output (GUI/CLI EXE + usage notes)
```

---

## 🧩 Parsing Principle (brief)

```
0x55AA signature
  └─ 0x18   → PCIR structure (vendor/device ID, image length)
  └─ 0x48   → AtomBIOS header ('ATOM' signature, firmware name)
       └─ Master data table pointer (location varies by header version, auto-detected: 0x30/0x32/0x20/0x22/0x1E)
            └─ Index 15 = PowerPlayInfo (PPT base)
                 └─ Vega10 PPT header (0x5C) + 19 sub-table pointers (relative offsets)
                      ├─ Power state table
                      ├─ Core clock GFXCLK dependent table (9B/13B layout by rev)
                      ├─ Memory clock MCLK dependent table
                      ├─ SOCCLK / DCEFCLK / PIXCLK / DISPCLK / PHYCLK
                      ├─ VDDC / VDDMem / VDDCI voltage lookup tables
                      ├─ Fan table, PowerTune table, thermal control, PCIe table
                      └─ MM dependent table
```

- Clock raw unit is **10 kHz** (`scale=100` converts to MHz); voltage unit is **mV**.
- All fields are described declaratively with `FieldDef`; the GUI and CLI share the same definitions and conversion rules, ensuring "display value" and "written byte" stay consistent.
- Stage `i` of GFXCLK has `vdd_ind = i`, directly mapping to stage `i` of the VDDC lookup table, so voltage edits keep this linkage automatically.

---

## ✅ Tests

```bash
python tests/run_tests.py
```

The test builds a synthetic 64 KB ROM whose structure matches a real Vega10 firmware, covering parsing, edit-write-back, and checksum repair, and verifies the parse produces no anomaly warnings (`issues` is empty).

---

## 📄 License

This project is released under the **MIT License**. See `LICENSE` (if present).

> Reminder: this tool is for learning and research only. Modifying and flashing GPU firmware may void your warranty or damage the device — use at your own risk.
