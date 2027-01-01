#!/usr/bin/env python3
"""bird-standby's "Stay awake" hook (docs/APPS.md) in a disposable chroot: the
real program, static, with fake panel files and a recording bird-gain."""
import fcntl, os, shutil, socket, subprocess, sys, time, tempfile
from pathlib import Path

if not sys.platform.startswith("linux") or os.getuid():
    print("SKIP: needs Linux and root for a chroot")
    sys.exit(77)
ROOT = Path(__file__).resolve().parents[3]
PARTS = "sound download battery alone player_sound lid_audio tv off".split()
if len(sys.argv) == 1:
    # Each part has a chroot of its own, so they can wait side by side.
    TMP = tempfile.mkdtemp(prefix="bird-awake-")
    subprocess.run(["gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", "-DLID_GRACE_MS=1500", '-DJACK_FILE="/run/jack"', f"-I{ROOT}/launcher", f"-I{ROOT}/tools/system",
                    ROOT / "tools/system/bird-standby.c", "-o", f"{TMP}/bird-standby"], check=True)
    # bird-gain stands in as a static program that records each call
    open(TMP + "/gain.c", "w").write('#include <fcntl.h>\n#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){int f=open("/run/calls",O_WRONLY|O_CREAT|O_APPEND,0600);(void)!write(f,v[1],strlen(v[1]));(void)!write(f,"\\n",1);if(!strcmp(v[1],"audible"))(void)!write(1,"sink",4);return 0;}\n')
    subprocess.run(["gcc", "-static", TMP + "/gain.c", "-o", TMP + "/bird-gain"], check=True)
    # A file each, not a pipe: a sleeper that a failed part leaves behind would hold that open.
    parts = [(name, subprocess.Popen([sys.executable, "-B", __file__, name, TMP], stdout=open(f"{TMP}/{name}", "w"),
                                     stderr=subprocess.STDOUT)) for name in PARTS]
    failed = [name for name, part in parts if part.wait()]
    for name in PARTS:
        print(Path(TMP, name).read_text(), end="", flush=True)
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit("FAILED: " + " ".join(failed) if failed else 0)
TMP = sys.argv[2]
root = tempfile.mkdtemp(prefix="root-", dir=TMP)
def put(p, v):
    p = root + p; os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(v + "\n")
for p, v in {"/sys/class/backlight/backlight/brightness": "50", "/sys/class/backlight/backlight/max_brightness": "100",
             "/sys/class/backlight/backlight/bl_power": "0", "/sys/class/leds/green:power/brightness": "1",
             "/sys/class/leds/red:status/brightness": "0", "/storage/.config/system/configs/system.cfg": "system.shutdown_delay=900"}.items():
    put(p, v)
for d in ("/run/bird", "/run/bird-powerstate", "/usr/bin", "/dev/input", "/storage/bird-data/Bird/log"):
    os.makedirs(root + d, exist_ok=True)
shutil.copy(TMP + "/bird-standby", root + "/usr/bin/bird-standby")
shutil.copy(TMP + "/bird-gain", root + "/usr/bin/bird-gain")
open(root + "/run/bird/application-contract-ready", "w").close()
read = lambda p: open(root + p).read().strip() if os.path.exists(root + p) else ""
def standby(*a):
    return subprocess.Popen(["chroot", root, "/usr/bin/bird-standby", "native", *a])


