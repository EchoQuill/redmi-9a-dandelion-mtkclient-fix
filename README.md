# redmi-9a-dandelion-mtkclient-fix
Preloader EMI patch and research to fix "DRAM setup failed: unpack requires a buffer of 12 bytes" in mtkclient on Xiaomi Redmi 9A (dandelion, MT6765, 2GB Micron LPDDR4X).


# Unlocking Xiaomi Redmi 9A (dandelion, MT6765) Bootloader via mtkclient: Research and Fix for `DRAM setup failed: unpack requires a buffer of 12 bytes`

* **`preloader_fixed.bin`** — the main ready-to-use file (patched stock preloader from Redmi 9A that works out of the box with `mtkclient`).
* **`preloader_k62v1_64_bsp_stock.bin`** — original factory preloader (dumped from the official firmware) so anyone can compare the files via `cmp -l` or `diff` and verify that only 1 byte was modified.
* **`emi_fixed_v35.bin`** — clean extracted 1712-byte `MTK_BLOADER_INFO_v35` block (already patched), which `mtkclient` passes into `send_emi()`.
* **`fix_dandelion_preloader.py`** — Python script that applies this patch automatically and displays the old and new byte values.

---

## 1. The Core of the Problem

On Xiaomi Redmi 9A smartphones (`M2006C3LG`, codename `dandelion`, MediaTek Helio G25 / `MT6765` SoC, HW code `0x766`) equipped with 2 GB of Micron LPDDR4X RAM, running stock `mtkclient` in BROM mode consistently fails with a RAM initialization error during Stage 1:

```text
PLTools - Successfully sent payload: .../mt6765_payload.bin
DAXFlash - Uploading xflash stage 1 from MTK_DA_V5.bin
DAXFlash - Successfully uploaded stage 1, jumping ..
Preloader - Jumping to 0x200000: ok.
DAXFlash - Successfully received DA sync
DAXFlash - Sending emi data ...
DAXFlash - DRAM setup failed: unpack requires a buffer of 12 bytes.
DAXFlash - Use mtk.py with --preloader preloader.bin !
DaHandler - Failed to upload da.
```

**What actually happens and why standard troubleshooting advice from the internet doesn't work:**
1. **Passing `--preloader preloader_k62v1_64_bsp.bin` from the official firmware does not help.** The `mtkclient` script simply prints the `Use mtk.py with --preloader preloader.bin !` hint inside an `except` block upon any `send_emi()` failure, even when the `--preloader` argument was already provided and the EMI block (1712 bytes) was actually transmitted to the device.
2. **Ignoring the exception (`try/except` in `send_emi`) does not help.** If you suppress the error in `xflash_lib.py` and force `mtkclient` to proceed with uploading Stage 2 (`boot_to` at `0x40000000`), the transfer immediately fails a second time because external DRAM was never initialized and the DA Stage 1 agent itself has already halted.
3. **The myth about incompatible SanDisk flash memory is unrelated to this failure.** On forums, this error is frequently blamed on SanDisk eMMC chips (`DA4032`); however, the `INIT_EXT_RAM` command (`send_emi`) configures the DRAM controller, not the eMMC.

