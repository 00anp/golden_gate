"""Builds a vbaProject.bin from plain VBA source, without needing Excel.

Implements the parts of [MS-OVBA] and [MS-CFB] that are needed. The project
carries only source code and no compiled cache (version 0xFFFF), so Excel
compiles it when the workbook is opened."""
import math
import struct
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

ModuleKind = Literal["standard", "workbook", "sheet"]
CODEPAGE: str = "cp1252"

# An unprotected project. CMG/DPB/GC are encoded with a key derived from the
# ID, so these four values only work together.
PROJECT_ID: str = "{8D807122-0657-42C8-BC6F-4B5FD08031C9}"
PROJECT_CMG: str = "DBD966ECE4F0E4F0E4F0E4F0"
PROJECT_DPB: str = "5557E86E18E919E919E9"
PROJECT_GC: str = "CFCD72F0961011111111EE"

REFERENCES: tuple[tuple[str, str], ...] = (
    ("stdole", r"*\G{00020430-0000-0000-C000-000000000046}#2.0#0#C:\Windows\System32\stdole2.tlb#OLE Automation"),
    ("Office", r"*\G{2DF8D04C-5BFA-101B-BDE5-00AA0044DE52}#2.0#0#"
               r"C:\Program Files\Common Files\Microsoft Shared\OFFICE16\MSO.DLL#Microsoft Office 16.0 Object Library"),
)
DOCUMENT_BASE: dict[str, str] = {
    "workbook": "0{00020819-0000-0000-C000-000000000046}",
    "sheet": "0{00020820-0000-0000-C000-000000000046}",
}


@dataclass(frozen=True)
class VbaModule:
    name: str
    kind: ModuleKind
    code: str


def module_source(module: VbaModule) -> bytes:
    """Source with the hidden attribute lines Excel expects, CRLF, cp1252."""
    lines = [f'Attribute VB_Name = "{module.name}"']
    if module.kind != "standard":
        lines += [f'Attribute VB_Base = "{DOCUMENT_BASE[module.kind]}"',
                  "Attribute VB_GlobalNameSpace = False", "Attribute VB_Creatable = False",
                  "Attribute VB_PredeclaredId = True", "Attribute VB_Exposed = True",
                  "Attribute VB_TemplateDerived = False", "Attribute VB_Customizable = True"]
    lines += module.code.replace("\r\n", "\n").rstrip("\n").split("\n")
    return ("\r\n".join(lines) + "\r\n").encode(CODEPAGE)


# --- [MS-OVBA] 2.4.1 compression -------------------------------------------

def _compress_chunk(chunk: bytes) -> bytes:
    out, pos, size = bytearray(), 0, len(chunk)
    seen: dict[bytes, list[int]] = {}   # 3-byte sequence -> earlier positions
    indexed = 0
    while pos < size:
        flags, tokens = 0, bytearray()
        for bit in range(8):
            if pos >= size:
                break
            bits = max(4, math.ceil(math.log2(pos))) if pos > 1 else 4
            max_len = (0xFFFF >> bits) + 3
            best_len, best_offset = 0, 0
            while indexed < pos:
                seen.setdefault(chunk[indexed:indexed + 3], []).append(indexed)
                indexed += 1
            for start in reversed(seen.get(chunk[pos:pos + 3], [])):
                offset, length = pos - start, 0
                while length < max_len and pos + length < size and chunk[start + length] == chunk[pos + length]:
                    length += 1
                if length > best_len:
                    best_len, best_offset = length, offset
            if best_len >= 3:
                tokens += struct.pack("<H", ((best_offset - 1) << (16 - bits)) | (best_len - 3))
                flags |= 1 << bit
                pos += best_len
            else:
                tokens.append(chunk[pos])
                pos += 1
        out.append(flags)
        out += tokens
    return bytes(out)


