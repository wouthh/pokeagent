"""Gen 1 versions: Red, Blue, Yellow and hacks of their engine are told apart by scanning the ROM itself.
The ROM tests use dumps in the main checkout's ignored roms/ folder and skip without them."""

import pytest

from pokeagent.games import gen1_tables, identify
from pokeagent.games.gen1_tables import find_tables, table_counts
from pokeagent.games.pokemon_gen1 import RAM_LAYOUTS, Gen1, layout_problems
from pokeagent.play import draw_variety

RED_BLUE = {
    "species": (0x07, 0x421E),
    "items": (0x01, 0x472B),
    "moves": (0x2C, 0x4000),
    "types": (0x09, 0x7DAE),
    "tile_pairs": (0x00, 0x0C7E),
    "ledges": (0x06, 0x66CF),
}
YELLOW = {
    "species": (0x3A, 0x4000),
    "items": (0x01, 0x45B7),
    "moves": (0x2F, 0x4000),
    "types": (0x09, 0x7D63),
    "tile_pairs": (0x00, 0x0ADA),
    "ledges": (0x06, 0x6851),
}


def test_the_yellow_layout_is_one_lower_from_the_walk_counter_on():
    red, yellow = RAM_LAYOUTS["red-blue"], RAM_LAYOUTS["yellow"]
    assert yellow["WALK_COUNTER"] == red["WALK_COUNTER"] - 1 == 0xCFC4
    assert all(yellow[name] == red[name] - 1 for name in red)
    assert yellow["PARTY_COUNT"] == 0xD162 and yellow["CUR_MAP"] == 0xD35D


def test_noise_and_other_bytes_are_not_a_gen_1_game():
    assert find_tables(b"not a rom") is None and not Gen1.recognises(bytes(1 << 20))
    with pytest.raises(ValueError, match="unsupported ROM"):
        identify(bytes(1 << 20))


@pytest.mark.parametrize(
    ("name", "tables"),
    [
        ("Pokemon Red.gb", RED_BLUE),
        ("Pokemon Blue.gb", RED_BLUE),
        ("Pokemon Yellow.gbc", YELLOW),
        ("01 Pokemon Blue Kaizo Version.gb", RED_BLUE),  # a Blue hack: gameplay data changed, the tables did not move
    ],
)
def test_the_scanner_finds_the_known_tables(find_rom, name, tables):
    rom = find_rom(name).read_bytes()
    assert find_tables(rom) == tables and Gen1.recognises(rom)


@pytest.mark.parametrize("name", ["Pokemon Gold.gbc", "Pokemon Crystal.gbc"])
def test_gen_2_is_not_recognised_as_gen_1(find_rom, name):
    assert not Gen1.recognises(find_rom(name).read_bytes())


def test_an_unknown_dump_of_the_engine_is_a_named_hack(find_rom):
    adapter = identify(find_rom("01 Pokemon Blue Kaizo Version.gb").read_bytes())
    assert adapter.title == "Gen 1 ROM hack (header title POKEMON BLUE)"
    assert (adapter.layout, adapter.yellow) == ("red-blue", False)
    assert adapter.species_name(0x99) == "BULBASAUR" and adapter.CORE_OPTIONS == {"sameboy_model": "Game Boy"}


def test_yellow_has_its_own_play_data(find_rom):
    adapter = identify(find_rom("Pokemon Yellow.gbc").read_bytes())
    assert adapter.title == "Pokémon Yellow (English)" and adapter.layout == "yellow"
    assert adapter.CORE_OPTIONS == {"sameboy_model": "Game Boy Color"}
    assert adapter.STARTERS == {0x54: (0x17,)} and adapter.species_name(0x54) == "PIKACHU"
    assert adapter.types[0x17] == "ELECTRIC" and adapter.map_names[0x28] == "Oaks Lab"
    assert len(adapter.map_names) == 249 and not any("Safari" in q for q in adapter.SIDE_QUESTS)
    assert (adapter.species_name(1), adapter.item_name(1), adapter.move_name(1)) == ("RHYDON", "MASTER BALL", "POUND")


def test_a_yellow_run_starts_with_pikachu_and_never_draws_electric(find_rom):
    adapter = identify(find_rom("Pokemon Yellow.gbc").read_bytes())
    for _ in range(20):
        variety = draw_variety(adapter, [])
        assert variety["starter"] == "PIKACHU" and "ELECTRIC" not in variety["team_types"]


