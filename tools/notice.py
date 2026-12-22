#!/usr/bin/env python3
"""Put the licence notices inside a content `.hmod`, so a downloaded copy carries them.

A `.hmod` is the deliverable of a content port; the repository's `LICENSE` (and
`LICENSE-NOTICE.md`/`COPYING`) does not travel with it by itself. The content
loader reads only `horizon-mod.toml`, `assets/` and `data/`
(`horizon_mods::Content::read`), so a notice file at the archive root is shipped
and never interpreted.

Modes
-----
default (no option):
    Rewrite the archive with this machine's zlib: every entry gets the same
    fixed date and mode, entries keep the build's order, and the notices are
    appended in a fixed order. Two runs over the same build give the same
    bytes and the same SHA-256 -- on the same zlib. Deflate output differs
    between zlib builds, so this mode does NOT reproduce a recorded artifact
    on another machine.

--recorded FILE:
    The same rewrite, but the notice entries are appended from recorded
    compressed bytes (FILE, written by `--record`) instead of being deflated
    here, and every existing entry keeps its own compressed bytes verbatim.
    The output is therefore identical on every machine and every zlib: this is
    the mode a hosted runner uses to reproduce the registry's recorded file
    byte for byte.  Each recorded entry is checked against the notice file in
    the repository (CRC-32, size and inflate), so a stale record fails loudly.

--record FILE:
    Read the notice entries already inside an archive and write them to FILE
    as JSON (the input for `--recorded`). Used once on the registry's recorded
    0.1.0 artifact.

--expect-sha256 HEX / --expect-recorded:
    Assert the archive's SHA-256 after the rewrite (either mode; the second
    reads `package_sha256` from the --recorded file).

    python3 tools/notice.py content/<id>.hmod
    python3 tools/notice.py --recorded tools/notice-entries.json \\
        --expect-recorded content/<id>.hmod
"""
import argparse
import base64
import hashlib
import json
import struct
import sys
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTICES = ('LICENSE', 'LICENCE', 'LICENSE-MIT', 'LICENSE-CC-BY-4.0', 'NOTICE',
           'LICENSE-NOTICE.md', 'COPYING', 'COPYING.LESSER')
DATE = (2026, 1, 1, 0, 0, 0)
LOCAL = 0x04034B50
CENTRAL = 0x02014B50
END = 0x06054B50


def _dos(year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0):
    """The DOS date/time pair zipfile writes for a date."""
    return (hour << 11 | minute << 5 | second // 2,
            (year - 1980) << 9 | month << 5 | day)


def _read_entries(path: Path) -> list[dict]:
    """Every entry of a zip's local records, with its compressed bytes verbatim."""
    data = path.read_bytes()
    entries = []
    pos = 0
    while data[pos:pos + 4] == b'PK\x03\x04':
        (sig, version, flags, method, mtime, mdate, crc, csize, usize,
         nlen, elen) = struct.unpack('<IHHHHHIIIHH', data[pos:pos + 30])
        name = data[pos + 30:pos + 30 + nlen].decode('utf-8')
        start = pos + 30 + nlen + elen
        raw = data[start:start + csize]
        if len(raw) != csize:
            raise SystemExit(f'{path}: truncated entry {name}')
        entries.append(dict(name=name, version=version, flags=flags, method=method,
                            crc=crc, csize=csize, usize=usize, raw=raw))
        pos = start + csize
    if not entries:
        raise SystemExit(f'{path}: not a zip with local entries')
    return entries


def _write_entries(path: Path, entries: list[dict]) -> None:
    """Write entries with the fixed date/mode the notice rewrite always used.

    The compressed bytes are kept as given, so the result does not depend on
    this machine's zlib.
    """
    mtime, mdate = _dos(*DATE)
    local = bytearray()
    central = bytearray()
    offset = 0
    for entry in entries:
        name = entry['name'].encode('utf-8')
        crc, csize, usize = entry['crc'], len(entry['raw']), entry['usize']
        local += struct.pack('<IHHHHHIIIHH', LOCAL, 20, 0, 8, mtime, mdate,
                             crc, csize, usize, len(name), 0)
        local += name + entry['raw']
        central += struct.pack('<IHHHHHHIIIHHHHHII', CENTRAL, 0x0314, 20, 0, 8,
                               mtime, mdate, crc, csize, usize, len(name),
                               0, 0, 0, 0, 0o100644 << 16, offset)
        central += name
        offset += 30 + len(name) + csize
    end = struct.pack('<IHHHHIIH', END, 0, 0, len(entries), len(entries),
                      len(central), len(local), 0)
    path.write_bytes(bytes(local + central + end))