def compress(data: bytes) -> bytes:
    out = bytearray(b"\x01")
    for i in range(0, len(data), 4096):
        chunk = data[i:i + 4096]
        packed = _compress_chunk(chunk)
        if len(packed) < 4096:
            out += struct.pack("<H", 0xB000 | (len(packed) - 1)) + packed
        else:
            if len(chunk) != 4096:
                raise ValueError("The last chunk cannot be compressed")
            out += struct.pack("<H", 0x3FFF) + chunk
    return bytes(out)


# --- [MS-OVBA] 2.3.4.2 dir stream ------------------------------------------

def _record(record_id: int, payload: bytes = b"") -> bytes:
    return struct.pack("<HI", record_id, len(payload)) + payload


def _text(record_id: int, unicode_id: int, value: str) -> bytes:
    return _record(record_id, value.encode(CODEPAGE)) + _record(unicode_id, value.encode("utf-16-le"))


def _reference(name: str, libid: str) -> bytes:
    raw = libid.encode(CODEPAGE)
    return _text(0x16, 0x3E, name) + _record(0x0D, struct.pack("<I", len(raw)) + raw + bytes(6))


def dir_stream(modules: Sequence[VbaModule]) -> bytes:
    out = _record(0x01, struct.pack("<I", 1)) + _record(0x02, struct.pack("<I", 0x409))
    out += _record(0x14, struct.pack("<I", 0x409)) + _record(0x03, struct.pack("<H", 1252))
    out += _record(0x04, b"VBAProject") + _text(0x05, 0x40, "") + _text(0x06, 0x3D, "")
    out += _record(0x07, bytes(4)) + _record(0x08, bytes(4))
    out += struct.pack("<HIIH", 0x09, 4, 1, 1) + _text(0x0C, 0x3C, "")
    out += b"".join(_reference(name, libid) for name, libid in REFERENCES)
    out += _record(0x0F, struct.pack("<H", len(modules))) + _record(0x13, b"\xff\xff")
    for module in modules:
        out += _text(0x19, 0x47, module.name) + _text(0x1A, 0x32, module.name) + _text(0x1C, 0x48, "")
        out += _record(0x31, bytes(4)) + _record(0x1E, bytes(4)) + _record(0x2C, b"\xff\xff")
        out += _record(0x21 if module.kind == "standard" else 0x22) + _record(0x2B)
    return out + _record(0x10)


def project_stream(modules: Sequence[VbaModule]) -> bytes:
    lines = [f'ID="{PROJECT_ID}"']
    lines += [f"Module={m.name}" if m.kind == "standard" else f"Document={m.name}/&H00000000" for m in modules]
    lines += ['Name="VBAProject"', 'HelpContextID="0"', 'VersionCompatible32="393222000"', f'CMG="{PROJECT_CMG}"',
              f'DPB="{PROJECT_DPB}"', f'GC="{PROJECT_GC}"', "", "[Host Extender Info]",
              "&H00000001={3832D640-CF90-11CF-8E43-00A0C911005A};VBE;&H00000000", "", "[Workspace]"]
    lines += [f"{m.name}=0, 0, 0, 0, C" for m in modules]
    return ("\r\n".join(lines) + "\r\n").encode(CODEPAGE)


def project_wm_stream(modules: Sequence[VbaModule]) -> bytes:
    return b"".join(m.name.encode(CODEPAGE) + b"\0" + m.name.encode("utf-16-le") + b"\0\0" for m in modules) + b"\0\0"


# --- [MS-CFB] compound file -------------------------------------------------

SECTOR, MINI, CUTOFF = 512, 64, 4096
FREE, END, FAT_SECTOR = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD


@dataclass
class _Entry:
    name: str
    kind: int                    # 1 storage, 2 stream, 5 root
    data: bytes = b""
    left: int = FREE
    right: int = FREE
    child: int = FREE
    black: bool = True
    start: int = 0
    size: int = 0


def _tree(entries: list[_Entry], ids: list[int]) -> int:
    """Links sibling entries as a balanced red-black tree; returns its root."""
    ordered = sorted(ids, key=lambda i: (len(entries[i].name), entries[i].name.upper()))
    full_levels = (len(ordered) + 1).bit_length() - 1   # deeper nodes are red

    def link(part: list[int], depth: int) -> int:
        if not part:
            return FREE
        middle = len(part) // 2
        node = entries[part[middle]]
        node.black = depth < full_levels
        node.left, node.right = link(part[:middle], depth + 1), link(part[middle + 1:], depth + 1)
        return part[middle]

    return link(ordered, 0)