def test_yellow_boots_to_the_bedroom_and_walks_out(yellow_game):
    gen1, emu, bedroom = yellow_game
    emu.load_state(bedroom)
    state = gen1.state(emu)
    assert (state["map"], state["x"], state["y"]) == ("Reds House 2F", 3, 6)
    assert (state["player_name"], state["rival_name"]) == ("YELLOW", "BLUE")
    assert (state["party"], state["badges"], state["money"]) == ([], 0, 3000) and state["in_game"]
    assert gen1.layout_checked and not state["layout_unverified"]
    assert gen1.walk_to(emu, 7, 1)["outcome"] == "map_changed"
    assert gen1.state(emu)["map"] == "Reds House 1F"
    assert not layout_problems(emu.read, RAM_LAYOUTS["yellow"]) and layout_problems(emu.read, RAM_LAYOUTS["red-blue"])


def test_a_yellow_hack_with_another_title_is_still_yellow(find_rom):
    rom = bytearray(find_rom("Pokemon Yellow.gbc").read_bytes())
    rom[0x134:0x143] = b"POKEMON HACK".ljust(15, b"\0")
    adapter = Gen1(bytes(rom))
    assert adapter.yellow and adapter.layout == "yellow" and adapter.STARTERS == {0x54: (0x17,)}


def test_the_first_state_read_corrects_a_wrong_layout_guess(yellow_game):
    gen1, emu, bedroom = yellow_game
    emu.load_state(bedroom)
    hack = Gen1(gen1.rom)
    hack._set_base(False)  # as for a Yellow hack the first guess missed
    assert hack.state(emu)["player_name"] == "YELLOW" and hack.layout == "yellow"
    assert hack.yellow and hack.STARTERS == {0x54: (0x17,)} and len(hack.map_names) == 249


def test_the_colour_flag_picks_hardware_not_the_base_game(find_rom):
    rom = bytearray(find_rom("01 Pokemon Blue Kaizo Version.gb").read_bytes())
    rom[0x143] = 0x80  # a Red hack with Game Boy Color support
    adapter = Gen1(bytes(rom))
    assert adapter.CORE_OPTIONS == {"sameboy_model": "Game Boy Color"}
    assert not adapter.yellow and adapter.layout == "red-blue" and 0x99 in adapter.STARTERS


def test_an_unknown_layout_is_reported_not_refused(yellow_game):
    gen1, emu, bedroom = yellow_game
    emu.load_state(bedroom)

    class Odd:
        """The same game with the tileset header zeroed, so neither known layout fits."""

        def read(self, addr, n):
            data = bytearray(emu.read(addr, n))
            for a in range(max(addr, 0xD52A), min(addr + n, 0xD531)):
                data[a - addr] = 0
            return bytes(data)

    hack = Gen1(gen1.rom)
    state = hack.state(Odd())
    assert state["in_game"] and state["layout_unverified"] and not hack.layout_checked
    assert "memory layout is unknown" in hack.state_text(state)
    assert not gen1.state(emu)["layout_unverified"]


def test_pikachu_never_blocks_the_walk_grid_in_yellow(yellow_game):
    gen1, emu, bedroom = yellow_game
    emu.load_state(bedroom)

    class Follower:
        """The emulator with Pikachu's sprite slot (15) made visible one step from the player, at (4, 3)."""

        def read(self, addr, n):
            data = bytearray(emu.read(addr, n))
            for base, patch in ((0xC1F0, {0: 0x49, 2: 0}), (0xC2F4 - 4, {4: 3 + 4, 5: 4 + 4})):
                for off, value in patch.items():
                    if addr <= base + off < addr + n:
                        data[base + off - addr] = value
            return bytes(data)

    # the follower is visible on the screen grid in Red/Blue terms, and ignored in Yellow
    assert (4, 3) not in gen1.grid(Follower()).sprites
    gen1.yellow = False
    try:
        assert (4, 3) in gen1.grid(Follower()).sprites
    finally:
        gen1.yellow = True


def _text(*names):
    return b"".join(gen1_tables._enc(n) + b"\x50" if n else b"\x50" for n in names)


