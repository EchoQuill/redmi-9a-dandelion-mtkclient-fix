#!/usr/bin/env python3
import sys
import hashlib
from pathlib import Path

def main():
    if len(sys.argv) != 3:
        print(f"Использование: {sys.argv[0]} <входной_preloader.bin> <выходной_preloader_fixed.bin>")
        sys.exit(1)

    data = bytearray(Path(sys.argv[1]).read_bytes())
    idx = data.find(b"MTK_BLOADER_INFO_v35")
    if idx == -1:
        print("Ошибка: заголовок MTK_BLOADER_INFO_v35 не найден в файле.")
        sys.exit(1)

    # Заголовок = 112 (0x70) байт, размер одной записи EMI v35 = 160 (0xA0) байт.
    # Запись №3 (Entry 3) — одноранговая память Micron 2 ГБ LPDDR4X.
    # Смещение +0x98 внутри записи — поле MR5 (Vendor ID).
    off_mr5 = idx + 0x70 + (3 * 0xA0) + 0x98
    orig = bytes(data[off_mr5:off_mr5 + 4])

    print(f"Найден заголовок MTK_BLOADER_INFO_v35 по смещению: {hex(idx)}")
    print(f"Текущие байты в Entry 3 (+0x98): {orig.hex()}")

    if orig == b"\x01\xff\x00\x00":
        data[off_mr5:off_mr5 + 4] = b"\xff\x00\x00\x00"
        Path(sys.argv[2]).write_bytes(data)
        print("Успешно пропатчено: 01ff0000 -> ff000000 (0x0000ff01 -> 0x000000ff)")
        print(f"Сохранено в: {sys.argv[2]}")
        print(f"SHA-256: {hashlib.sha256(data).hexdigest()}")
    elif orig == b"\xff\x00\x00\x00":
        print("Файл уже пропатчен!")
    else:
        print("Неожиданное значение в Entry 3 (+0x98). Патч отменён.")
        sys.exit(1)

if __name__ == "__main__":
    main()
