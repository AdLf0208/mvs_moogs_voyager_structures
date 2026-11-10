#!/usr/bin/env python3
"""Minimal Minecraft NBT reader (big-endian, gzip or raw), for verification.

Only what the port needs: parse a structure template and report its palette,
size and the block-entity ids, so `verify_content.py` can check every block id
against the prepared 26.3 tables without a Java or third-party NBT library.
"""

from __future__ import annotations

import gzip
import struct

TAG_END = 0
TAG_BYTE = 1
TAG_SHORT = 2
TAG_INT = 3
TAG_LONG = 4
TAG_FLOAT = 5
TAG_DOUBLE = 6
TAG_BYTE_ARRAY = 7
TAG_STRING = 8
TAG_LIST = 9
TAG_COMPOUND = 10
TAG_INT_ARRAY = 11
TAG_LONG_ARRAY = 12


class Reader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise ValueError("truncated NBT")
        out = self.data[self.pos : self.pos + n]
        self.pos += n
        return out

    def u8(self) -> int:
        return self.take(1)[0]

    def i16(self) -> int:
        return struct.unpack(">h", self.take(2))[0]

    def i32(self) -> int:
        return struct.unpack(">i", self.take(4))[0]

    def i64(self) -> int:
        return struct.unpack(">q", self.take(8))[0]

    def f32(self) -> float:
        return struct.unpack(">f", self.take(4))[0]

    def f64(self) -> float:
        return struct.unpack(">d", self.take(8))[0]

    def string(self) -> str:
        return self.take(self.i16()).decode("utf-8", "replace")


def _payload(r: Reader, tag: int):
    if tag == TAG_BYTE:
        return struct.unpack(">b", r.take(1))[0]
    if tag == TAG_SHORT:
        return r.i16()
    if tag == TAG_INT:
        return r.i32()
    if tag == TAG_LONG:
        return r.i64()
    if tag == TAG_FLOAT:
        return r.f32()
    if tag == TAG_DOUBLE:
        return r.f64()
    if tag == TAG_BYTE_ARRAY:
        return r.take(r.i32())
    if tag == TAG_STRING:
        return r.string()
    if tag == TAG_LIST:
        item = r.u8()
        n = r.i32()
        return [_payload(r, item) for _ in range(n)]
    if tag == TAG_COMPOUND:
        out = {}
        while True:
            t = r.u8()
            if t == TAG_END:
                return out
            name = r.string()
            out[name] = _payload(r, t)
    if tag == TAG_INT_ARRAY:
        return [r.i32() for _ in range(r.i32())]
    if tag == TAG_LONG_ARRAY:
        return [r.i64() for _ in range(r.i32())]
    raise ValueError(f"unknown NBT tag {tag}")


def read(path: str) -> dict:
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    r = Reader(data)
    tag = r.u8()
    if tag != TAG_COMPOUND:
        raise ValueError(f"{path}: root tag {tag} is not a compound")
    r.string()  # root name
    return _payload(r, TAG_COMPOUND)


def structure_facts(path: str) -> dict:
    """Palette block ids, size and block-entity ids of a structure template."""
    root = read(path)
    palette = root.get("palette", [])
    blocks = [p.get("Name") for p in palette if isinstance(p, dict)]
    entities = [b.get("id") for b in root.get("blocks", []) if isinstance(b, dict) and "nbt" in b]
    return {
        "size": root.get("size"),
        "blocks": blocks,
        "block_entities": sorted({e for e in entities if e}),
    }


if __name__ == "__main__":
    import json
    import sys

    print(json.dumps(structure_facts(sys.argv[1]), indent=2))
