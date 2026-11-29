"""The Gen 3 text encoding and the name tables of a Ruby, Sapphire, Emerald, FireRed or LeafGreen ROM, found by
scanning (no game text or ROM offsets are stored here, so a dump that differs from the pret builds still works).

A table is located by the encoded text of its first entry plus the stride between entries, and confirmed by its
second entry. The base stats table has no text, so it is found at a fixed distance from the species names (the games
lay these tables out the same way) and confirmed by its shape.
"""

import re

GAME_CODES = {b"AXVE": "rs", b"AXPE": "rs", b"BPEE": "e", b"BPRE": "frlg", b"BPGE": "frlg"}
ROM_BASE = 0x08000000

CHARMAP = {0x00: " ", 0xAB: "!", 0xAC: "?", 0xAD: ".", 0xAE: "-", 0xAF: "·", 0xB0: "…", 0xB1: "“", 0xB2: "”"}
CHARMAP |= {0xB3: "‘", 0xB4: "’", 0xB5: "♂", 0xB6: "♀", 0xB7: "¥", 0xB8: ",", 0xB9: "×", 0xBA: "/", 0xEF: "▶"}  # noqa: RUF001
CHARMAP |= {0xF0: ":", 0x1B: "é", 0x2D: "&", 0x2E: "+", 0x34: "LV", 0x35: "=", 0x36: ";", 0x53: "PK", 0x54: "MN"}
CHARMAP |= {0x5B: "%", 0x5C: "(", 0x5D: ")", 0x79: "↑", 0x7A: "↓", 0x7B: "←", 0x7C: "→", 0xF1: "Ä", 0xF2: "Ö"}
CHARMAP |= {0xF3: "Ü", 0xF4: "ä", 0xF5: "ö", 0xF6: "ü"}
CHARMAP |= {0xA1 + i: str(i) for i in range(10)}
CHARMAP |= {0xBB + i: chr(ord("A") + i) for i in range(26)} | {0xD5 + i: chr(ord("a") + i) for i in range(26)}
ENCODE = {text: byte for byte, text in CHARMAP.items() if len(text) == 1}
# 0xFC <code> <arguments>: the number of argument bytes of each extended control code (0x09 waits for a button)
CTRL_ARGS = {1: 1, 2: 1, 3: 1, 4: 3, 5: 1, 6: 1, 8: 1, 0xB: 2, 0xC: 1, 0xD: 1, 0xE: 1, 0x10: 2, 0x11: 1}
CTRL_ARGS |= {0x12: 1, 0x13: 1, 0x14: 1}
PARAGRAPH, SCROLL, END = 0xFB, 0xFA, 0xFF


def decode(data: bytes) -> str:
    """Game text to str up to the 0xFF terminator. Paragraph and scroll breaks become newlines; control codes are
    dropped (a 0xFD placeholder shows as {n}); unknown codes become '·'."""
    out, i = [], 0
    while i < len(data) and data[i] != END:
        b = data[i]
        if b in (0xFE, PARAGRAPH, SCROLL):
            out.append("\n")
        elif b == 0xFD:
            out.append(f"{{{data[i + 1]}}}" if i + 1 < len(data) else "")
            i += 1
        elif b == 0xFC:
            i += 1 + CTRL_ARGS.get(data[i + 1] if i + 1 < len(data) else 0, 0)
        elif b in (0xF8, 0xF9):  # a keypad icon or an extra symbol takes one more byte
            out.append("·")
            i += 1
        else:
            out.append(CHARMAP.get(b, "·"))
        i += 1
    return "".join(out)


def encode(text: str) -> bytes:
    return bytes(ENCODE[c] for c in text) + bytes([END])


# lower-case letters to capitals, to find a name whatever case the ROM writes it in (hacks write "Master Ball")
FOLD = bytes(b - 0x1A if 0xD5 <= b <= 0xEE else b for b in range(256))
MAX_NAMES = 4096


def find_all(rom: bytes, needle: bytes):
    start = rom.find(needle)
    while start >= 0:
        yield start
        start = rom.find(needle, start + 1)


def is_name(record: bytes, padded: bool = True) -> bool:
    """Text, the 0xFF terminator and (`padded`) nothing but padding after it: how a name table's record is written."""
    end = record.find(END)
    return end >= 1 and max(record[:end]) < 0xF7 and not (padded and record[end + 1 :].strip(b"\x00\xff"))


def run_length(rom: bytes, base: int, stride: int, width: int | None = None, padded: bool = True) -> int:
    """How many records of `stride` bytes from `base` hold a name (in their first `width` bytes): where the table ends."""
    width = width or stride
    count = 0
    while count < MAX_NAMES and base + stride * count + width <= len(rom):
        if not is_name(rom[base + stride * count : base + stride * count + width], padded):
            break
        count += 1
    return count


