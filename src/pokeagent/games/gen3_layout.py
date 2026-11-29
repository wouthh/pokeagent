"""Where a running Gen 3 game keeps its state, found from the game's own data when the family's addresses do not fit
(a hack that rebuilt the game moves its variables). Each finder reads copies of IWRAM and EWRAM and the ROM, looks for
the shape the game gives that variable, and answers an address only when the shape holds; the caller never gets a
guess. The shapes are the game's structures, not addresses: the map header holds ROM pointers to its layout and events,
the backup layout is the ROM layout's size plus its border, the player's block opens with the name, and so on."""

import struct

IWRAM, EWRAM = 0x03000000, 0x02000000
ROM_BASE = 0x08000000
PLAYER_NAME_SIZE = 8


def _name_ok(data: bytes) -> bool:
    end = data.find(0xFF)
    return end >= 1 and data[0] != 0 and max(data[:end]) < 0xF7


def _rom_pointer(rom: bytes, value: int, size: int = 1) -> int | None:
    offset = value - ROM_BASE
    return offset if offset >= 0 and value < 0x0A000000 and offset + size <= len(rom) else None


def find_header(ewram: bytes, rom: bytes) -> tuple[int, int, int] | None:
    """(address, layout width, layout height) of `gMapHeader`: 0x1C bytes opening with ROM pointers to the map layout
    (a width and height in the ROM), its events and its scripts, then connections (or none)."""
    for at in range(0, len(ewram) - 0x1C, 4):
        layout, events, scripts, connections = struct.unpack_from("<4I", ewram, at)
        where = _rom_pointer(rom, layout, 0x18)
        if where is None or _rom_pointer(rom, events, 12) is None or _rom_pointer(rom, scripts) is None:
            continue
        if connections and _rom_pointer(rom, connections, 8) is None:
            continue
        width, height = struct.unpack_from("<ii", rom, where)
        if 0 < width <= 500 and 0 < height <= 500:
            return EWRAM + at, width, height
    return None


def find_backup_layout(iwram: bytes, width: int, height: int) -> int | None:
    """Address of `gBackupMapLayout` in IWRAM: the ROM layout's width + 15 and height + 14 (a border of the
    neighbouring maps) and a pointer to the grid in EWRAM."""
    for at in range(0, len(iwram) - 12, 4):
        w, h, grid = struct.unpack_from("<iiI", iwram, at)
        if (w, h) == (width + 15, height + 14) and EWRAM <= grid < EWRAM + 0x40000:
            return IWRAM + at
    return None


def find_blocks(iwram: bytes, ewram: bytes, width: int, height: int) -> tuple[int, int] | None:
    """(`gSaveBlock1Ptr`, `gSaveBlock2Ptr`) in IWRAM. Block 2 opens with the player's name and gender (0 or 1); block 1
    is the pointer beside it whose block opens with a position inside the current map (x, y of `struct Coords16`)."""
    words = struct.unpack_from(f"<{len(iwram) // 4}I", iwram)
    for index, pointer in enumerate(words):
        if EWRAM <= pointer < EWRAM + 0x40000 - 0x20 and _name_ok(ewram[pointer - EWRAM : pointer - EWRAM + 8]):
            if ewram[pointer - EWRAM + 8] > 1:
                continue
            for other in (index - 1, index + 1):
                if 0 <= other < len(words) and EWRAM <= words[other] < EWRAM + 0x40000 - 8:
                    x, y = struct.unpack_from("<hh", ewram, words[other] - EWRAM)
                    if 0 <= x < width and 0 <= y < height:
                        return IWRAM + 4 * other, IWRAM + 4 * index
    return None


def find_main(iwram: bytes, rom: bytes) -> int | None:
    """Address of `gMain` in IWRAM: callback1 and callback2 (0 or Thumb code in the ROM) and the vblank callback (Thumb
    code), at the address the ROM's code loads most often among those."""
    best = None
    for at in range(0, len(iwram) - 0x440, 4):
        callback1, callback2, saved, vblank = struct.unpack_from("<4I", iwram, at)
        thumb = [_rom_pointer(rom, v) is not None and v & 1 for v in (callback2, vblank)]
        if all(thumb) and all(v == 0 or (_rom_pointer(rom, v) is not None and v & 1) for v in (callback1, saved)):
            refs = rom.count((IWRAM + at).to_bytes(4, "little"))
            if refs >= 50 and (best is None or refs > best[0]):
                best = (refs, IWRAM + at)
    return best and best[1]


def find_objects(ewram: bytes, x: int, y: int) -> int | None:
    """Address of `gObjectEvents` (16 records of 0x24 bytes), whose first record is the player's: active, the player
    flag set and its coordinates the map position plus the 7 tiles of border."""
    for at in range(0, len(ewram) - 0x24 * 16, 4):
        if ewram[at] & 1 and ewram[at + 2] & 1 and struct.unpack_from("<hh", ewram, at + 0x10) == (x + 7, y + 7):
            return EWRAM + at
    return None


def find_key(ewram: bytes, sb1: int, sb2: int, money: int, limit: int = 0x1000) -> int | None:
    """The offset in block 2 of the key that money and bag quantities are XORed with: the one word that turns the stored
    money (at `money` in block 1) into a plausible amount, if only one does."""
    raw = struct.unpack_from("<I", ewram, sb1 - EWRAM + money)[0]
    hits = {
        at
        for at in range(0, limit, 4)
        if (key := struct.unpack_from("<I", ewram, sb2 - EWRAM + at)[0]) and raw ^ key <= 999_999
    }
    values = {struct.unpack_from("<I", ewram, sb2 - EWRAM + at)[0] for at in hits}
    return min(hits) if len(values) == 1 else None


def find_party(ewram: bytes, decode, name: bytes, trainer_id: bytes) -> tuple[int, int] | None:
    """(`gPlayerParty`, `gPlayerPartyCount`): 100-byte Pokémon that `decode` reads, the first caught by this player (its
    trainer ID and the name of its trainer are the player's), as many as the count byte just before the array says
    (padding of up to 3 bytes), the rest of the six slots empty. The enemy party is the same shape but its
    trainer is someone else, which is how the two are told apart."""
    for at in range(4, len(ewram) - 600, 4):
        mon = ewram[at : at + 100]
        if mon[4:8] != trainer_id or mon[0x14 : 0x14 + len(name)] != name or not decode(mon):
            continue
        count = next(
            (
                n
                for n in range(1, 7)
                if not any(ewram[at + 100 * n : at + 600]) and decode(ewram[at + 100 * (n - 1) : at + 100 * n])
            ),
            0,
        )
        if count and all(decode(ewram[at + 100 * i : at + 100 * (i + 1)]) for i in range(count)):
            slot = next((at - back for back in range(1, 5) if ewram[at - back] == count), None)
            if slot is not None:
                return EWRAM + at, EWRAM + slot
    return None