def test_a_name_list_ends_where_its_text_ends_in_any_letter_case():
    names = ["Master Ball", "Ultra Ball", "", "Gold Leaf", "1F"] + [""] * 20  # a blank name for an unused ID
    rom = b"\xff" * 0x200 + _text(*names) + b"\xe6" * 40
    start = gen1_tables._name_list(rom, "MASTER BALL", 3, 255)
    assert start == 0x200 and gen1_tables._names(rom, start, 255) == 5  # the trailing blanks are not names
    assert gen1_tables._name_list(rom, "MASTER BALL", 6, 255) is None  # shorter than the vanilla list


def test_the_type_pointer_table_leads_to_its_names_wherever_they_sit():
    rom = bytearray(b"\xff" * 0x8000 * 2)
    bank = 1  # file offset of a bank-local address a is 0x4000 + a - 0x4000 = a
    strings = {"Normal": 0x7000, "Fighting": 0x4100, "Flying": 0x4200, "Poison": 0x4300}
    for name, at in strings.items():
        rom[at : at + len(name) + 1] = _text(name)
    table = 0x6000
    for i, at in enumerate(strings.values()):
        rom[table + 2 * i : table + 2 * i + 2] = at.to_bytes(2, "little")
    rom[0x4400:0x4401] = _text("")  # a hack's blank name for an unused type ID
    rom[0x4500:0x4506] = _text("Ghost")
    for i, at in enumerate([0x4400, 0x4500, 0x4400], start=4):  # blank, named, then a trailing blank
        rom[table + 2 * i : table + 2 * i + 2] = at.to_bytes(2, "little")
    rom[table + 14 : table + 16] = b"\xe6\xe6"  # the table's end: not a pointer
    assert gen1_tables._types(bytes(rom)) == table
    assert len(gen1_tables._type_pointers(bytes(rom), table, bank)) == 6  # the trailing blank is not a type


def test_brown_is_recognised_by_its_contents_and_names_everything_it_has(find_rom):
    rom = find_rom("Pokemon Brown 6.1.2.gb").read_bytes()
    counts = table_counts(rom)
    adapter = identify(rom)
    assert isinstance(adapter, Gen1) and adapter.layout == "red-blue"
    assert counts == {"species": 236, "items": 115, "moves": 255, "types": 32}
    assert adapter.item_name(1) == "Master Ball" and adapter.item_name(7) == "item 0x07"
    assert adapter.types[0x1F] == "Fairy" and adapter.move_name(255) == "Nothing"


@pytest.mark.parametrize("name", ["Pokemon Red.gb", "Pokemon Yellow.gbc", "01 Pokemon Blue Kaizo Version.gb"])
def test_vanilla_engine_dumps_keep_their_vanilla_counts(find_rom, name):
    assert table_counts(find_rom(name).read_bytes()) == {"species": 190, "items": 97, "moves": 165, "types": 27}


def test_the_town_map_tables_name_outdoor_and_indoor_maps_even_with_an_unused_pointer():
    rom = bytearray(b"\xff" * 0x10000)  # bank 1 is 0x4000-0x7FFF; a bank-local pointer is its file offset here
    names = {0x5000 + 0x20 * i: n for i, n in enumerate(["Alpha Town", "Beta City", "", "Gamma Route"])}
    for at, n in names.items():
        rom[at : at + len(n) + 1] = _text(n)
    table = 0x4100
    pointers = [0x5000, 0x5020, 0x7F00 + 0x50 * 0, 0x5040] + [0x5060] * 30  # entry 2 leads to no text
    for i, ptr in enumerate(pointers):
        rom[table + 3 * i : table + 3 * i + 3] = bytes([0x11]) + ptr.to_bytes(2, "little")
    rom[0x7F00:0x7F02] = b"\xff\xff"
    rom[0x6000:0x6003] = b"\x21\x00\x41"  # the code that loads the table
    indoor = table + 3 * len(pointers)
    for i in range(10):
        rom[indoor + 4 * i : indoor + 4 * i + 4] = bytes([40 + i, 0x11]) + (0x5000 + 0x20 * (i % 2)).to_bytes(
            2, "little"
        )
    rom[indoor + 40] = 0xFF
    outdoor, rooms = gen1_tables.map_locations(bytes(rom))
    assert len(outdoor) == len(pointers) and outdoor[2] is None and len(rooms) == 10 and rooms[1][0] == 41


