# Vega PowerPlay Editor

Parse and edit the **PowerPlay Table (PPT)** of AMD Vega GPUs.

Read a firmware image or the soft table currently used by the driver, edit power / clocks / voltages / fan settings field by field, then deliver the result through **SPPT (registry)**. **No firmware flashing.**

Pure Python + Tkinter, no third-party dependencies.

---

## Why registry only

Vega VBIOS images are not encrypted, but they are **signature-checked on the card**. A modified ROM will be rejected by the on-die security processor at POST — even if force-flashed with `-f`.

So the firmware route is closed. The workable route is **SPPT**: the AMD driver prefers `PP_PhmSoftPowerPlayTable` in the registry over the table stored in the firmware. Since the driver reads the whole table, structural changes — clock stages, voltage curves, power limits — actually take effect.

It is also reversible: delete the registry value and the card returns to firmware defaults.

---

## Features

**Parsing**
- Auto-detects PCI ROM / PCIR / AtomBIOS (classic and compact headers) / master data table / PowerPlayInfo
- Automatic dispatch between Vega 10 and Vega 20 layouts
- Every field shows its absolute offset, raw bytes, and converted value

**Editing**
- ★ **Quick Tune** — max core/memory clock, soft OC ceiling, voltage ceiling, board power limit
- ★ **Stage Tune** — per-stage clocks, voltages, indices with automatic linkage
- **Parameter pages** — double-click any cell to edit a single field
- **Hex viewer** — 2 KB pages with the PPT region highlighted
- Range validation on voltage / temperature / frequency fields; confirmation prompt on enum fields

**Delivery**
- Read SPPT from registry / write back / export `.reg` (plus `*_remove.reg`) / byte-diff against current value / delete to roll back
- Export the PP table as `.bin` for offline editing on a machine without the card

**Analysis**
- `--dump` prints every field; `--diff` compares two images
- ROM export repairs the 0x21 checksum and emits a `.diff.txt`

---

## Supported hardware

| Family | Model | Device ID | Table size |
|---|---|---|---|
| Vega 10 | RX Vega 56 / 64 / Frontier Edition | `1002:687F` / `6863` | 960 B (64-byte aligned) |
| Vega 10 | Radeon Instinct MI25 | `1002:6860` | 681 B (packed) |
| Vega 20 | Radeon VII | `1002:66AF` | 1730 B (flat) |
| Vega 20 | Radeon Pro VII / MI50 | `1002:66A1` | 1730 B |

> MI25 uses the same structure as consumer cards but packs its sub-tables without alignment, giving a 681-byte table instead of the usual 960. The parser relies on sub-table pointers only, so both layouts work.

**Out of scope**: Navi / RDNA and newer. The table structures differ entirely, and mature tools already cover them — Red BIOS Editor for firmware, MorePowerTool for SPPT.

---

## Install

### Portable build (Windows)

Download from [Releases](../../releases):

| File | Purpose |
|---|---|
| `VegaVBIOS编辑器.exe` | GUI |
| `VegaVBIOS编辑器_CLI.exe` | CLI for `--dump` / `--diff` / `--sppt-*` |

Single-file executables, no Python required.

### From source

Requires **Python 3.8+** with `tkinter`.

```bash
git clone <repo>
cd vega_vbios_editor
python main.py
python main.py your.rom
```

---

## Quick start

1. **File → Open** a `.rom` / `.bin`, or **File → Load SPPT from Registry**
2. Edit values in **★ Quick Tune**, or fine-tune stage by stage
3. Verify modified bytes in the **Hex** tab
4. **Tools → Write SPPT to Registry** (admin required) or **Export SPPT Registry File**
5. Reboot and verify with GPU-Z / HWiNFO
6. To roll back, boot into Safe Mode and import `*_remove.reg`

> Export the PP table as `.bin` before writing, as a backup.

---

## CLI

```bat
VegaVBIOS编辑器_CLI.exe your.rom --dump
VegaVBIOS编辑器_CLI.exe --diff original.rom modified.rom

VegaVBIOS编辑器_CLI.exe --sppt-list
VegaVBIOS编辑器_CLI.exe --sppt-dump 0003
VegaVBIOS编辑器_CLI.exe --sppt-read 0003 backup.bin
VegaVBIOS编辑器_CLI.exe --sppt-write 0003 modified.bin
VegaVBIOS编辑器_CLI.exe --sppt-delete 0003
```

---

## How it works

```
0x55AA → PCIR → AtomBIOS header → master data table → index 15 = PowerPlayInfo

Vega 10: 0x56 header + 19 sub-table pointers
Vega 20: flat layout, PPTable_t embedded at +0x1DA
```

- Vega 10 clocks are in 10 kHz units (÷100 → MHz); voltages are plain mV
- Vega 20 clocks are already MHz; voltages are mV×4 (Q2)
- Conversion is driven by `FieldDef.scale`, shared by parser and UI

Layout references:

- [`docs/vega10_ppt_layout.md`](docs/vega10_ppt_layout.md)
- [`docs/vega20_ppt_layout.md`](docs/vega20_ppt_layout.md)

---

## Tests

```bash
python tests/run_tests.py
python tools/smoke_validation.py
python tools/verify_vega20_layout.py [sample.rom]
```

Vega 20 layout verification needs a real Radeon VII / MI50 dump (not committed — see `.gitignore`). It asserts `sizeof(PPTable_t) == usStructureSize − 0x1DA` (1256 == 1256).

---

## Known limitations

- Vega 20 SPPT is **not verified on real hardware** yet. The layout is byte-verified, but driver acceptance still needs a physical card.
- The 681-byte MI25 SPPT is likewise unverified on hardware.
- MI25 / MI50 expose an empty OverDrive table, so clocks can only be edited directly.
- Vega 10 has a single VDDMem and VDDCI entry — changes apply globally.
- Vega 10 has no separate SoC voltage table; the MCLK `SOC_VDD` index points into VDDC.

---

## Disclaimer

For learning and research only.

An invalid PowerPlay table can prevent the driver from loading (black screen / Code 43). The author is not responsible for any hardware damage or data loss.

**Back up the original table and keep `*_remove.reg` before writing.**

