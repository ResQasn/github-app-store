#!/usr/bin/env python3
"""把打包好的安装目录压成自研安装器用的 .pk 容器（LZMA 逐文件）。

格式：
  "GHASPK1\0"            8 字节 magic
  u32  files             文件数
  每文件：
    u16  pathLen          相对路径字节数（UTF-8，/ 分隔）
    path                  pathLen 字节
    u64  rawSize
    u64  compSize
    5     lzma props      (pb*5+lp)*9+lc  + dictSize(LE32)
    compSize 字节 LZMA1 raw 流
"""
import lzma
import pathlib
import struct
import sys

MAGIC = b"GHASPK1\0"
DICT = 1 << 25
PROPS = bytes([(2 * 5 + 0) * 9 + 3]) + struct.pack("<I", DICT)
FILTERS = [{"id": lzma.FILTER_LZMA1, "dict_size": DICT, "lc": 3, "lp": 0, "pb": 2}]


def build(src: pathlib.Path, out: pathlib.Path):
    files = [f for f in src.rglob("*") if f.is_file()]
    files.sort(key=lambda p: p.relative_to(src).as_posix())
    with out.open("wb") as fh:
        fh.write(MAGIC)
        fh.write(struct.pack("<I", len(files)))
        for i, f in enumerate(files, 1):
            rel = f.relative_to(src).as_posix().encode("utf-8")
            data = f.read_bytes()
            comp = lzma.compress(data, format=lzma.FORMAT_RAW, filters=FILTERS)
            fh.write(struct.pack("<H", len(rel)))
            fh.write(rel)
            fh.write(struct.pack("<QQ", len(data), len(comp)))
            fh.write(PROPS)
            fh.write(comp)
            if i % 100 == 0:
                print(f"  {i}/{len(files)}", flush=True)
    print(f"{out}  {out.stat().st_size/1e6:.1f} MB  {len(files)} 个文件")


if __name__ == "__main__":
    build(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