def test_the_town_map_keeps_an_unused_first_pointer_so_map_ids_stay_aligned():
    rom = bytearray(b"\xff" * 0x10000)
    for at, n in {0x5000: "Alpha Town", 0x5020: "Beta City"}.items():
        rom[at : at + len(n) + 1] = _text(n)
    pointers = [0x7F00, 0x5000, 0x5020] + [0x5000] * 31
    for i, ptr in enumerate(pointers):
        rom[0x4100 + 3 * i : 0x4100 + 3 * i + 3] = bytes([0x11]) + ptr.to_bytes(2, "little")
    indoor = 0x4100 + 3 * len(pointers)
    for i in range(10):
        rom[indoor + 4 * i : indoor + 4 * i + 4] = bytes([40 + i, 0x11]) + (0x5000).to_bytes(2, "little")
    rom[indoor + 40] = 0xFF
    rom[0x6000:0x6003] = b"\x21\x00\x41"
    outdoor, _ = gen1_tables.map_locations(bytes(rom))
    assert len(outdoor) == len(pointers) and outdoor[0] is None and outdoor[2] == 0x5020


def _town_map_rom(before=b""):
    rom = bytearray(b"\xff" * 0x10000)
    for at, n in {0x5000: "Alpha Town", 0x5020: "Beta City"}.items():
        rom[at : at + len(n) + 1] = _text(n)
    table = 0x4100
    rom[table - len(before) : table] = before
    pointers = [0x5000, 0x5020] + [0x5000] * 32
    for i, ptr in enumerate(pointers):
        rom[table + 3 * i : table + 3 * i + 3] = bytes([0x11]) + ptr.to_bytes(2, "little")
    indoor = table + 3 * len(pointers)
    for i in range(10):
        rom[indoor + 4 * i : indoor + 4 * i + 4] = bytes([40 + i, 0x11]) + (0x5000).to_bytes(2, "little")
    rom[indoor + 40] = 0xFF
    rom[0x6000:0x6003] = b"\x21\x00\x41"  # the code that loads the table: ld hl, 0x4100
    return bytes(rom)


def test_the_town_map_start_is_the_one_the_code_loads():
    assert gen1_tables.map_locations(_town_map_rom()) is not None
    outdoor, _ = gen1_tables.map_locations(_town_map_rom(b"\x11\x00\x50"))
    assert len(outdoor) == 34 and outdoor[1] == 0x5020


def test_a_town_map_scan_near_the_end_of_the_rom_stays_in_bounds():
    rom = bytearray(b"\xff" * 0x10000)
    rom[-400:] = b"\x40" * 400
    assert gen1_tables.map_locations(bytes(rom)) is None


def test_brown_names_its_places_from_the_rom_and_reports_no_pokedex(find_rom):
    adapter = identify(find_rom("Pokemon Brown 6.1.2.gb").read_bytes())
    assert not adapter.known
    assert adapter.map_name(1) == "Seashore City (map 0x01)" and adapter.map_name(0x25) == "Seashore City (map 0x25)"
    assert Gen1.map_name(identify(find_rom("Pokemon Red.gb").read_bytes()), 0x25) == "Reds House 1F"
    ram = {adapter.ram.PARTY_COUNT: 1, adapter.ram.DEX_OWNED: 0xFF, adapter.ram.DEX_SEEN: 0xFF}
    state = adapter.state(type("Ram", (), {"read": lambda _, a, n: bytes(ram.get(a + i, 0) for i in range(n))})())
    assert (state["dex_owned"], state["dex_seen"], state["dex_known"]) == (0, 0, False)


def test_a_type_pointer_whose_low_byte_is_a_letter_is_still_found():
    rom = bytearray(b"\xff" * 0x8000 * 2)
    strings = {"Normal": 0x70A0, "Fighting": 0x4100, "Flying": 0x4200}
    for name, at in strings.items():
        rom[at : at + len(name) + 1] = _text(name)
    for i, at in enumerate(strings.values()):
        rom[0x6000 + 2 * i : 0x6000 + 2 * i + 2] = at.to_bytes(2, "little")
    assert gen1_tables._types(bytes(rom)) == 0x6000


def test_an_indoor_boundary_map_id_belongs_to_the_next_location():
    rom = bytearray(_town_map_rom())
    rom[0x4100 + 3 * 34 + 4 + 2 : 0x4100 + 3 * 34 + 4 + 4] = (0x5020).to_bytes(2, "little")  # entry 1: Beta City
    adapter = Gen1.__new__(Gen1)
    adapter.known, adapter.rom = False, bytes(rom)
    assert adapter.map_name(39) == "Alpha Town (map 0x27)" and adapter.map_name(40) == "Beta City (map 0x28)"