def referenced(rom: bytes, offset: int) -> int:
    """How many words of the ROM hold the address of `offset` (the pointers game code loads a table through)."""
    pointer = (ROM_BASE + offset).to_bytes(4, "little")
    return sum(at % 4 == 0 for at in find_all(rom, pointer))


def find_names(rom: bytes, first: str, second: str, index: int, minimum: int, strides=range(7, 41)):
    """(base, stride, count) of the table of names whose entry `index` is `first` and the next `second` (any letter
    case, any entry size): the candidate whose names run longest, then the wider entry (a hack keeps the vanilla table
    and may keep a shortened copy of the new one). `minimum` rejects a table shorter than the game's own."""
    folded, best = rom.translate(FOLD), None
    for at in find_all(folded, encode(first)):
        for stride in strides:
            base = at - stride * index
            if base >= 0 and folded.startswith(encode(second)[:-1], base + stride * (index + 1)):
                count = run_length(rom, base, stride)
                if count >= minimum and (best is None or (count, stride) > best[:2]):
                    best = (count, stride, base)
    return best and (best[2], best[1], best[0])


def find_items(rom: bytes, minimum: int):
    """(base, stride, name width, count) of the item table: records whose name field is followed by the item's own ID
    (MASTER BALL, ULTRA BALL and GREAT BALL are 1, 2 and 3), the sizes being whatever the ROM has."""
    folded, best = rom.translate(FOLD), None
    for at in find_all(folded, encode("MASTER BALL")):
        for stride in range(30, 65):
            if not folded.startswith(encode("ULTRA BALL")[:-1], at + stride):
                continue
            for width in range(12, stride - 1):
                ids = [
                    int.from_bytes(rom[at + stride * i + width : at + stride * i + width + 2], "little")
                    for i in range(3)
                ]
                if ids == [1, 2, 3]:
                    count = run_length(rom, at - stride, stride, width, padded=False)
                    if count >= minimum and (best is None or count > best[3]):
                        best = (at - stride, stride, width, count)
                    break
    return best


def find_pointer_table(rom: bytes, first: str, second: str, index: int = 0, stride: int = 4, at: int = 0) -> int | None:
    """File offset of entry 0 of a table whose entry `index` holds a pointer to the text `first` and the next entry a
    pointer to `second` (`stride` 4: plain pointers; 8: a pointer at offset `at` of each record), in any letter case."""
    folded = rom.translate(FOLD)
    for text in find_all(folded, encode(first)):
        for slot in find_all(rom, (ROM_BASE + text).to_bytes(4, "little")):
            base = slot - at - stride * index
            nxt = base + at + stride * (index + 1)
            if base >= 0 and nxt + 4 <= len(rom):
                target = int.from_bytes(rom[nxt : nxt + 4], "little") - ROM_BASE
                if target >= 0 and folded[target : target + len(second)] == encode(second)[: len(second)]:
                    return base
    return None


def pointer_count(rom: bytes, base: int, stride: int = 4, at: int = 0) -> int:
    """How many records from `base` hold a pointer into the ROM: the end of a table of pointers."""
    count = 0
    while count < MAX_NAMES and base + at + stride * count + 4 <= len(rom):
        pointer = int.from_bytes(rom[base + at + stride * count : base + at + stride * count + 4], "little")
        if not ROM_BASE <= pointer < ROM_BASE + len(rom):
            break
        count += 1
    return count


COUNTS = {"species": 412, "moves": 355, "types": 18, "abilities": 78, "natures": 25}
ITEM_COUNTS = {"rs": 349, "e": 377, "frlg": 375}
BASE_STATS_SIZE = 28


def stats_shape_ok(rom: bytes, base: int, stride: int = BASE_STATS_SIZE, kinds: int = 18) -> bool:
    """Whether `base` looks like the base stats table: entries whose pair of types (bytes 6 and 7) agrees within an
    evolution line (species 1-3, 4-5 and 7-9) and differs between the lines."""
    if base < 0 or base + stride * 10 > len(rom):
        return False
    pairs = [tuple(rom[base + stride * i + 6 : base + stride * i + 8]) for i in range(1, 10)]
    lines = [pairs[0:3], pairs[3:5], pairs[6:9]]
    same = all(len(set(line)) == 1 and all(t < kinds for t in line[0]) for line in lines)
    return same and len({line[0] for line in lines}) == 3