def sound():
    lock = os.open(root + "/run/bird/stay-awake", os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX)
    s = standby("lid", "close"); time.sleep(0.5)
    assert s.poll() is None and read("/sys/class/backlight/backlight/bl_power") == "4" and read("/run/calls") == "", read("/run/calls")
    print("playing: screen off, sound untouched")
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    assert read("/sys/class/backlight/backlight/bl_power") == "0" and read("/run/calls") == ""
    print("lid open: screen back")
    s = standby("lid", "close"); time.sleep(0.5)
    os.close(lock); time.sleep(0.4)
    assert read("/run/calls") == "", "a pause or a skip doesn't put it to sleep at once"
    time.sleep(2)
    assert s.poll() is None and "mute" in read("/run/calls"), read("/run/calls")
    print("sound stopped: ordinary standby (muted)")
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    assert "wake" in read("/run/calls") and read("/sys/class/backlight/backlight/bl_power") == "0"
    os.remove(root + "/run/calls")
    s = standby("lid", "close"); time.sleep(0.5)
    assert "mute" in read("/run/calls")
    print("no lock held (file left over): as before")
    # A message for the menu that came meanwhile (launcher/bird-notice.h) is shown now.
    menu = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); menu.bind("\0bird-menu-level"); menu.settimeout(5)
    put("/run/bird/menu-notice", "warning 8000 save-not-on-card")
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    assert menu.recv(64) == b"Notice" and not os.path.exists(root + "/run/bird/standby.state")
    menu.close(); os.remove(root + "/run/bird/menu-notice")
    print("lid open: the menu is told to look at what waits")
    lock = os.open(root + "/run/bird/stay-awake", os.O_WRONLY)
    fcntl.flock(lock, fcntl.LOCK_EX)
    os.remove(root + "/run/calls")
    s = standby("lid", "close"); time.sleep(0.5)
    assert read("/run/calls") == ""
    fcntl.flock(lock, fcntl.LOCK_UN); time.sleep(7)
    assert "mute" in read("/run/calls"), read("/run/calls")
    print("unlocked but still open: noticed within seconds")
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    os.close(lock)


def download():
    # A download has a lock of its own (bird-jobs.h), and it goes with whoever held it.
    lock = os.open(root + "/run/bird/stay-awake-jobs", os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX)
    s = standby("lid", "close"); time.sleep(0.5)
    assert s.poll() is None and read("/run/calls") == ""
    os.close(lock); time.sleep(2)  # The same short grace as for sound.
    assert "mute" in read("/run/calls"), read("/run/calls")
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    print("a download: screen off and on, then ordinary standby once it is done")
    # With music whose own setting says off: it rests, also while the download runs.
    # Headphones pulled out don't end the download, and a game that opens stands still.
    keeper = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    keeper.bind(root + "/run/bird/music.sock"); keeper.settimeout(3)
    lock = os.open(root + "/run/bird/stay-awake-jobs", os.O_WRONLY)
    fcntl.flock(lock, fcntl.LOCK_EX)
    music = os.open(root + "/run/bird/music-awake", os.O_WRONLY | os.O_CREAT, 0o600)
    os.remove(root + "/run/calls")
    for sounds in (False, True):
        put("/run/jack", "1")
        put("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor", "schedutil")
        if sounds:
            fcntl.flock(music, fcntl.LOCK_EX)
        s = standby("lid", "close")
        assert keeper.recv(64) == (b"alone" if sounds else b"rest")
        time.sleep(0.5)
        put("/run/jack", "0")
        if sounds:
            assert keeper.recv(64) == b"unplugged"
            fcntl.flock(music, fcntl.LOCK_UN)
        time.sleep(2.5)
        assert s.poll() is None and read("/run/calls") == "", read("/run/calls")
        assert read("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor") == "schedutil"
        assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
        assert keeper.recv(64) == b"wake"
        os.remove(root + "/run/calls") if os.path.exists(root + "/run/calls") else None
    put("/run/calls", "")  # the next part removes it
    # Music alone puts the clocks down. A download that starts beside it brings them up.
    fcntl.flock(music, fcntl.LOCK_EX); fcntl.flock(lock, fcntl.LOCK_UN); put("/run/jack", "1")
    clock = lambda: read("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor")
    s = standby("lid", "close"); time.sleep(0.7)
    assert clock() == "powersave", clock()
    fcntl.flock(lock, fcntl.LOCK_EX); time.sleep(1.5)
    assert clock() == "schedutil", clock()
    fcntl.flock(lock, fcntl.LOCK_UN); time.sleep(1.5)
    assert clock() == "powersave", clock()
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0 and clock() == "schedutil"
    # A port that was left and still saves keeps them up until it is gone.
    put("/run/bird/content-runner-closing.state", "1")
    s = standby("lid", "close"); time.sleep(0.7)
    assert clock() == "schedutil", clock()
    os.remove(root + "/run/bird/content-runner-closing.state"); time.sleep(1.5)
    assert clock() == "powersave", clock()
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    put("/run/calls", "")
    os.close(music); os.close(lock)
    keeper.close(); os.remove(root + "/run/bird/music.sock")
    os.remove(root + "/run/bird/music-awake"); os.remove(root + "/run/jack")
    os.remove(root + "/sys/devices/system/cpu/cpufreq/policy0/scaling_governor")
    print("a download beside music: the music keeps its own rule, the download goes on")


