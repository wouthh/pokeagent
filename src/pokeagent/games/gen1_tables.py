"""Find the ROM tables of an English Gen 1 game (Red, Blue, Yellow and hacks built on them) by scanning the ROM.

Every table is located by facts in the ROM itself, not by a per-dump address or count: the species names are the one
run of at least 190 ten-byte text records, the move and item names are the run of 0x50-terminated strings that starts
with POUND and MASTER BALL (in any letter case: hacks write "Master Ball"), the type names are reached through the
little-endian pointer table whose first entries point to NORMAL, FIGHTING and FLYING wherever those strings sit, and
the tile pair and ledge tables by the shape of their rows. Each name list ends where its text ends, so a hack that adds
items, moves, types or species gets all of them (`table_counts`). A ROM where any table is missing, or a name list is
shorter than the vanilla one (engine IDs never shrink), is not an English Gen 1 game.
"""

import re
from functools import cache

Where = tuple[int, int]  # (ROM bank, address) as the game's own tables are written

_LETTERS = {chr(65 + i): 0x80 + i for i in range(26)} | {chr(97 + i): 0xA0 + i for i in range(26)}
_CHARS = _LETTERS | {" ": 0x7F, "é": 0xBA, "♂": 0xEF, "♀": 0xF5, ".": 0xE8, "-": 0xE3, "'": 0xE0}
_CHARS |= {str(i): 0xF6 + i for i in range(10)}
# the bytes that may appear in a name: the above plus the PK/MN/?/!/x/./,/() glyphs, PKMN, POKé and a dot
_TEXT = bytes(
    sorted(
        {
            *_CHARS.values(),
            0xE1,
            0xE2,
            0xE6,
            0xE7,
            0xF1,
            0xF3,
            0xF4,
            0x9A,
            0x9B,
            0x9C,
            0xBB,
            0xBC,
            0xBD,
            0x4A,
            0x54,
            0xF2,
        }
    )
)
_CLASS = bytes(ord("T") if b in _TEXT else ord("P") if b == 0x50 else ord("x") for b in range(256))
# ten bytes: 1-10 text bytes padded with 0x50 (KANGASKHAN fills all ten and has no padding)
_RECORD = "(?:T{10}|" + "|".join(f"T{{{n}}}P{{{10 - n}}}" for n in range(1, 10)) + ")"
# the vanilla sizes are lower bounds; an ID is one byte, and items from 0xC4 on are the HMs and TMs
_MIN_SPECIES, _MIN_ITEMS, _MIN_MOVES, _MIN_TYPES = 190, 0x61, 165, 0x1B
_MAX_SPECIES, _MAX_ITEMS, _MAX_MOVES, _MAX_TYPES = 255, 0xC3, 255, 255
_SPECIES_RUN = re.compile(f"(?:{_RECORD}){{{_MIN_SPECIES},{_MAX_SPECIES}}}".encode())
# lower-case letters to upper case, to find a name whatever case the hack writes it in
_FOLD = bytes(b - 0x20 if 0xA0 <= b <= 0xB9 else b for b in range(256))
# ledge rows are (facing, standing tile, ledge tile, joypad bit) where the joypad bit matches the facing, then 0xFF
_LEDGES = re.compile(rb"(?:\x00.{2}\x80|\x04.{2}\x40|\x08.{2}\x20|\x0c.{2}\x10){3,}\xff", re.S)
# tile-pair rows are (tileset, tile, tile) then 0xFF; the table is the longest such run in the home bank
_PAIRS = re.compile(rb"(?:[\x00-\x17].{2}){6,}\xff", re.S)


def _enc(text: str) -> bytes:
    return bytes(_CHARS[c] for c in text)


def _tile_pairs(rom: bytes) -> int | None:
    runs = [m for m in _PAIRS.finditer(rom[:0x4000])]
    return max(runs, key=lambda m: m.end() - m.start()).start() if runs else None


def _ledges(rom: bytes) -> int | None:
    return m.start() if (m := _LEDGES.search(rom)) else None