def find_stats(rom: bytes, types: list[str]):
    """(base, stride) of the base stats table, which has no text: entries of any size whose type bytes agree within
    the evolution lines (`stats_shape_ok`) and open with the type pair of species 1, GRASS and POISON as the type
    names number them. The copy that code points at most wins (a hack keeps the vanilla table beside its own)."""
    kinds = [t.upper() for t in types]
    if not {"GRASS", "POISON"} <= set(kinds):
        return None
    pair = bytes([kinds.index("GRASS"), kinds.index("POISON")])
    best = None
    for at in find_all(rom, pair):
        for stride in range(24, 65):
            base = at - 6 - stride
            if (
                base >= 0
                and rom[at + stride : at + stride + 2] == pair
                and stats_shape_ok(rom, base, stride, len(kinds))
            ):
                score = referenced(rom, base)
                if best is None or score > best[0]:
                    best = (score, base, stride)
    return best and best[1:]


def ability_fields(rom: bytes, stats: int, stride: int, abilities: list[str]):
    """(offset, width) of the two ability IDs in a base stats entry, or None. The offset is where species 1, 4 and 7
    hold the IDs of OVERGROW, BLAZE and TORRENT (found by name in the ability table); the width, 1 or 2 bytes, is
    where a species with two abilities (RATTATA, GROWLITHE and PSYDUCK) has its second one."""
    names = [a.upper() for a in abilities]
    wanted = {1: "OVERGROW", 4: "BLAZE", 7: "TORRENT"}
    seconds = {19: "GUTS", 58: "FLASH FIRE", 54: "CLOUD NINE"}
    if not set(wanted.values()) <= set(names):
        return None

    def at(species: int, offset: int) -> int:
        return rom[stats + stride * species + offset]

    for offset in range(8, stride - 2):
        if all(at(i, offset) == names.index(n) for i, n in wanted.items()):
            for width in (1, 2):
                if any(n in names and at(i, offset + width) == names.index(n) for i, n in seconds.items()):
                    return offset, width
    return None


def find_tables(rom: bytes) -> dict | None:
    """The name tables of a Gen 3 ROM (family, then each table's start, entry size and length), or None if it is none.
    Nothing here is a ROM offset or a count: the ROM says where its tables are, how big and how long."""
    family = GAME_CODES.get(rom[0xAC:0xB0])
    if family is None or len(rom) < 0x1000000:
        return None
    species = find_names(rom, "BULBASAUR", "IVYSAUR", 1, COUNTS["species"], strides=range(10, 24))
    moves = find_names(rom, "POUND", "KARATE CHOP", 1, COUNTS["moves"])
    types = find_names(rom, "NORMAL", "FIGHT", 0, COUNTS["types"], strides=range(6, 16))
    abilities = find_names(rom, "STENCH", "DRIZZLE", 1, COUNTS["abilities"])
    items = find_items(rom, ITEM_COUNTS[family])
    natures = find_pointer_table(rom, "HARDY", "LONELY")
    if family == "frlg":
        maps, step, at = find_pointer_table(rom, "PALLET TOWN", "VIRIDIAN CITY"), 4, 0
    else:  # 8-byte records {x, y, width, height, name*}; section 16 is ROUTE 101
        maps, step, at = find_pointer_table(rom, "ROUTE 101", "ROUTE 102", index=16, at=4, stride=8), 8, 4
    if None in (species, moves, items, types, abilities, maps):
        return None
    stats = find_stats(rom, names(rom, types[0], types[1], types[2]))
    if stats is None:
        return None
    sections = pointer_count(rom, maps, step, at)
    named = names(rom, abilities[0], abilities[1], abilities[2])
    return {
        "family": family,
        "species": species[0],
        "moves": moves[0],
        "items": items[0],
        "types": types[0],
        "abilities": abilities[0],
        "natures": natures,
        "maps": maps,
        "stats": stats[0],
        "strides": {
            "species": species[1],
            "moves": moves[1],
            "items": items[1],
            "types": types[1],
            "abilities": abilities[1],
            "stats": stats[1],
            "maps": step,
        },
        "counts": {
            "species": species[2],
            "moves": moves[2],
            "items": items[3],
            "types": types[2],
            "abilities": abilities[2],
            "maps": sections,
        },
        "item_width": items[2],
        "ability_at": ability_fields(rom, stats[0], stats[1], named),
        "map_at": at,
    }


def names(rom: bytes, base: int, stride: int, count: int) -> list[str]:
    return [decode(rom[base + stride * i : base + stride * (i + 1)]) for i in range(count)]


def pointed_names(rom: bytes, base: int, count: int, stride: int = 4, at: int = 0) -> list[str]:
    """Names read through a pointer table (`stride`-byte records with a pointer at `at`)."""
    out = []
    for i in range(count):
        pointer = int.from_bytes(rom[base + stride * i + at : base + stride * i + at + 4], "little") - ROM_BASE
        out.append(decode(rom[pointer : pointer + 40]) if 0 <= pointer < len(rom) else "")
    return out


RE_GAP = re.compile(r"\s+")


def clean(name: str) -> str:
    """A name from the game as one tidy line (Ruby and Sapphire put layout codes inside some map names)."""
    return RE_GAP.sub(" ", name).strip()