def battery():
    # A low battery ends it, unless a cable charges (docs/MUSIC.md).
    lock = os.open(root + "/run/bird/stay-awake", os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX)
    put("/sys/class/power_supply/battery/capacity", "9")
    put("/sys/class/power_supply/battery/status", "Charging")
    s = standby("lid", "close"); time.sleep(0.5)
    assert read("/run/calls") == "", read("/run/calls")
    put("/sys/class/power_supply/battery/status", "Discharging"); time.sleep(6)
    assert s.poll() is None and "mute" in read("/run/calls"), read("/run/calls")
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    os.close(lock)
    os.remove(root + "/sys/class/power_supply/battery/capacity")
    print("low battery: the sound ends, the handheld sleeps")


def player_sound():
    Path(TMP, "player-scope.c").write_text(r"""
    #include <errno.h>
    #include <fcntl.h>
    #include <string.h>
    #include <sys/file.h>
    #include <unistd.h>
    int main(int argc, char **argv)
    {
        int f = open("/run/scope", O_WRONLY | O_CREAT | O_APPEND, 0600);
        if (argc > 1) {
            if (!strcmp(argv[1], "pause")) {
                int chip = open("/run/bird-player.sound", O_RDONLY);
                if (access("/run/no-lock-file", F_OK) &&
                    (chip < 0 || !flock(chip, LOCK_EX | LOCK_NB) || errno != EWOULDBLOCK))
                    argv[1] = "player can still take the chip";
            }
            (void)!write(f, argv[1], strlen(argv[1]));
            (void)!write(f, "\n", 1);
        }
        return 0;
    }
    """)
    subprocess.run(["gcc", "-static", TMP + "/player-scope.c", "-o", root + "/usr/bin/bird-scope"], check=True)
    put("/run/bird/content-session.pid", "1")
    put("/sys/class/power_supply/battery/capacity", "80")
    put("/run/bird/standby.scope", "1")  # the real bird-scope leaves this
    put("/run/jack", "1")
    # The small player has the sound chip to itself while it holds this lock (apps/player/play-sound.h):
    # it gives it back before the sound process rests. Nobody else is told, a file left behind says nothing.
    player = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    player.bind(("127.0.0.1", 55355)); player.setblocking(False)
    def told():
        try:
            return player.recv(64)
        except BlockingIOError:
            return None
    chip = None
    for way in ("no file", "left behind", "held", "missed request"):
        if way != "no file" and chip is None:
            chip = os.open(root + "/run/bird-player.sound", os.O_WRONLY | os.O_CREAT, 0o600)
        if way in ("held", "missed request"):
            fcntl.flock(chip, fcntl.LOCK_EX)
        put("/run/calls", ""); put("/run/scope", "")
        s = standby("lid", "close")
        if way in ("held", "missed request"):
            player.settimeout(4)
            for _ in range(2 if way == "missed request" else 1):
                assert player.recv(64) == b"BIRD_SOUND_AWAY"
                time.sleep(0.1)
                assert not read("/run/scope"), "froze the game with the chip open"
            player.setblocking(False)
            fcntl.flock(chip, fcntl.LOCK_UN)
        time.sleep(0.7)
        assert read("/run/scope") == "pause" and "mute" in read("/run/calls") and told() is None, way
        assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    os.close(chip); player.close(); os.remove(root + "/run/bird-player.sound")
    os.mkdir(root + "/run/bird-player.sound")  # open with O_CREAT now fails
    put("/run/no-lock-file", "")
    put("/run/scope", "")
    s = standby("lid", "close"); time.sleep(0.7)
    assert read("/run/scope") == "pause"
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    os.rmdir(root + "/run/bird-player.sound"); os.remove(root + "/run/no-lock-file")
    print("the small player is asked for the sound chip only while it has it")


