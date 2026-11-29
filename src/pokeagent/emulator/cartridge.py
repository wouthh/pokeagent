"""What kind of cartridge a ROM is, from its header: the bytes decide, never the file name."""

LOGO = bytes.fromhex(  # the Nintendo logo every Game Boy cartridge header carries at 0x104
    "ceed6666cc0d000b03730083000c000d0008111f8889000edccc6ee6ddddd999bbbb67636e0eecccdddc999fbbb9333e"
)


def platform(rom: bytes) -> str | None:
    """ "gb", "gbc" or "gba" when the cartridge header is valid, else None."""
    if len(rom) >= 0x150 and rom[0x104:0x134] == LOGO:
        check = 0
        for b in rom[0x134:0x14D]:
            check = (check - b - 1) & 0xFF
        if check == rom[0x14D]:
            return "gbc" if rom[0x143] & 0x80 else "gb"
    if len(rom) >= 0xC0 and rom[0xB2] == 0x96 and (-(sum(rom[0xA0:0xBD]) + 0x19)) & 0xFF == rom[0xBD]:
        return "gba"
    return None