def _chain(first: int, count: int) -> list[int]:
    return [first + i + 1 for i in range(count - 1)] + [END] if count else []


def _pad(data: bytes, size: int) -> bytes:
    return data + bytes(-len(data) % size)


def compound_file(root_streams: dict[str, bytes], storage: str, storage_streams: dict[str, bytes]) -> bytes:
    entries = [_Entry("Root Entry", 5), _Entry(storage, 1)]
    entries += [_Entry(n, 2, d) for n, d in root_streams.items()]
    split = len(entries)
    entries += [_Entry(n, 2, d) for n, d in storage_streams.items()]
    entries[0].child = _tree(entries, list(range(1, split)))
    entries[1].child = _tree(entries, list(range(split, len(entries))))

    fat: list[int] = []
    body, mini_stream, mini_fat = bytearray(), bytearray(), []

    def add(data: bytes) -> int:
        if not data:
            return END
        start, padded = len(fat), _pad(data, SECTOR)
        fat.extend(_chain(start, len(padded) // SECTOR))
        body.extend(padded)
        return start

    for entry in entries[2:]:
        entry.size = len(entry.data)
        if entry.size >= CUTOFF:
            entry.start = add(entry.data)
        elif entry.size:
            entry.start = len(mini_fat)
            padded = _pad(entry.data, MINI)
            mini_fat.extend(_chain(entry.start, len(padded) // MINI))
            mini_stream.extend(padded)
        else:
            entry.start = END
    entries[0].start, entries[0].size = add(bytes(mini_stream)), len(mini_stream)

    mini_bytes = struct.pack(f"<{len(mini_fat)}I", *mini_fat)
    mini_bytes += b"\xff" * (-len(mini_bytes) % SECTOR)
    mini_fat_start = add(mini_bytes)

    directory = bytearray()
    for entry in entries:
        name = entry.name.encode("utf-16-le") + b"\0\0"
        directory += name.ljust(64, b"\0")
        directory += struct.pack("<HBBIII", len(name), entry.kind, int(entry.black), entry.left, entry.right,
                                 entry.child)
        directory += bytes(16 + 4 + 16) + struct.pack("<IQ", entry.start, entry.size)
    while len(directory) % SECTOR:
        directory += bytes(68) + struct.pack("<III", FREE, FREE, FREE) + bytes(48)
    directory_start = add(bytes(directory))

    fat_sectors = 1
    while (len(fat) + fat_sectors) * 4 > fat_sectors * SECTOR:
        fat_sectors += 1
    if fat_sectors > 109:
        raise ValueError("The VBA project is too large")
    fat_start = len(fat)
    fat.extend([FAT_SECTOR] * fat_sectors)
    fat.extend([FREE] * (fat_sectors * SECTOR // 4 - len(fat)))

    header = bytes.fromhex("D0CF11E0A1B11AE1") + bytes(16)
    header += struct.pack("<HHHHH6xIIIIIIIII", 0x3E, 3, 0xFFFE, 9, 6, 0, fat_sectors, directory_start, 0, CUTOFF,
                          mini_fat_start, len(mini_bytes) // SECTOR, END, 0)
    difat = [fat_start + i for i in range(fat_sectors)] + [FREE] * (109 - fat_sectors)
    header += struct.pack("<109I", *difat)
    return header + bytes(body) + struct.pack(f"<{len(fat)}I", *fat)


def build_vba_project(modules: Sequence[VbaModule]) -> bytes:
    vba = {m.name: compress(module_source(m)) for m in modules}
    vba["_VBA_PROJECT"] = bytes.fromhex("CC61FFFF000000")
    vba["dir"] = compress(dir_stream(modules))
    return compound_file({"PROJECT": project_stream(modules), "PROJECTwm": project_wm_stream(modules)}, "VBA", vba)