def alone():
    # Music that plays on its own: the open game stands still, the sound stays.
    open(TMP + "/freeze.c", "w").write('#include <fcntl.h>\n#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){int f=open("/run/scope",O_WRONLY|O_CREAT|O_APPEND,0600);if(c>1){(void)!write(f,v[1],strlen(v[1]));(void)!write(f,"\\n",1);}return 0;}\n')
    subprocess.run(["gcc", "-static", TMP + "/freeze.c", "-o", root + "/usr/bin/bird-scope"], check=True)
    put("/run/bird/content-session.pid", "1")
    put("/sys/class/power_supply/battery/capacity", "80")
    put("/run/bird/standby.scope", "1")  # the real bird-scope leaves this
    put("/run/jack", "1")
    lock = os.open(root + "/run/bird/music-awake", os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX)
    s = standby("lid", "close"); time.sleep(0.7)
    assert "pause" in read("/run/scope").split() and read("/run/calls") == "", (read("/run/scope"), read("/run/calls"))
    assert read("/sys/class/backlight/backlight/bl_power") == "4"
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    assert "resume" in read("/run/scope").split()
    print("music on its own: the game stands still and goes on with the lid")
    # The same with an app that sounds, such as the radio, beside a download: the
    # app stands still, and the download goes on until it is done.
    app = os.open(root + "/run/bird/stay-awake", os.O_WRONLY | os.O_CREAT, 0o600)
    job = os.open(root + "/run/bird/stay-awake-jobs", os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lock, fcntl.LOCK_UN); fcntl.flock(app, fcntl.LOCK_EX); fcntl.flock(job, fcntl.LOCK_EX)
    put("/run/calls", ""); put("/run/scope", ""); put("/run/jack", "1")
    s = standby("lid", "close"); time.sleep(0.5)
    assert read("/run/scope") == "", read("/run/scope")
    put("/run/jack", "0"); time.sleep(3.5)  # looks every second, and longer than the grace
    assert read("/run/scope").split() == ["pause"] and read("/run/calls") == "", (read("/run/scope"), read("/run/calls"))
    os.close(job); time.sleep(2)
    assert "mute" in read("/run/calls"), read("/run/calls")
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    assert read("/run/scope").split() == ["pause", "resume"], read("/run/scope")
    os.close(app); fcntl.flock(lock, fcntl.LOCK_EX)
    print("an app beside a download: headphones pulled out end only the sound")


