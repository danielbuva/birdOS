#!/usr/bin/env python3
"""Offline original Radio/TV playlists and ordinary Warbler media preferences."""
from pathlib import Path
import shutil
import sys
import tempfile

SAMPLES = Path(__file__).with_name("conformance") / "card-media"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SAMPLES))
from adapter import DeckUI, build, command


def state(text):
    result = {}
    for row in text.splitlines():
        key, value = row.split(" ", 1)
        assert key not in result
        result[key] = value
    return result


DEFAULT = {"volume": "85", "repeat": "0", "shuffle": "0", "eq": "0",
           "gain": "0 0 0 0 0 0 0 0 0 0 0", "skin": ""}
MAXIMUM = {"volume": "95", "repeat": "1", "shuffle": "0", "eq": "1",
           "gain": "-12 -10 -8 -6 -4 -2 0 2 4 6 12", "skin": "warbler"}


def settings(work):
    for name, sample, want in (
        ("empty", "empty-deck-state", DEFAULT),
        ("filled", "deck-state", {**MAXIMUM, "volume": "100"}),
    ):
        home = work / name
        home.mkdir()
        path = home / "state"
        shutil.copyfile(SAMPLES / sample, path)
        ui = DeckUI(work, home)
        try:
            ui.change("r2", lambda text: state(text) == want)
            if name == "filled":
                want = {**want, "repeat": "0", "shuffle": "1"}
                ui.change("select", lambda text: state(text) == want)
            ui.close()
        finally:
            if ui.app.process.poll() is None:
                ui.app.end(0)
        assert state(path.read_text()) == want
        # Reopen and change the persisted volume back by one step.  The
        # prior repeat/shuffle/gain choices must have been loaded too.
        ui = DeckUI(work, home)
        try:
            again = {**want, "volume": str(int(want["volume"]) - 5)}
            ui.change("l2", lambda text: state(text) == again)
            ui.close()
        finally:
            if ui.app.process.poll() is None:
                ui.app.end(0)
        assert state(path.read_text()) == again


def playlists(work):
    favorites = work / "radio-favorites"
    favorites.mkdir()
    station = SAMPLES / "station.m3u"
    original = station.read_bytes()
    command(work, "radio", "favorite", favorites, station)
    assert len(list(favorites.glob("*.m3u"))) == 1
    output = next(favorites.glob("*.m3u"))
    assert output.read_bytes() == original
    assert station.read_bytes() == original
    bare = SAMPLES / "鳥.m3u"
    command(work, "radio", "favorite", favorites, bare)
    output = [item for item in favorites.glob("*.m3u") if item.read_bytes() != original]
    assert len(output) == 1
    lines = output[0].read_text().splitlines()
    assert lines == ["#EXTM3U", "#BIRDRADIO:", "#EXTINF:-1,鳥", "https://station.invalid/second"]
    tv = SAMPLES / "channels.m3u"
    source = tv.read_bytes()
    reply = command(work, "tv", "list", tv).splitlines()
    assert reply == [
        "guide= channels=2 groups=2",
        "Café 鳥|https://channels.invalid/one|Original|one|Original-UA|https://reference.invalid/",
        "Étoile|https://channels.invalid/two|Other|two||",
    ], reply
    kept = work / "tv-favorites"
    kept.mkdir()
    assert command(work, "tv", "keep", tv, kept, "0") == "1"
    favorite = list(kept.glob("*.m3u"))
    assert len(favorite) == 1
    reread = command(work, "tv", "list", favorite[0]).splitlines()
    assert reread == [
        "guide= channels=1 groups=0",
        "Café 鳥|https://channels.invalid/one||one|Original-UA|https://reference.invalid/",
    ], reread
    assert tv.read_bytes() == source


def main():
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: media app native Linux compiler required")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-media-conformance-") as tmp:
        work = Path(tmp)
        build(work)
        settings(work)
        playlists(work)
    print("PASS empty/full Deck state and reopen, Radio Unicode playlists, TV extended channel favorite")
    return 0


if __name__ == "__main__":
    sys.exit(main())