def where(offset: int) -> Where:
    return (0, offset) if offset < 0x4000 else (offset // 0x4000, 0x4000 + offset % 0x4000)


def _names(rom: bytes, start: int, cap: int, width: int = 15) -> int:
    """How many 0x50-terminated text strings (under `width` bytes each) run on from `start`, at most `cap`. A hack
    blanks the names of IDs it does not use, so empty strings count when a named one follows."""
    n = named = 0
    while n < cap:
        end = rom.find(b"\x50", start, start + width)
        if end < start or rom[start:end].translate(None, _TEXT):
            break
        n += 1
        named = n if end > start else named
        start = end + 1
    return named


def _name_list(rom: bytes, first: str, floor: int, cap: int) -> int | None:
    for m in re.finditer(re.escape(_enc(first) + b"\x50"), rom.translate(_FOLD)):
        if _names(rom, m.start(), cap) >= floor:
            return m.start()
    return None


def _file_offset(bank: int, addr: int) -> int:
    return addr if bank == 0 else bank * 0x4000 + addr - 0x4000


def _type_pointers(rom: bytes, at: int, bank: int) -> list[int]:
    """The bank-local pointers of the table at `at` that lead to a text string (a blank one too), up to the first that
    does not."""
    out = []
    while (
        len(out) < _MAX_TYPES
        and (p := int.from_bytes(rom[at + 2 * len(out) : at + 2 * len(out) + 2], "little")) < 0x8000
    ):
        o = _file_offset(bank, p)
        if (bank and p < 0x4000) or not (rom[o] == 0x50 or _names(rom, o, 1)):
            break
        out.append(p)
    while out and rom[_file_offset(bank, out[-1])] == 0x50:  # a blank slot counts only when a named one follows
        out.pop()
    return out


def _types(rom: bytes) -> int | None:
    """The pointer table of the type names: its first three entries lead to NORMAL, FIGHTING and FLYING."""
    names = [_enc(n) + b"\x50" for n in ("NORMAL", "FIGHTING", "FLYING")]
    folded = rom.translate(_FOLD)
    for m in re.finditer(re.escape(names[0]), folded):
        bank, addr = where(m.start())
        start = bank * 0x4000 if bank else 0
        at = rom.find(addr.to_bytes(2, "little"), start, start + 0x4000)
        while 0 <= at < start + 0x4000 - 4:
            nxt = [int.from_bytes(rom[at + 2 * i : at + 2 * i + 2], "little") for i in (1, 2)]
            if all(
                0 < p < 0x8000 and folded.startswith(n, _file_offset(bank, p))
                for p, n in zip(nxt, names[1:], strict=True)
            ):
                return at
            at = rom.find(addr.to_bytes(2, "little"), at + 1, start + 0x4000)
    return None


@cache
def find_tables(rom: bytes) -> dict[str, Where] | None:
    """Where the ROM tables are (species, items, moves, types, tile_pairs, ledges), or None if one is missing."""
    species = _SPECIES_RUN.search(rom.translate(_CLASS))
    found = {
        "species": species and species.start(),
        "items": _name_list(rom, "MASTER BALL", _MIN_ITEMS, _MAX_ITEMS),
        "moves": _name_list(rom, "POUND", _MIN_MOVES, _MAX_MOVES),
        "types": _types(rom),
        "tile_pairs": _tile_pairs(rom),
        "ledges": _ledges(rom),
    }
    return None if any(v is None for v in found.values()) else {k: where(v) for k, v in found.items()}


@cache
def table_counts(rom: bytes) -> dict[str, int]:
    """How many species, items, moves and types the ROM names, each read to the end of its own table."""
    found = find_tables(rom)
    if found is None:
        raise ValueError("not an English Gen 1 game")
    at = {k: _file_offset(*v) for k, v in found.items()}
    return {
        "species": len(_SPECIES_RUN.match(rom.translate(_CLASS), at["species"]).group()) // 10,
        "items": _names(rom, at["items"], _MAX_ITEMS),
        "moves": _names(rom, at["moves"], _MAX_MOVES),
        "types": len(_type_pointers(rom, at["types"], found["types"][0])),
    }


def _name_at(rom: bytes, bank: int, addr: int) -> int | None:
    """File offset of the name (possibly blank) a bank-local pointer leads to, or None when no text string is there."""
    at = _file_offset(bank, addr)
    end = rom.find(b"\x50", at, at + 20)
    return at if 0x4000 <= addr < 0x8000 and end >= at and not rom[at:end].translate(None, _TEXT) else None


def _indoor(rom: bytes, bank: int, p: int) -> list[tuple[int, int]] | None:
    """The 4-byte entries (map ID bound, position, name pointer) from `p`, ascending and ended by 0xFF, or None."""
    entries, last = [], -1
    while len(rom) > p + 4 and rom[p] > last and rom[p] != 0xFF:
        if (n := _name_at(rom, bank, int.from_bytes(rom[p + 2 : p + 4], "little"))) is None:
            return None
        entries.append((rom[p], n))
        last, p = rom[p], p + 4
    return entries if len(entries) >= 10 and rom[p] == 0xFF else None


@cache
def map_locations(rom: bytes) -> tuple[list[int | None], list[tuple[int, int]]] | None:
    """The Town Map's location names, which the engine keeps in two tables of one bank: one 3-byte entry (position,
    name pointer) per outdoor map ID (a hack may leave a pointer unused), then 4-byte entries (last map ID, position,
    name pointer) that name the indoor maps up to that ID, ended by 0xFF. Returns (name offsets by outdoor map ID,
    [(map ID bound, name offset)]), found by that shape, or None."""
    for at in range(0x4000, len(rom) - 0x100):
        bank = at // 0x4000
        if rom[at + 2] & 0xC0 != 0x40:  # the first pointer may be unused too: it still holds map ID 0
            continue
        outdoor = []
        for k in range(1, 0x100):  # the outdoor table ends where the indoor one starts
            p = at + 3 * k - 3
            if p + 3 > len(rom) or rom[p + 2] & 0xC0 != 0x40:
                break
            outdoor.append(_name_at(rom, bank, int.from_bytes(rom[p + 1 : p + 3], "little")))
            if k >= 30 and (indoor := _indoor(rom, bank, p + 3)):
                # the start is only certain where the bank's code loads it (`ld hl, start`): a stray entry-shaped
                # run before the real table would otherwise shift every outdoor map ID
                ref = b"\x21" + (0x4000 + at % 0x4000).to_bytes(2, "little")
                if ref in rom[bank * 0x4000 : bank * 0x4000 + 0x4000]:
                    return outdoor, indoor
    return None