def lid_audio():
    # With a game open that stands still, and music on.
    open(TMP + "/freeze-lid.c", "w").write('#include <fcntl.h>\n#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){int f=open("/run/scope",O_WRONLY|O_CREAT|O_APPEND,0600);if(c>1){(void)!write(f,v[1],strlen(v[1]));(void)!write(f,"\\n",1);}return 0;}\n')
    subprocess.run(["gcc", "-static", TMP + "/freeze-lid.c", "-o", root + "/usr/bin/bird-scope"], check=True)
    put("/run/bird/content-session.pid", "1")
    put("/sys/class/power_supply/battery/capacity", "80")
    put("/run/bird/standby.scope", "1")  # the real bird-scope leaves this
    put("/run/calls", ""); put("/run/jack", "1")
    lock = os.open(root + "/run/bird/music-awake", os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX)
    keeper = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    keeper.bind(root + "/run/bird/music.sock"); keeper.settimeout(5)
    # LID AUDIO off, and an app without sound of its own that stays awake, such as
    # the scraper: kept music rests, the app goes on.
    app = os.open(root + "/run/bird/stay-awake", os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lock, fcntl.LOCK_UN); fcntl.flock(app, fcntl.LOCK_EX)
    put("/storage/bird-data/Bird/state/lid-sound", "off"); put("/run/scope", "")
    s = standby("lid", "close")
    assert keeper.recv(64) == b"rest"
    time.sleep(0.5)
    assert read("/run/scope") == "", read("/run/scope")
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    assert keeper.recv(64) == b"wake"
    os.remove(root + "/storage/bird-data/Bird/state/lid-sound")
    os.close(app); fcntl.flock(lock, fcntl.LOCK_EX)
    print("LID AUDIO off beside the scraper: the music rests, the scraper goes on")
    # Headphones pulled out behind the lid: the keeper is told.
    put("/run/jack", "1")
    s = standby("lid", "close")
    heard = [keeper.recv(64).decode()]
    time.sleep(0.5)
    put("/run/jack", "0")
    while heard[-1] != "unplugged":
        heard.append(keeper.recv(64).decode())
    assert heard[0] == "alone", heard
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    while (last := keeper.recv(64)) != b"wake":
        assert last == b"rest", last
    keeper.close(); os.remove(root + "/run/bird/music.sock")
    os.close(lock)
    # A game that opens behind the closed lid is stopped too.
    os.remove(root + "/run/bird/content-session.pid")
    lock = os.open(root + "/run/bird/music-awake", os.O_WRONLY)
    fcntl.flock(lock, fcntl.LOCK_EX)
    open(root + "/run/scope", "w").close()
    put("/run/jack", "1")
    s = standby("lid", "close"); time.sleep(0.7)
    assert "pause" not in read("/run/scope").split()
    put("/run/bird/content-session.pid", "1"); time.sleep(0.7)
    assert "pause" in read("/run/scope").split()
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    print("a game that opens behind the lid stands still")
    os.close(lock)
    # Bluetooth headphones lost: the sound ends here, an app's own too.
    for name in ("music-awake", "stay-awake"):
        held = os.open(root + "/run/bird/" + name, os.O_WRONLY | os.O_CREAT, 0o600)
        fcntl.flock(held, fcntl.LOCK_EX)
        os.remove(root + "/run/calls") if os.path.exists(root + "/run/calls") else None
        s = standby("lid", "close"); time.sleep(0.7)
        assert read("/run/calls") == ""
        put("/run/bird/headphones-lost", "")
        time.sleep(1.5)
        assert s.poll() is None and "mute" in read("/run/calls"), (name, read("/run/calls"))
        assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
        os.close(held)
    print("headphones lost: it sleeps at once")
    print("headphones pulled: the keeper hears of it")


def tv():
    # A TV holds the picture (docs/HDMI.md): the lid does nothing until it lets go.
    tv, light = "/sys/module/bird_tv/parameters/picture", "/sys/class/backlight/backlight/bl_power"
    put(tv, "connected")
    assert standby("lid", "close").wait(5) == 0 and read(light) == "0"
    put(tv, "disconnected")
    s = standby("lid", "still"); time.sleep(0.5)
    assert s.poll() is None and read(light) == "4"
    assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0 and read(light) == "0"
    assert standby("lid", "still").wait(5) == 0 and read(light) == "0"
    print("TV unplugged behind a shut lid: sleeps, but not once the lid is open")
    # Power held in a game, the lid shut while its save is written, and the save
    # fails: it sleeps on. With the lid open the screen comes back.
    open(TMP + "/scope.c", "w").write('#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){if(c>1&&!strcmp(v[1],"save"))while(access("/run/failed",F_OK))usleep(9999);return 0;}\n')
    subprocess.run(["gcc", "-static", TMP + "/scope.c", "-o", root + "/usr/bin/bird-scope"], check=True)
    put("/run/bird/unsaved-1", "")
    for shut in (True, False):
        s = standby("power", "hold"); time.sleep(0.5)
        assert not shut or standby("lid", "close").wait(5) == 0
        put("/run/failed", ""); time.sleep(1)
        assert (s.poll() is None) == shut and read("/sys/class/backlight/backlight/bl_power") == ("4" if shut else "0"), shut
        if shut:
            os.remove(root + "/run/failed")
            assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
        assert read("/sys/class/backlight/backlight/bl_power") == "0"
    print("switching off failed: asleep behind a shut lid, lit with an open one")


