"""Runs on the handheld, sent by kit.py. What games write, before and after the trial.

  look            every file of the data partition with size and date, and a digest of those that games write
  copy            a tar of the files whose names come in, each ended by a zero byte
  put PATH DATE   PATH gets what comes in, through a new file, a flush and a rename. DATE in ns, 0 for now
  drop PATH...    remove files of our own disc, no others"""
import hashlib, json, os, sys, tarfile

ROOT = "/storage/"
KEPT = ("bird-data/Saves", "bird-data/States", "bird-data/Bird/state", "bird-data/Bird/players", "bird-data/Bird/sync", "bird-data/ROMS/savestates",
        "bird-data/ROMS/PSP/PSP", ".config/ppsspp", ".config/drastic")
# Saves beside their games, as tools/phone/bird-files.h knows them, and the older copies next to them.
ENDS, INSIDE = (".dsv", ".sav", ".save", ".srm", ".dst", ".dss", ".state", ".auto"), ("/save/", "/saves/", "/savedata/")
PASSED = ("bird-data/Bird/log", "bird-data/Bird/lab", "bird-data/Bird/runtime")
OURS = ("BIRD-TEST", "ULUS99999", *(hashlib.sha256(b"/storage/" + place + b"/PSP/BIRD-TEST.ISO").hexdigest() for place in (b"roms", b"bird-data/ROMS")))
what, names = sys.argv[1], sys.argv[2:]


def games_write(path):
    if path.startswith(tuple(k + "/" for k in KEPT)):
        return True
    low, name = path.lower(), path.rsplit("/", 1)[1].lower()
    return low.startswith("bird-data/roms/") and (name.endswith(ENDS) or ".bird-" in name or name.startswith("vmu_save_") or
                                                  low.startswith("bird-data/roms/ports/") and any(i in low for i in INSIDE))


def digest(path):
    seen = hashlib.sha256()
    with open(path, "rb") as f:
        while part := f.read(1 << 20):
            seen.update(part)
    return seen.hexdigest()


if what == "look":
    found = {}
    for top in ("bird-data", ".config/ppsspp", ".config/drastic"):
        if not os.path.isdir(ROOT + top):
            continue
        for folder, inside, files in os.walk(ROOT + top, onerror=lambda e: sys.exit(f"can't read {e.filename}")):
            here = folder.removeprefix(ROOT)
            inside[:] = [i for i in inside if f"{here}/{i}" not in PASSED]
            for name in files:
                path = f"{here}/{name}"
                try:
                    at = os.lstat(ROOT + path)
                    kept = games_write(path) and os.path.isfile(ROOT + path) and not os.path.islink(ROOT + path)
                    found[path] = [at.st_size, at.st_mtime_ns, digest(ROOT + path) if kept else None]
                except FileNotFoundError:
                    pass
    print(json.dumps(found))
elif what == "copy":
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        for name in sys.stdin.buffer.read().split(b"\0")[:-1]:
            tar.add(os.fsdecode(ROOT.encode() + name), os.fsdecode(name), recursive=False)
elif what == "put":
    path, data = ROOT + names[0], sys.stdin.buffer.read()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new-lab", "wb") as new:
        new.write(data)
        os.fsync(new.fileno())
    if int(names[1]):
        os.utime(path + ".new-lab", ns=(int(names[1]), int(names[1])))
    os.rename(path + ".new-lab", path)
    os.sync()
elif what == "drop":
    for name in names:
        if not any(o in name for o in OURS):
            sys.exit("not ours: " + name)
        os.unlink(ROOT + name)
    os.sync()
