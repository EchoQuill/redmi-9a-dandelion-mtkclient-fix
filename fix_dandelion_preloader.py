import hashlib
import sys
from pathlib import Path


def main():
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <input_preloader.bin> <output_preloader_fixed.bin>")
        sys.exit(1)

    data = bytearray(Path(sys.argv[1]).read_bytes())
    idx = data.find(b"MTK_BLOADER_INFO_v35")
    if idx == -1:
        print("Error: MTK_BLOADER_INFO_v35 header not found in file.")
        sys.exit(1)

    # Header = 112 (0x70) bytes, size of one EMI v35 entry = 160 (0xA0) bytes.
    # Entry 3 — single-rank Micron 2 GB LPDDR4X memory.
    # Offset +0x98 inside the entry — MR5 (Vendor ID) field.
    off_mr5 = idx + 0x70 + (3 * 0xA0) + 0x98
    orig = bytes(data[off_mr5:off_mr5 + 4])

    print(f"Found MTK_BLOADER_INFO_v35 header at offset: {hex(idx)}")
    print(f"Current bytes in Entry 3 (+0x98): {orig.hex()}")

    if orig == b"\x01\xff\x00\x00":
        data[off_mr5:off_mr5 + 4] = b"\xff\x00\x00\x00"
        Path(sys.argv[2]).write_bytes(data)
        print("Successfully patched: 01ff0000 -> ff000000 (0x0000ff01 -> 0x000000ff)")
        print(f"Saved to: {sys.argv[2]}")
        print(f"SHA-256: {hashlib.sha256(data).hexdigest()}")
    elif orig == b"\xff\x00\x00\x00":
        print("File is already patched!")
    else:
        print("Unexpected value in Entry 3 (+0x98). Patch aborted.")
        sys.exit(1)

if __name__ == "__main__":
    main()