def off():
    # A PSP game that still closes behind the menu (bird-behind.h) when Power is held, also with
    # the lid shut: first its end, then the position that it left in memory, then off.
    open(TMP + "/scope-psp.c", "w").write('''#include <fcntl.h>
#include <string.h>
#include <unistd.h>
int main(int c, char **v)
{
    int f = open("/run/scope", O_WRONLY | O_CREAT | O_APPEND, 0600);
    if (c < 2 || write(f, v[1], strlen(v[1])) < 0 || write(f, " ", 1) < 0) return 1;
    if (!strcmp(v[1], "closed")) {
        usleep(700000);
        close(open("/run/bird/unsaved-1", O_CREAT, 0600));
        unlink("/run/bird/content-runner-closing.state");
    }
    return !strcmp(v[1], "save") && unlink("/run/bird/unsaved-1");
}
''')
    subprocess.run(["gcc", "-static", TMP + "/scope-psp.c", "-o", root + "/usr/bin/bird-scope"], check=True)
    open(TMP + "/off.c", "w").write('#include <fcntl.h>\nint main(void){return open("/run/off",O_CREAT,0600)<0;}\n')
    subprocess.run(["gcc", "-static", TMP + "/off.c", "-o", root + "/usr/bin/systemctl"], check=True)
    for shut in (True, False):
        for old in ("/run/scope", "/run/off"):
            if os.path.exists(root + old):
                os.remove(root + old)
        put("/run/bird/content-runner-closing.state", "")
        s = standby("power", "hold"); time.sleep(0.3)
        assert not shut or standby("lid", "close").wait(5) == 0
        s.wait(10)
        assert read("/run/scope").split() == ["closed", "save"] and os.path.exists(root + "/run/off"), (shut, read("/run/scope"))
        assert not os.path.exists(root + "/run/bird/unsaved-1")
        if shut:
            assert standby("lid", "open").wait(5) == 0 # it is still on, as nothing here switches off
    print("a game that closes behind the menu ends and is written before the switch-off")
    # bird-init ends everything before systemctl has answered. That is the switch-off:
    # the note that brings the person back into the game stays.
    open(TMP + "/ends.c", "w").write('#include <signal.h>\n#include <unistd.h>\nint main(void){kill(getppid(),SIGTERM);sleep(5);return 0;}\n')
    os.makedirs(root + "/flash/bird", exist_ok=True)
    subprocess.run(["gcc", "-static", TMP + "/ends.c", "-o", root + "/usr/bin/systemctl"], check=True)
    open(TMP + "/exit.c", "w").write('#include <unistd.h>\nint main(void){return unlink("/run/bird/content-session.pid");}\n')
    subprocess.run(["gcc", "-static", TMP + "/exit.c", "-o", root + "/flash/bird/bird-fixed-control-exit.sh"], check=True)
    put("/storage/bird-data/Bird/state/recent.txt", "/storage/roms/GB/Game.gb")
    put("/run/bird/osd-target", "retroarch")
    put("/run/bird/content-session.pid", "1")
    assert standby("power", "hold").wait(10) == 0
    assert read("/storage/bird-data/Bird/state/resume") == "/storage/roms/GB/Game.gb"
    assert read("/sys/class/backlight/backlight/bl_power") == "4"
    print("ended while asking to switch off: the game's note stays")


globals()[sys.argv[1]]()