Below is the complete technical investigation into the root cause of the failure and a ready-made solution (a 1-byte patch in the preloader's EMI table), after which a clean, unmodified `mtkclient` properly initializes DRAM, uploads Stage 2, reads/writes partitions, and unlocks the bootloader (`da seccfg unlock`) without using Xiaomi Mi Unlock.

---

## Device Specifications

```text
Device: Xiaomi Redmi 9A (M2006C3LG, dandelion)
SoC: MT6765/MT8768t, HW code: 0x766, HW subcode: 0x8a00, HW Ver: 0xca00, SW Ver: 0x0
BROM Security Configuration (Target config: 0xe7): SBC, SLA, DAA enabled. BROM security bypass via the Kamakiri exploit (mt6765_payload.bin) succeeds.
Flash Memory (eMMC): SanDisk DA4032, 32 GB (0x747c00000 bytes), EXT_CSD rev 1.8.
RAM (DRAM): 2 GB (0x80000000 bytes), discrete LPDDR4X (type = 0x0006), 1 rank (rank0_size = 0x80000000, rank1_size = 0x0), manufacturer: Micron (MR5 = 0xff, MR6 = 0x05, MR8 = 0x10).
```

---

## Investigation

### 1. Diagnosing the USB response in `status()` after sending EMI
In the `DAXFlash.send_emi()` function (`mtkclient/Library/DA/xflash/xflash_lib.py`), the host sends the `INIT_EXT_RAM` command, followed by the EMI size (1712 bytes) and the EMI buffer itself (4 packets of 512/512/512/176 bytes via `usbwrite`), and then calls `self.status()`, which performs `usbread(12)` and `unpack("<III", hdr)`.

Logging the raw `hdr` response in `status()` revealed:
* All 14 calls to `status()` prior to sending the EMI body return a valid 12-byte XFlash header: `efeeeefe0100000004000000` (`magic = 0xFEEEEEEF`, `datatype = 1`, `length = 4`).
* The `status()` call immediately following the transmission of the 1712 EMI bytes returns `len = 0` (`b""`) due to a USB read timeout.

This proved that the crash is not caused by structure parsing in Python: the DA Stage 1 code executing inside SRAM (`0x200000`) hangs or enters an infinite HALT loop during the DRAM initialization routine.

### 2. Dumping the native preloader and GPT bypassing DA (via SRAM `stage2`)
To rule out the hypothesis that the preloader from the downloaded global firmware (`V12.5.7.0.RCDMIXM`) did not match this specific board revision, the independent `stage2` mechanism (`mtk.py stage` + `stage2.py`) was used.
The `stage2.bin` payload (15 KB in size) loads directly into the SoC's SRAM at address `0x201000`, does not use `MTK_DA_V5.bin`, and does not initialize DRAM, but includes its own minimal eMMC controller driver (`msdc0`).

Through `stage2`, the following were read directly from the eMMC chip:
* The first 16 KB of the `user` partition (`gpt_dump.bin`) — yielding the complete GPT partition table.
* The first 256 KB of the hardware `boot1` partition (`dumped_boot1.bin`) — from which the factory `native_preloader.bin` was extracted (size: 243,240 bytes, offset `0x800` from the start of `boot1`).

A comparison showed a 100% byte-for-byte match (SHA-256) between the factory preloader dumped from the phone's flash memory and the `preloader_k62v1_64_bsp.bin` file from the official firmware:
* **EMI Version:** `MTK_BLOADER_INFO_v35` (`version = 35` / `0x23`)
* **EMI Size:** 1712 bytes (112-byte header + 10 entries of 160 bytes each)
* **EMI Block SHA-256:** `2c9c8b2b83753d871df37816c612c039c6135287c7b5cf3ca566d51296753aa1`

At the same time, the file `Loader/Preloader/0766_preloader_k62v1_64_bsp_45762BFACF.bin` (2032 bytes) bundled with `mtkclient` was examined. The `type` field of its entries is `0x0003` (LPDDR3 bound to eMMC CID), making it completely unsuitable for the Redmi 9A (which uses discrete LPDDR4X memory, `type = 0x0006`).

### 3. Reverse-engineering `MTK_DA_V5.bin` (Stage 1) and enabling DA1 USB logging
For HW code `0x766` (`MT6765`), `mtkclient` loads the Stage 1 region from `MTK_DA_V5.bin` into SRAM (`0x200000`) (file offset `0x719904`, size `0x39f98` = 237,464 bytes).

Disassembling this binary (ARM Thumb-2) revealed:
* The `cmd_init_dram` command handler at `0x202cf8`, which verifies the version string at offset `+0x12` (`"35"`), reads the EMI entry count at offset `+0x6c` (`10`), and passes the pointer `buf + 0x70` (single entry size `0xA0` = 160 bytes) to the memory controller configuration function `mt_set_emi` (`0x214aa0`).
* The logging subsystem `log_printf` (`0x20562e -> 0x2021a8 -> 0x2038bc`). Analyzing function `0x2021a8` showed that if `da_log_level = 0` (TRACE) and `log_channel = 2` (USB) are set when calling `setup_env()` (`CMD_SETUP_ENVIRONMENT`), DA1 sends a special XFlash packet over USB on every `printf` call:
  * A 16-byte header: `magic = 0xFEEEEEEF`, `datatype = 2` (`DT_MESSAGE`), `length = strlen + 4`, `sub = 1`;
  * followed immediately by the debug message string.

By default, `mtkclient` sets `log_channel = 1` (UART) and does not handle packets with `datatype == 2` inside `status()` and `xread()`. After adding interception for `datatype == 2` packets in `xflash_lib.py`, the full internal execution log of DA1 right up to the point of failure was captured:

```text
[DA1] [DramcRxWindowPerbitCal] Done
[DA1] [RxdqsGatingPostProcess] freq 800
[DA1] Read MR5 =0xff
[DA1] [GetDramInforAfterCalByMRR] Vendor ff.
[DA1] Read MR6 =0x5
[DA1] [GetDramInforAfterCalByMRR] Revision 5.
[DA1] Read MR8 =0x10
[DA1] MR8 10
[DA1] CH0, RK0, DieNum 1, Density 80000000, RKsize 100000000.
[DA1] Read MR8 =0x0
[DA1] MR8 0
[DA1] CH1, RK0, DieNum 1, Density 20000000, RKsize 40000000.
[DA1] [emi]DramInfo.u4RankNum = 1 !
[DA1] [MDL]index:0, MR5:0, type:6, vender_id:ff
[DA1] [MDL]index:1, MR5:ff1301, type:6, vender_id:ff
[DA1] [MDL]index:2, MR5:1, type:6, vender_id:ff
[DA1] [MDL]index:3, MR5:ff01, type:6, vender_id:ff
[DA1] [MDL]index:4, MR5:13, type:6, vender_id:ff
[DA1] [MDL]index:5, MR5:ff, type:6, vender_id:ff
[DA1] [MDL] index:5, rank0_size:0x80000000(0x100000000), rank1_size:0x0(0x0)
[DA1] [MDL]index:6, MR5:ff, type:6, vender_id:ff
[DA1] [MDL] index:6, rank0_size:0x80000000(0xc0000000), rank1_size:0x0(0xc0000000)
[DA1] [MDL]index:7, MR5:ff, type:6, vender_id:ff
[DA1] [MDL] index:7, rank0_size:0x80000000(0x80000000), rank1_size:0x0(0x100000000)
[DA1] [MDL]index:8, MR5:6, type:6, vender_id:ff
[DA1] [MDL]index:9, MR5:6, type:6, vender_id:ff
[DA1] found:0,i:10,mdl_number:-1
[DA1] [EMI] MDL number = -1
[DA1] [EMI] setting failed 0xffffffff
```

### 4. Exact bug location in the DA1 assembly code (`0x2145dc..0x214658`)
From the log and the dump of the 10 entries in the `MTK_BLOADER_INFO_v35` table, we can see:
* During hardware polling of the LPDDR4X chip via Mode Register Read (MRR), the SoC detects:
  * **Memory Manufacturer:** `MR5 = 0xff` (Micron)
  * **Number of Ranks:** `u4RankNum = 1` (`rank0_size = 0x80000000` = 2 GB, `rank1_size = 0x0`).
* In the Xiaomi preloader's EMI table, the entry for single-rank 2 GB Micron memory is **Entry 3** (`index:3`):
  * Offset `+0x50` (`DRAM_RANK_SIZE[0]`): `0x0000000080000000` (2 GB)
  * Offset `+0x58` (`DRAM_RANK_SIZE[1]`): `0x0000000000000000` (0 GB)
  * Offset `+0x98` (`iLPDDR3_MODE_REG_5`): `0x0000ff01` (the lower two bytes contain `0x01` and `0xff`).

However, in the `MTK_DA_V5.bin` code (the MDL matching function at `0x2145dc..0x214658`), the check for field `+0x98` looks like this:

```armasm
0x2145fa: bdf8 4020   ldrh.w r2, [sp, #0x40]   ; r2 = 8-bit MR5 vendor_id read from the chip (0x00ff)
0x2145fe: d3f8 9830   ldr.w  r3, [r3, #0x98]   ; r3 = 32-bit word from emi_settings[i] + 0x98
0x214602: 9342        cmp    r3, r2            ; COMPARES the entire 32-bit word against 0x000000ff!
0x214604: 30d1        bne    next_i            ; Entry 3 (0x0000ff01 != 0x000000ff) IS REJECTED!
```

As a result:
* **Entry 3** (`MR5 = 0x0000ff01`, the only entry with `rank0 = 2 GB` and `rank1 = 0`) is rejected at instruction `0x214604` because `0x0000ff01 != 0x000000ff`.
* **Entries 5, 6, and 7** have `MR5 = 0x000000ff`, so they pass the check at `0x214602`, but are rejected at instructions `0x21463e..0x214658` when checking `DRAM_RANK_SIZE[0]` and `DRAM_RANK_SIZE[1]`, as they are configured for other memory capacities:
  * Entry 5: `rank0 = 4 GB (0x100000000)`, `rank1 = 0`
  * Entry 6: `rank0 = 3 GB (0xc0000000)`, `rank1 = 3 GB (0xc0000000)`
  * Entry 7: `rank0 = 2 GB (0x80000000)`, `rank1 = 4 GB (0x100000000)`

After iterating through all 10 entries, DA1 ends up with `mdl_number = -1`, prints `[EMI] setting failed 0xffffffff`, and halts execution.

---

## Solution

For `MTK_DA_V5.bin` to properly recognize and initialize the 2 GB Micron LPDDR4X RAM, you simply need to replace the 4 bytes `01 ff 00 00` (`0x0000ff01`) with `ff 00 00 00` (`0x000000ff`) in the preloader file at Entry 3, offset `+0x98` (offset from the start of `MTK_BLOADER_INFO_v35`: `112 + 3 * 160 + 0x98 = 0x2a8`).

* **Option A:** Download the `preloader_fixed.bin` file from this repository and pass it to the `--preloader` parameter.
* **Option B:** Patch your own `preloader_k62v1_64_bsp.bin` manually.

You can apply the patch to any official `preloader_k62v1_64_bsp.bin` from Redmi 9A using the included `fix_dandelion_preloader.py` script or by running the following one-liner in your terminal:

```bash
python3 -c '
from pathlib import Path
pl = bytearray(Path("preloader_k62v1_64_bsp.bin").read_bytes())
idx = pl.find(b"MTK_BLOADER_INFO_v35")
off3 = idx + 112 + 3 * 160 + 0x98
assert pl[off3:off3+4] == b"\x01\xff\x00\x00"
pl[off3:off3+4] = b"\xff\x00\x00\x00"
Path("preloader_fixed.bin").write_bytes(pl)
print("File preloader_fixed.bin created successfully!")
'
```

---

## Step-by-Step Bootloader Unlocking Guide on Linux

> **Important note regarding `mtkclient` syntax:**
> The `--preloader` parameter MUST be specified **AFTER** the subcommand (`printgpt`, `r`, `da seccfg unlock`); otherwise, the subcommand argument parser will overwrite `config.preloader` with `None`.

### 1. Verify reading the GPT partition table
```bash
sudo env/bin/python mtk.py printgpt --preloader /full/path/to/preloader_fixed.bin
```

Expected successful output:
```text
DAXFlash - Successfully received DA sync
DAXFlash - Sending emi data ...
DAXFlash - DRAM setup passed.
DAXFlash - Sending emi data succeeded.
DAXFlash - Uploading stage 2...
DAXFlash - Upload data was accepted. Jumping to stage 2...
DAXFlash - Boot to succeeded.
DAXFlash - Successfully uploaded stage 2
...
DAXFlash - DA Extensions successfully added at 0x4fff0000
Main - Handling da commands ...

GPT Table:
-------------
boot_para:           Offset 0x0000000000008000, Length 0x0000000000100000 ...
recovery:            Offset 0x0000000000108000, Length 0x0000000004000000 ...
...
seccfg:              Offset 0x0000000046800000, Length 0x0000000000800000 ...
```

### 2. Back up critical partitions (IMEI, NVRAM, seccfg)
Before modifying the bootloader configuration, make sure to back up your partitions (specify full paths without using the `~` symbol after commas):
```bash
mkdir -p /home/$USER/dandelion_backup
sudo env/bin/python mtk.py r seccfg,nvram,nvdata,proinfo,lk,vbmeta \
  /home/$USER/dandelion_backup/seccfg.bin,/home/$USER/dandelion_backup/nvram.bin,/home/$USER/dandelion_backup/nvdata.bin,/home/$USER/dandelion_backup/proinfo.bin,/home/$USER/dandelion_backup/lk.bin,/home/$USER/dandelion_backup/vbmeta.bin \
  --preloader /full/path/to/preloader_fixed.bin
```

### 3. Unlock the bootloader (`seccfg unlock`)
```bash
sudo env/bin/python mtk.py da seccfg unlock --preloader /full/path/to/preloader_fixed.bin
```

Expected output:
```text
Main - Handling da commands ...
XFlashExt - Detected V4 Lockstate
Sej - AES128 CBC - HACC init
Sej - AES128 CBC - HACC run
Sej - AES128 CBC - HACC terminate
SecCfgV4 - hwtype found: V4
...
Done |██████████| 100.0% Write: (0x200/0x200),0.00 MB/s
DaHandler - Successfully wrote seccfg.
```

### 4. Verify unlock status in Fastboot mode
1. Disconnect the USB cable.
2. Press and hold **Volume Down (Vol -)** and **Power** until the `FASTBOOT` screen appears (if the phone boots into Redmi Recovery 3.0 first, select `Reboot -> Reboot to System` and immediately hold down only the **Volume Down** button as soon as the screen turns black).
3. Connect the cable and check the bootloader status:
```bash
fastboot getvar unlocked
```

Output:
```text
unlocked: yes
Finished. Total time: 0.000s
```

---

## Repository Files Description

| File | Size | SHA-256 | Description |
| :--- | :--- | :--- | :--- |
| `preloader_fixed.bin` | 243,240 bytes | *(printed by script)* | Ready-to-use patched preloader for Redmi 9A (`dandelion`, 2 GB Micron LPDDR4X). |
| `preloader_k62v1_64_bsp_stock.bin` | 243,240 bytes | `a947...` | Original factory preloader from the `boot1` partition / official MIUI firmware. |
| `emi_fixed_v35.bin` | 1,712 bytes | *(printed by script)* | Extracted `MTK_BLOADER_INFO_v35` structure with the patched Entry 3. |
| `fix_dandelion_preloader.py` | ~1.5 KB | — | Python script for automated patching of the original preloader. |
