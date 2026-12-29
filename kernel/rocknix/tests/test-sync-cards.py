#!/usr/bin/env python3
"""DS, PSP and Dreamcast saves (tools/apps/sync/sync_cards.py): the formats, a
cut at every step, and two handhelds over each way to sync."""
import importlib.util
import io
from pathlib import Path
import os
import random
import shutil
import struct
import sys
import unittest
from unittest import mock
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("dav_tests", HERE/"test-sync-dav.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
T, engine, dav = D.T, D.T.engine, D.dav
import sync_cards as cards  # noqa: E402
import sync_people as people  # noqa: E402
import sync_spare as spare  # noqa: E402
import sync_things as things  # noqa: E402

T.host_card_io(spare)

DS, PSP, DC = "NDS/Pocket Farm.nds", "PSP/Star Rally (USA).iso", "DREAMCAST/Sky City.gdi"
RALLY, FARM = "PSP/ULUS10064", "PSP/UCES00001"
save = T.save


def sfo(**values):
    names = values_ = b""
    rows = []
    for key, text in sorted(values.items()):
        data = text.encode() + b"\0"
        rows.append(struct.pack("<HHIII", len(names), 0x204, len(data), len(data), len(values_)))
        names += key.encode() + b"\0"
        values_ += data
    at = 20 + 16*len(rows)
    return struct.pack("<4s4I", b"\0PSF", 0x101, at, at + len(names), len(rows)) + b"".join(rows) + names + values_


def iso(code):
    out = bytearray(24*2048)
    entry = lambda name, at, size: struct.pack("<BBIIII7xBBBHHB", 33 + len(name) + (len(name) + 1) % 2, 0, at, 0, size, 0,
                                               0, 0, 0, 1, 0, len(name)) + name + b"\0"*((len(name) + 1) % 2)
    out[16*2048:16*2048 + 6] = b"\1CD001"
    root = entry(b"\0", 20, 2048)
    out[16*2048 + 156:16*2048 + 156 + len(root)] = root
    table = root + entry(b"\1", 20, 2048) + entry(b"PSP_GAME", 21, 2048) + entry(b"UMD_DATA.BIN", 22, 48)
    out[20*2048:20*2048 + len(table)] = table
    out[22*2048:22*2048 + 11] = code.encode() + b"|"
    return bytes(out)


def damaged():
    """Files that once stopped every sync: sizes and places no real one has."""
    good = bytearray(cso(iso("ULUS-10064")))
    for at, form, value in ((21, "B", 255), (24 + 4*16, "<I", 0x7fffffff), (24 + 4*17, "<I", 0), (24 + 4*17, "<I", 0x7fffffff)):
        bad = good[:]
        struct.pack_into(form, bad, at, value)
        yield bytes(bad)
    yield b"\0PBP" + struct.pack("<9I", 0x10000, 400, *[40]*7) + bytes(999)


def cso(data):
    blocks, index = [], []
    at = 24 + 4*(len(data)//2048 + 1)
    for n in range(0, len(data), 2048):
        pack = zlib.compressobj(9, zlib.DEFLATED, -15)
        small = pack.compress(data[n:n + 2048]) + pack.flush()
        plain = n % 3 == 0
        index.append(at | plain << 31)
        blocks.append(data[n:n + 2048] if plain else small)
        at += len(blocks[-1])
    return struct.pack("<4sIQIBBxx", b"CISO", 24, len(data), 2048, 1, 0) + struct.pack(f"<{len(index) + 1}I", *index, at) + b"".join(blocks)


def pbp(code):
    about = sfo(CATEGORY="EG", DISC_ID=code, TITLE="Homemade")
    return b"\0PBP" + struct.pack("<9I", 0x10000, 40, *[40 + len(about)]*7) + about


def dci(name, seed, blocks=3, kind=0x33):
    body = bytearray(random.Random(seed).randbytes(blocks*512))
    body[16:48] = b"SKY CITY".ljust(32, b"\0")
    entry = bytes([kind, 0, 0, 0]) + name.encode().ljust(12, b"\0") + bytes.fromhex("2026020110304500") + \
        struct.pack("<HHI", blocks, 0, 0)
    return entry + cards.turned(bytes(body))


def dsv(seed):
    return save(seed) + bytes(106) + engine.FOOTER


class Formats(unittest.TestCase):
    def test_disc_codes(self):
        with T.tempfile.TemporaryDirectory() as top:
            for data, want in ((iso("ULUS-10064"), "ULUS10064"), (cso(iso("ULUS-10064")), "ULUS10064"),
                               (pbp("NPUG80001"), "NPUG80001"), (iso("ULUS-10"), None), (b"game", None), (b"", None),
                               *((x, None) for x in damaged()),
                               (b"CISO" + bytes(99), None), (b"\0PBP" + b"\xff"*99, None)):
                path = Path(top, "game")
                path.write_bytes(data)
                self.assertEqual(cards.disc_id(path), want)

    def test_unpack_refuses(self):
        def packed(*names, data=b"x"):
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as pack:
                for name in names:
                    pack.writestr(name, data)
            return out.getvalue()
        for bad in (b"", b"PK nothing", packed("a/../b"), packed("../b"), packed("..", "a/b"), packed("a/b/c"), packed("a\\b/c"),
                    packed("alone"), packed("a/b")[:-30], packed("a/b", data=bytes(cards.MOST + 1))):
            with self.assertRaises(ValueError):
                cards.unpack(bad)
        files = {"A/b": (b"1", 1.7e9), "A/a": (b"2", 1.7e9)}
        self.assertEqual(cards.unpack(cards.pack(files)), files)
        # RomM's hash: "name:md5" lines, sorted by name.
        self.assertEqual(cards.tree_digest(files), cards.md5(f"A/a:{cards.md5(b'2')}\nA/b:{cards.md5(b'1')}".encode()))

    def test_a_card_against_a_model(self):
        """Hundreds of saves put on a card in every size: it always reads back."""
        for seed in range(6):
            rnd, card, model = random.Random(seed), cards.vmu_blank(), {}
            for n in range(150):
                name = f"SAVE_{rnd.randrange(12)}"
                new = dci(name, rnd.random(), rnd.choice((1, 2, 5, 17, 60)))
                used = sum(len(d)//512 for k, d in model.items() if k != name)
                if used + len(new)//512 > 200:
                    with self.assertRaisesRegex(ValueError, "full"):
                        cards.with_save(card, new)
                    continue
                card = cards.with_save(card, new)
                model[name] = new
                vmu = cards.Vmu(card)
                self.assertEqual({cards.vmu_name(k): vmu.get(k) for k in vmu.files}, model)
                self.assertEqual(vmu.map.count(cards.FREE), 241 - sum(len(d)//512 for d in model.values()))

    def test_a_damaged_card_is_never_touched(self):
        card = cards.with_save(cards.with_save(cards.vmu_blank(), dci("ONE", 1)), dci("TWO", 2))
        for place, value in ((255*512, 0), (255*512 + 0x46, 9), (254*512 + 199*2, 199), (254*512 + 198*2, 0xfc),
                             (253*512 + 2, 196), (253*512 + 24, 9), (253*512, 0x44)):
            bad = bytearray(card)
            bad[place] = value
            with self.assertRaises(ValueError, msg=hex(place)):
                cards.with_save(bytes(bad), dci("NEW", 3))
        for bad in (card[:-1], b"", dci("NEW", 1)):
            with self.assertRaises(ValueError):
                cards.Vmu(bad)
        with self.assertRaises(ValueError):
            cards.with_save(card, dci("NEW", 3)[:-1])
        with self.assertRaisesRegex(ValueError, "own game"):
            cards.with_save(card, dci("GAME", 3, kind=0xcc))

    def test_names(self):
        for raw in (b"SONICADV_SYS", b"A B/C.\0\0\0\0\0\0", b"100%\0\0\0\0\0\0\0\0", b"\x83X\0\0\0\0\0\0\0\0\0\0"):
            text = cards.vmu_name(raw)
            self.assertEqual(cards.vmu_raw(text), raw)
            self.assertNotRegex(text, r'[ /\\:]|\.$')
        for bad in ("", "THIRTEENCHARS", "a b", "é", "%2f"):
            self.assertIsNone(cards.vmu_raw(bad))


class Handhelds(D.Base):
    def card(self, name, games=(DS, PSP, DC)):
        card = super().card(name, games)
        if PSP in games:
            (card.data/"ROMS"/PSP).write_bytes(iso("ULUS-10064"))
        card.drastic = self.top/"no such folder"
        return card

    def again(self, card):
        """A new run looks at everything afresh."""
        new = engine.Card(card.data, T.ROUTES, T.INDEX, card.home, card.run, more=T.MORE, drastic=card.drastic)
        return new

    def go(self, card, titles=None, store=None):
        card = self.again(card)
        return engine.Sync(card, (store or self.store)(card), card.home).run(titles)

    def store(self, card):
        return dav.Dav(self.lab.address + "/dav", "me", "pass word", card.home)

    def names(self, result):
        return [sorted(i.name for i in part) for part in (result.sent, result.fetched, result.asked)] + [[w for _, w in result.failed]]

    def psp(self, card, folder, seed, title="Star Rally", kind="MS", extra=()):
        top = card.data/"ROMS/PSP/PSP/SAVEDATA"/folder
        shutil.rmtree(top, ignore_errors=True)
        top.mkdir(parents=True)
        for name, data in {"PARAM.SFO": sfo(CATEGORY=kind, TITLE=title), "DATA.BIN": save(seed), **dict(extra)}.items():
            (top/name).write_bytes(data)

    def vmu(self, card, *saves):
        path = card.data/engine.VMU
        path.parent.mkdir(parents=True, exist_ok=True)
        data = path.read_bytes() if path.exists() else cards.vmu_blank()
        for one in saves:
            data = cards.with_save(data, one)
        path.write_bytes(data)

    def on_vmu(self, card):
        vmu = cards.Vmu((card.data/engine.VMU).read_bytes())
        return {cards.vmu_name(n): vmu.get(n) for n in vmu.files}

    def files(self, card, folder):
        return {p.name: p.read_bytes() for p in (card.data/"ROMS/PSP/PSP/SAVEDATA"/folder).iterdir()}


class Players(Handhelds):
    """Another player's saves of these systems lie elsewhere (docs/PLAYERS.md)."""
    PLACES = {"ROMS/NDS/Pocket Farm.dsv": "nds/Pocket Farm.dsv", engine.PSP_SAVES: "SAVEDATA", engine.VMU: "dc/vmu_save_A1.bin"}

    def fill(self, card, seed):
        self.psp(card, "ULUS10064DATA00", seed)
        self.vmu(card, dci("SKYCITY_SYS", seed))
        (card.data/"ROMS/NDS/Pocket Farm.dsv").write_bytes(dsv(seed))

    def all(self, top):
        return {p.relative_to(top).as_posix(): p.read_bytes() for p in top.rglob("*") if p.is_file()
                and p.name[0] != "." and p.suffix not in (".nds", ".iso", ".gdi")}

    def back_up(self, card, person):
        card = engine.Card(card.data, T.ROUTES, T.INDEX, card.home, card.run, more=T.MORE, drastic=card.drastic, person=person)
        store = spare.Spare(self.top/"sd", person)
        store.begin()
        result = spare.Backup(card, store, card.home/"cards"/(person.key or "first")).run()
        store.close()
        self.assertEqual((result.failed, result.asked), ([], []))
        return len(result.sent), len(result.fetched)

    def test_there_and_back(self):
        one, two = self.card("one"), self.card("two")
        first, sara, there = people.Person("1", "DANI"), people.Person("2", "SARA", key="a"*16), people.Person("5", "SARA", key="a"*16)
        self.fill(one, 2)
        for place, own in self.PLACES.items():
            target = one.data/"Bird/players/2"/own
            target.parent.mkdir(parents=True, exist_ok=True)
            os.rename(one.data/place, target)
        self.fill(one, 1)
        before, hers = self.all(one.data/"ROMS"), self.all(one.data/"Bird/players/2")
        self.assertEqual(self.back_up(one, first), (3, 0))
        self.assertEqual(self.back_up(one, sara), (3, 0))
        self.assertEqual(self.back_up(one, sara), (0, 0))
        self.assertEqual((self.all(one.data/"ROMS"), self.all(one.data/"Bird/players/2")), (before, hers))
        # On another handheld she has another number, and the first person there other saves.
        self.fill(two, 3)
        before = self.all(two.data/"ROMS")
        self.assertEqual(self.back_up(two, there), (0, 3))
        self.assertEqual(self.all(two.data/"ROMS"), before)
        got = self.all(two.data/"Bird/players/5")
        vmu = cards.Vmu(got.pop("dc/vmu_save_A1.bin"))
        self.assertEqual({cards.vmu_name(n): vmu.get(n) for n in vmu.files}, {"SKYCITY_SYS": dci("SKYCITY_SYS", 2)})
        hers.pop("dc/vmu_save_A1.bin")
        self.assertEqual(got, hers)

    def test_a_cut_while_hers_is_replaced(self):
        """The note and the staged save are hers: the first person's next run ends nothing of it."""
        one = self.card("one")
        sara = people.Person("2", "SARA", key="a"*16)
        first, hers = (engine.Card(one.data, T.ROUTES, T.INDEX, one.home, one.run, more=T.MORE, drastic=one.drastic, person=p) for p in (None, sara))
        item = hers.look(hers.item(DS, ".dsv"))
        with mock.patch.object(hers, "settle", side_effect=T.Cut):
            with self.assertRaises(T.Cut):
                hers.replace(item, dsv(2), 1.7e9)
        first.finish()
        path = one.data/"Bird/players/2/nds/Pocket Farm.dsv"
        self.assertFalse(path.exists() or (one.data/"ROMS/NDS/Pocket Farm.dsv").exists())
        hers.finish()
        self.assertEqual(path.read_bytes(), dsv(2))
        self.assertFalse((one.data/"ROMS/NDS/Pocket Farm.dsv").exists())


class Ways(Handhelds):
    def test_ds(self):
        one, two = self.card("one"), self.card("two")
        path = "ROMS/NDS/Pocket Farm.dsv"
        (one.data/path).write_bytes(b"\xff"*8192 + bytes(106) + engine.FOOTER)
        self.assertEqual(self.names(self.go(one)), [[], [], [], []])         # started once, never saved
        (one.data/path).write_bytes(dsv(1))
        self.assertEqual(self.names(self.go(one, [DS])), [["Pocket Farm"], [], [], []])
        self.assertEqual(self.lab.files["/birdOS/saves/NDS/Pocket Farm.dsv"], dsv(1))
        self.assertEqual(self.names(self.go(two)), [[], ["Pocket Farm"], [], []])
        self.assertEqual((two.data/path).read_bytes(), dsv(1))
        (one.data/path).write_bytes(dsv(2))
        (two.data/path).write_bytes(dsv(3))
        self.go(one)
        result = self.go(two)
        self.assertEqual(self.names(result), [[], [], ["Pocket Farm"], []])
        card = self.again(two)
        engine.Sync(card, self.store(card), card.home).answer(result.asked[0], False)
        self.assertEqual((two.data/path).read_bytes(), dsv(2))
        self.assertIn(dsv(3), self.kept(two))
        card.restore(DS, card.copies(DS)[0][0])
        self.assertEqual((two.data/path).read_bytes(), dsv(3))

    def test_ds_saves_elsewhere(self):
        one = self.card("one")
        one.drastic = self.top/"backup"
        one.drastic.mkdir()
        self.lab.folders += ["/birdOS", "/birdOS/saves", "/birdOS/saves/NDS"]
        self.lab.files["/birdOS/saves/NDS/Pocket Farm.dsv"] = dsv(1)
        (one.drastic/"Pocket Farm.dsv").write_bytes(dsv(2))
        self.assertEqual(self.names(self.go(one)), [[], [], [], ["DraStic keeps its saves in another folder here"]])
        self.assertFalse((one.data/"ROMS/NDS/Pocket Farm.dsv").exists())
        shutil.rmtree(one.drastic)
        one.drastic.symlink_to(one.data/"ROMS/NDS")
        self.assertEqual(self.names(self.go(one)), [[], ["Pocket Farm"], [], []])

    def test_psp(self):
        one, two = self.card("one"), self.card("two")
        self.psp(one, "ULUS10064DATA00", 1)
        self.psp(one, "ULUS10064DATA01", 2, extra=[("ICON0.PNG", b"png")])
        self.psp(one, "UCES00001_X", 3, "Farm Life")        # its game is not on the card
        self.psp(one, "ULUS10064INSTALL", 4, kind="MG")     # data a game installed
        self.psp(one, "HOMEBREW", 5)
        result = self.go(one)
        self.assertEqual(self.names(result), [["UCES00001", "ULUS10064"], [], [], []])
        self.assertEqual([i.said for i in result.sent], ["Farm Life", "Star Rally"])
        self.assertEqual(sorted(cards.unpack(self.lab.files["/birdOS/saves/PSP/ULUS10064.zip"])),
                         ["ULUS10064DATA00/DATA.BIN", "ULUS10064DATA00/PARAM.SFO", "ULUS10064DATA01/DATA.BIN",
                          "ULUS10064DATA01/ICON0.PNG", "ULUS10064DATA01/PARAM.SFO"])
        self.assertEqual(self.names(self.go(one)), [[], [], [], []])
        self.assertEqual(self.names(self.go(two)), [[], ["UCES00001", "ULUS10064"], [], []])
        self.assertEqual(self.files(two, "ULUS10064DATA01"), self.files(one, "ULUS10064DATA01"))
        # A file the new version no longer has is gone with its folder, and kept.
        self.psp(one, "ULUS10064DATA01", 6)
        self.assertEqual(self.names(self.go(one, [PSP])), [["ULUS10064"], [], [], []])
        self.assertEqual(self.names(self.go(two)), [[], ["ULUS10064"], [], []])
        self.assertEqual(self.files(two, "ULUS10064DATA01"), self.files(one, "ULUS10064DATA01"))
        card = self.again(two)
        self.assertEqual(card.kept_titles(), [RALLY])
        self.assertEqual(card.called(RALLY), "Star Rally")
        card.restore(RALLY, card.copies(RALLY)[0][0])
        self.assertEqual(self.files(two, "ULUS10064DATA01")["ICON0.PNG"], b"png")
        self.assertFalse(list((two.data/"Bird/sync/stage").iterdir()))

    def test_psp_a_folder_only_here_stays(self):
        one, two = self.card("one"), self.card("two")
        self.psp(one, "ULUS10064DATA00", 1)
        self.psp(two, "ULUS10064DATA05", 2)
        self.go(one)
        result = self.go(two)
        self.assertEqual(self.names(result), [[], [], ["ULUS10064"], []])
        card = self.again(two)
        engine.Sync(card, self.store(card), card.home).answer(result.asked[0], False)
        self.assertEqual(self.files(two, "ULUS10064DATA00"), self.files(one, "ULUS10064DATA00"))
        self.assertTrue(self.files(two, "ULUS10064DATA05"))
        self.assertEqual(self.names(self.go(two)), [["ULUS10064"], [], [], []])
        self.assertEqual(self.names(self.go(one)), [[], ["ULUS10064"], [], []])
        self.assertEqual(self.files(two, "ULUS10064DATA05"), self.files(one, "ULUS10064DATA05"))
        for card in one, two:
            self.assertEqual(self.names(self.go(card)), [[], [], [], []])

    def test_psp_cut_while_the_game_saved(self):
        """PPSSPP finishes it from its note, over whatever is there then."""
        one, two = self.card("one"), self.card("two")
        self.psp(one, "ULUS10064DATA00", 1)
        self.go(one)
        self.go(two)
        note = one.data/"ROMS/PSP/PSP/SAVEDATA/.bird-save-note"
        note.write_bytes(b"BIRDSET1" + b"the rest")
        self.psp(one, "ULUS10064DATA00", 2)     # half of it, say
        half = self.files(one, "ULUS10064DATA00")
        self.assertEqual(self.names(self.go(one))[:3], [[], [], []])
        self.psp(two, "ULUS10064DATA00", 3)
        self.go(two)
        result = self.go(one)
        self.assertEqual(self.names(result)[:3], [[], [], []])
        self.assertIn("Start any PSP game", result.failed[0][1])
        self.assertEqual(self.files(one, "ULUS10064DATA00"), half)
        with mock.patch.object(shutil, "disk_usage", return_value=mock.Mock(free=1000)):
            self.assertIn("The card is full", self.go(one).failed[0][1])
        # The game was cut off while the sync already ran.
        cut = note.read_bytes()
        note.unlink()
        card = self.again(one)
        item = card.look(card.item(RALLY, ".zip"))
        self.assertIsNone(card.shut("PSP"))
        note.write_bytes(cut)
        with self.assertRaises(ValueError):
            card.replace(item, self.lab.files["/birdOS/saves/PSP/ULUS10064.zip"], 1e9)
        self.assertEqual(self.files(one, "ULUS10064DATA00"), half)
        # A finished one that could not be removed says nothing. Both were played: it asks.
        note.write_bytes(bytes(8) + b"the rest")
        self.assertEqual(self.names(self.go(one)), [[], [], ["ULUS10064"], []])

    def test_psp_damaged_or_foreign(self):
        one = self.card("one")
        self.psp(one, "ULUS10064DATA00", 1)
        self.go(one)
        mine = self.files(one, "ULUS10064DATA00")
        for bad in (b"no zip", cards.pack({"UCES00001/PARAM.SFO": (b"x", 0)}), cards.pack({"ULUS10064DATA00/X": (b"x", 0)}),
                    cards.pack({"ULUS10064/PARAM.SFO": (b"x", 0), "ULUS10064/a:b": (b"x", 0)})):
            self.lab.files["/birdOS/saves/PSP/ULUS10064.zip"] = bad
            self.assertEqual(len(self.go(one).failed), 1)
            self.assertEqual(self.files(one, "ULUS10064DATA00"), mine)
        self.assertEqual([p.name for p in (one.data/"ROMS/PSP/PSP/SAVEDATA").iterdir() if p.is_dir()], ["ULUS10064DATA00"])

    def test_dreamcast(self):
        one, two = self.card("one"), self.card("two")
        first, other = dci("SKYCITY_SYS", 1), dci("RACER.001", 2)
        self.vmu(one, first, dci("ICONDATA_VMS", 9))
        result = self.go(one)
        self.assertEqual(self.names(result), [["SKYCITY_SYS"], [], [], []])
        self.assertEqual(result.sent[0].said, "SKY CITY")
        self.assertEqual(self.lab.files["/birdOS/saves/DREAMCAST/SKYCITY_SYS.dci"], first)
        # A handheld that never ran a Dreamcast game gets a card of its own.
        self.assertEqual(self.names(self.go(two)), [[], ["SKYCITY_SYS"], [], []])
        self.assertEqual(self.on_vmu(two), {"SKYCITY_SYS": first})
        # Different games on two handhelds are no conflict, though the card is one file.
        self.vmu(one, dci("SKYCITY_SYS", 3, 5))
        self.vmu(two, other)
        self.assertEqual(self.names(self.go(one, [DC])), [["SKYCITY_SYS"], [], [], []])
        self.assertEqual(self.names(self.go(two)), [["RACER.001"], ["SKYCITY_SYS"], [], []])
        self.assertEqual(self.on_vmu(two), {"SKYCITY_SYS": dci("SKYCITY_SYS", 3, 5), "RACER.001": other})
        self.assertIn(first, self.kept(two))
        # The same game on both is.
        self.go(one)
        self.vmu(one, dci("RACER.001", 4))
        self.vmu(two, dci("RACER.001", 5))
        self.go(one)
        self.assertEqual(self.names(self.go(two)), [[], [], ["RACER.001"], []])
        card = self.again(two)
        self.assertEqual(card.kept_titles(), ["DREAMCAST/SKYCITY_SYS"])
        card.restore("DREAMCAST/SKYCITY_SYS", card.copies("DREAMCAST/SKYCITY_SYS")[0][0])
        self.assertEqual(self.on_vmu(two), {"SKYCITY_SYS": first, "RACER.001": dci("RACER.001", 5)})

    def test_dreamcast_full_or_damaged(self):
        one, two = self.card("one"), self.card("two")
        self.vmu(one, dci("NEW", 1, 20))
        self.vmu(two, dci("BIG", 2, 190))
        self.go(one)
        full = (two.data/engine.VMU).read_bytes()
        self.assertEqual(self.names(self.go(two)),
                         [["BIG"], [], [], ["the memory card is full: it needs 20 blocks, 10 are free"]])
        self.assertEqual((two.data/engine.VMU).read_bytes(), full)
        bad = full[:254*512] + bytes(512) + full[255*512:]
        (two.data/engine.VMU).write_bytes(bad)
        result = self.go(two)
        self.assertEqual(self.names(result), [[], [], [], ["the memory card is damaged"]])
        self.assertEqual((two.data/engine.VMU).read_bytes(), bad)

    def test_syncthing(self):
        one, two = self.card("one"), self.card("two")
        mirror = lambda card: things.Mirror(self.top/"files", card.data.name)
        (one.data/"ROMS/NDS/Pocket Farm.dsv").write_bytes(dsv(1))
        self.psp(one, "ULUS10064DATA00", 1)
        self.vmu(one, dci("RACER.001", 2))
        every = ["Pocket Farm", "RACER.001", "ULUS10064"]
        self.assertEqual(self.names(self.go(one, store=mirror)), [every, [], [], []])
        self.assertEqual(self.names(self.go(two, store=mirror)), [[], every, [], []])
        rival = "sync-conflict-20260201-100000-ABCDEFG"
        self.psp(two, "ULUS10064DATA00", 7)
        (self.top/f"files/PSP/ULUS10064.{rival}.zip").write_bytes(self.again(two).current(two.item(RALLY, ".zip"))[0])
        (self.top/f"files/DREAMCAST/RACER.001.{rival}.dci").write_bytes(dci("RACER.001", 8))
        self.assertEqual(self.names(self.go(one, store=mirror)), [[], [], ["RACER.001", "ULUS10064"], []])


class Romm(T.Server):
    """RomM keeps a save with one game, so PSP's folders go with the game that has their code."""

    def test_psp_and_dreamcast(self):
        psp, vmu = Handhelds.psp, Handhelds.vmu
        number = self.lab.add_game(5, "Star Rally (USA).iso", {})
        self.lab.add_game(6, "Sky City.gdi", {})
        for card in self.one, self.two:
            for game, data in ((PSP, iso("ULUS-10064")), (DC, b"game")):
                (card.data/"ROMS"/game).parent.mkdir(exist_ok=True)
                (card.data/"ROMS"/game).write_bytes(data)
        psp(self, self.one, "ULUS10064DATA00", 1)
        psp(self, self.one, "UCES00001", 2)
        vmu(self, self.one, dci("RACER.001", 3))
        result = self.sync(self.one).run()
        self.assertEqual([i.title for i in result.sent], [RALLY])
        self.assertEqual({(i.name, bool(i.note)) for i in result.left}, {("UCES00001", False), ("RACER.001", True)})
        self.assertEqual([(s["rom_id"], s["emulator"], s["file_extension"]) for s in self.lab.saves], [(number, "ppsspp", "zip")])
        self.assertEqual(self.run_(self.two, [PSP]), (0, 1, 0, 0))
        self.assertEqual(Handhelds.files(self, self.two, "ULUS10064DATA00"), Handhelds.files(self, self.one, "ULUS10064DATA00"))
        # Dates and packing are no difference: Grout writes neither the same.
        files = {n: (d, 0) for n, (d, _) in self.one.tree("ULUS10064")[0].items()}
        self.lab.add(number, cards.pack(files), "phone", core="PPSSPP", suffix=".zip")
        self.assertEqual(self.run_(self.two), (0, 0, 0, 1))

    def test_a_dreamcast_game_never_calls_romm(self):
        sys.path.insert(0, str(T.REPO/"apps/romm"))
        import romm_app
        Handhelds.vmu(self, self.one, dci("RACER.001", 3))
        app = romm_app.Romm(None, self.one.home)
        self.assertFalse(app.worth(self.one, DC))
        app.LEAVES = ()
        self.assertTrue(app.worth(self.one, DC))


class Cuts(Handhelds):
    def between(self, name):
        """A PSP save whose old folder is out of the way and whose new one isn't in place."""
        card = self.card(name)
        self.psp(card, "ULUS10064DATA00", 1, extra={"._DATA.BIN": b"dot"})
        top = card.data/"ROMS/PSP/PSP/SAVEDATA/ULUS10064DATA00"
        (top/"more").mkdir()
        (top/"more/x").write_bytes(b"in a folder")
        whole = {p.relative_to(top): p.read_bytes() for p in top.rglob("*") if p.is_file()}
        two = self.card(name + "-other")
        self.psp(two, "ULUS10064DATA00", 2)
        new = two.current(two.item(RALLY, ".zip"))[0]
        real = os.rename

        def rename(a, b):
            if Path(b) == top:
                raise T.Cut
            real(a, b)
        with mock.patch.object(os, "rename", rename), self.assertRaises(T.Cut):
            card.replace(card.look(card.item(RALLY, ".zip")), new, 1e9)
        self.assertFalse(top.exists())
        self.assertEqual({p.name for p in card.stage.iterdir()}, {"0", "0-old"})
        return self.again(card), top, whole

    def aside(self, card):
        """What was set aside, by the name it had in the stage."""
        return {p.name: {f.relative_to(p): f.read_bytes() for f in p.rglob("*") if f.is_file()} if p.is_dir() else p.read_bytes()
                for p in (card.kept/"unfinished").glob("*/*")}

    def test_psp_between_the_renames(self):
        card, top, whole = self.between("ends")
        card.finish()
        self.assertEqual((top/"DATA.BIN").read_bytes(), save(2))
        self.assertEqual(list(card.stage.iterdir()), [])

        card, top, whole = self.between("gone")         # the note is lost
        card.journal.unlink()
        card.finish()
        self.assertEqual(self.aside(card), {"0-old": whole})
        self.assertEqual(list(card.stage.iterdir()), [])

        for n, text in enumerate(('[["0", "ROMS', '{}', '[["0"]]', '[["0", "../../x", "y", null]]', "\0\0")):
            card, top, whole = self.between(f"damaged{n}")
            card.journal.write_text(text)
            card.finish()
            found = self.aside(card)
            self.assertEqual((found["0-old"], found["0"][Path("DATA.BIN")]), (whole, save(2)), text)
            self.assertEqual(card.journal.with_suffix(".damaged").read_text(), text)
            self.assertFalse(card.journal.exists())
            card.finish()                               # nothing more to do
            self.assertEqual(len(list((card.kept/"unfinished").iterdir())), 1)

        card, top, whole = self.between("new")          # the new folder is damaged: the old one comes back
        (card.stage/"0/DATA.BIN").write_bytes(b"")
        card.finish()
        self.assertEqual({p.relative_to(top): p.read_bytes() for p in top.rglob("*") if p.is_file()}, whole)

    def test_psp_between_the_renames_under_the_older_version(self):
        """Each app had a note of its own. Another app, already updated, runs first."""
        for person in (None, T.engine_person()):
            card, top, whole = self.between(f"older{bool(person)}")
            if person:      # only the place of the note differs
                own = engine.Card(card.data, T.ROUTES, T.INDEX, card.home, card.run, person=person).journal
                own.parent.mkdir(parents=True)
                os.rename(card.journal, own)
                card.stage.parent.mkdir(exist_ok=True)
            new = engine.Card(card.data, T.ROUTES, T.INDEX, card.home.parent/"another", card.run, more=T.MORE,
                              person=person, shared=self.top/"shared")
            if person:
                new.stage.parent.mkdir(parents=True, exist_ok=True)
                os.rename(card.stage, new.stage)
            self.assertEqual(len(new.journals()), 1)
            new.finish()
            self.assertEqual((top/"DATA.BIN").read_bytes(), save(2))
            self.assertEqual((new.journals(), list(new.stage.iterdir())), ([], []))

    def every(self, setup, title, suffix, new, look):
        """Cut a replacement before each change on the disk. Then finish()."""
        step, seen = 0, set()
        while True:
            card = self.card(f"cut-{step}")
            setup(card)
            old = look(card)
            item = card.look(card.item(title, suffix))
            count, real = [0], {n: getattr(os, n) for n in ("write", "fsync", "replace", "rename", "unlink", "rmdir", "mkdir")}

            def wrap(name):
                def call(*args, **kw):
                    count[0] += 1
                    if count[0] > step:
                        raise T.Cut
                    return real[name](*args, **kw)
                return call
            try:
                for name in real:
                    setattr(os, name, wrap(name))
                card.replace(item, new, 1.7e9)
                done = True
            except T.Cut:
                done = False
            finally:
                for name in real:
                    setattr(os, name, real[name])
            now = look(card)
            self.assertTrue(now is None or now == old or now == self.want, f"a mixture after step {step}")
            seen.add("none" if now is None else now == old)
            card = self.again(card)
            card.finish()
            after = look(card)
            self.assertIn(after, (old, self.want), step)
            if now != old:
                self.assertEqual(after, self.want, step)
            if done:
                self.assertEqual(after, self.want)
                return seen
            step += 1

    def test_psp(self):
        files = {"ULUS10064DATA00/PARAM.SFO": (sfo(CATEGORY="MS", TITLE="Star Rally"), 1.7e9), "ULUS10064DATA00/DATA.BIN": (save(2), 1.7e9)}
        self.want = {n.partition("/")[2]: d for n, (d, _) in files.items()}

        def look(card):
            try:
                return self.files(card, "ULUS10064DATA00")
            except FileNotFoundError:
                return None
        seen = self.every(lambda c: self.psp(c, "ULUS10064DATA00", 1, extra=[("OLD.BIN", b"old")]), RALLY, ".zip", cards.pack(files), look)
        self.assertEqual(seen, {True, False, "none"})

    def test_dreamcast(self):
        new = dci("RACER.001", 5)
        self.want = {"SKYCITY_SYS": dci("SKYCITY_SYS", 1), "RACER.001": new}
        self.every(lambda c: self.vmu(c, dci("SKYCITY_SYS", 1), dci("RACER.001", 2)), "DREAMCAST/RACER.001", ".dci", new, self.on_vmu)

    def test_ds(self):
        self.want = dsv(2)
        path = "ROMS/NDS/Pocket Farm.dsv"
        self.every(lambda c: (c.data/path).write_bytes(dsv(1)), DS, ".dsv", dsv(2), lambda c: (c.data/path).read_bytes())


if __name__ == "__main__":
    unittest.main()