def _record(path: Path) -> dict:
    """The notice entries inside an archive, as `--recorded` input."""
    entries = _read_entries(path)
    wanted = {}
    for entry in entries:
        if entry['name'] in NOTICES:
            wanted[entry['name']] = dict(
                crc32=entry['crc'], size=entry['usize'],
                deflate_b64=base64.b64encode(entry['raw']).decode('ascii'))
    return dict(
        source=f'{path.name} sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}',
        package_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        date='2026-01-01',
        entries={name: wanted[name] for name in NOTICES if name in wanted})


def _recorded_entries(record: dict) -> list[dict]:
    """Recorded notice entries, each verified against the repository's notice file."""
    entries = []
    for name in NOTICES:
        if name not in record['entries']:
            continue
        source = ROOT / name
        if not source.is_file():
            raise SystemExit(f'recorded notice {name} has no {source}')
        content = source.read_bytes()
        rec = record['entries'][name]
        raw = base64.b64decode(rec['deflate_b64'])
        try:
            inflated = zlib.decompress(raw, -15)
        except zlib.error as error:
            raise SystemExit(f'recorded {name}: bad deflate: {error}')
        if inflated != content:
            raise SystemExit(f'recorded {name}: inflates to different bytes than {source}')
        if len(content) != rec['size'] or zlib.crc32(content) != rec['crc32']:
            raise SystemExit(f'recorded {name}: size/CRC-32 do not match {source}')
        entries.append(dict(name=name, version=20, flags=0, method=8,
                            crc=rec['crc32'], csize=len(raw), usize=rec['size'], raw=raw))
    return entries


def inject(path: Path, recorded: Path | None = None) -> dict:
    if recorded is None:
        with zipfile.ZipFile(path) as archive:
            entries = [(info.filename, archive.read(info.filename)) for info in archive.infolist()]
        names = {name for name, _ in entries}
        added = []
        for notice in NOTICES:
            source = ROOT / notice
            if source.is_file() and notice not in names:
                entries.append((notice, source.read_bytes()))
                added.append(notice)
        with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in entries:
                info = zipfile.ZipInfo(name, DATE)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                archive.writestr(info, content)
        count = len(entries)
    else:
        record = json.loads(recorded.read_text())
        entries = _read_entries(path)
        names = {entry['name'] for entry in entries}
        added = []
        for entry in _recorded_entries(record):
            if entry['name'] in names:
                continue
            if entry['method'] != 8 or entry['flags'] != 0:
                raise SystemExit(f'{path}: entry {entry["name"]} is not plain deflate')
            entries.append(entry)
            added.append(entry['name'])
        for entry in entries:
            if entry['method'] != 8 or entry['flags'] != 0:
                raise SystemExit(f'{path}: entry {entry["name"]} is not plain deflate')
        _write_entries(path, entries)
        count = len(entries)
    return dict(file=str(path), size=path.stat().st_size, added=added,
                entries=count,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('hmod', type=Path)
    parser.add_argument('--recorded', type=Path,
                        help='append recorded notice entries (deterministic across zlibs)')
    parser.add_argument('--record', type=Path,
                        help='write the archive\'s notice entries to this JSON and stop')
    parser.add_argument('--expect-sha256', default=None,
                        help='assert the rewritten archive has this SHA-256')
    parser.add_argument('--expect-recorded', action='store_true',
                        help='assert the SHA-256 recorded in the --recorded file')
    args = parser.parse_args()
    if args.record is not None:
        record = _record(args.hmod)
        args.record.write_text(json.dumps(record, indent=1) + '\n')
        print(f'{args.record}: recorded {len(record["entries"])} notice entries '
              f'from {record["source"]}')
        return 0
    expected = args.expect_sha256
    if args.expect_recorded:
        if args.recorded is None:
            parser.error('--expect-recorded needs --recorded')
        expected = json.loads(args.recorded.read_text()).get('package_sha256')
        if not expected:
            print(f'FAIL: {args.recorded} records no package_sha256', file=sys.stderr)
            return 1
    result = inject(args.hmod, args.recorded)
    print(f"{result['file']} size={result['size']} sha256={result['sha256']} "
          f"entries={result['entries']} added={','.join(result['added']) or 'none'}"
          + (f" expected={expected}" if expected else ''))
    if expected is not None and result['sha256'] != expected:
        print(f"FAIL: sha256 {result['sha256']} != expected {expected}", file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
