/* bird-init's fixed table for the RG34XX-SP console SYSTEM.
 * Mirrors the units the integrated build runs on C (docs/SUPERVISOR.md).
 * Order matters: shutdown stops services in reverse table order.
 * bird-dev writes the built-in devices' udev records at boot and udevd
 * starts later; dbus is still a plain service. */

#ifndef BIRD_DEV
#define BIRD_DEV "/usr/bin/bird-dev"
#endif

static const char *const common_env[] = {
    "PATH=/usr/bin:/usr/sbin:/bin:/sbin",
    "HOME=/storage",
    "LANG=C.UTF-8",
    "XDG_RUNTIME_DIR=/var/run/0-runtime-dir",
    NULL,
};

static const struct { const char *what, *where, *type, *opts; unsigned long flags; } mounts[] = {
    { "tmpfs", "/tmp", "tmpfs", "mode=1777,size=50%,nr_inodes=1m", MS_NOSUID | MS_NODEV | MS_STRICTATIME },
    { "tmpfs", "/var", "tmpfs", "mode=755", 0 },
    /* The USB gadget lives here. */
    { "configfs", "/sys/kernel/config", "configfs", NULL, MS_NOSUID | MS_NODEV | MS_NOEXEC },
};

/* From the tmpfiles.d inputs that have a consumer on this device. */
/* An owner, for daemons that drop to it, is the user the comment starts with:
 * its two numbers in the image's /etc/passwd. console.sh fails when they differ. */
static const struct { const char *path; mode_t mode; unsigned uid, gid; } directories[] = {
    { "/run/bird", 0755 },
    { "/run/bird/log", 0750 },
    { "/run/user", 0755 },
    { "/run/rocknix", 0755 },
    { "/run/rocknix/debug", 0755 },
    { "/run/dbus", 0755 },
    { "/run/pipewire", 0755 },     /* systemd's RuntimeDirectory=pipewire */
    { "/run/udev", 0755 },
    { "/run/systemd", 0755 },
    { "/run/systemd/resolve", 0755, 103, 107 }, /* systemd-resolve, RuntimeDirectory= of the network stack */
    { "/run/systemd/timesync", 0755, 104, 108 }, /* systemd-timesync */
    /* PipeWire makes its socket there and ends without it. Not by /var/run, a link that comes after these. */
    { "/run/0-runtime-dir", 0700 },
    { "/run/0-runtime-dir/pulse", 0755 },
    { "/var/log", 0755 },
    { "/var/cache", 0755 },
    { "/var/lib", 0755 },
    { "/var/lib/systemd", 0755 },
    { "/var/lib/systemd/timesync", 0755, 104, 108 }, /* systemd-timesync */
    { "/var/spool", 0755 },
    { "/var/empty", 0600 },
    { "/var/tmp", 01777 },
    { "/tmp/.X11-unix", 01777 },
    { "/tmp/.ICE-unix", 01777 },
    { "/storage/assets", 0777 },
    { "/storage/cores", 0777 },
    { "/storage/database", 0777 },
    { "/storage/joypads", 0777 },
    { "/storage/overlays", 0777 },
    { "/storage/remappings", 0777 },
    { "/storage/shaders", 0777 },
    { "/storage/.tmp", 0755 },
    { "/storage/.tmp/cores-workdir", 0777 },
    { "/storage/.tmp/joypads-workdir", 0777 },
    { "/storage/.tmp/database-workdir", 0777 },
    { "/storage/.tmp/assets-workdir", 0777 },
    { "/storage/.tmp/overlays-workdir", 0777 },
    { "/storage/.tmp/shaders-workdir", 0777 },
    { "/storage/.cache", 0755 },
    { "/storage/.cache/rfkill", 0755 },
    { "/storage/.cache/iwd", 0755 },
    { "/storage/.cache/iwd/ap", 0755 },
    { "/storage/.cache/ssh", 0755 },
    { "/storage/.cache/bluetooth", 0700 }, /* bluetooth.service's BindPaths= */
    { "/var/lib/bluetooth", 0700 },
    { "/run/bird-powerstate", 0700 },     /* powerstate's RuntimeDirectory= */
    { "/run/bird-screen-off-charge", 0700 }, /* its unit's RuntimeDirectory= */
    { "/storage/.ssh", 0700 },
};

/* The modules that name a device node. console.sh fails when this is not
 * the kernel's modules.devname. */
static const struct { const char *path; unsigned major, minor; mode_t mode; } nodes[] = {
    { "/dev/net/tun", 10, 200, 0666 },
    { "/dev/uhid", 10, 239, 0600 },
};

static const struct { const char *path, *target; } links[] = {
    { "/var/run", "../run" },
    { "/var/lib/systemd/rfkill", "/storage/.cache/rfkill" },
};

/* 50-default.conf and 50-pid-max.conf, without the network-only rows that
 * have no interface at boot. */
static const struct { const char *file, *value; } sysctls[] = {
    { "/proc/sys/kernel/sysrq", "16" },
    /* The selector says 20, so that a kernel that crashes in its first moments leaves the
     * restart to the loader's 16 s watchdog: the firmware of older loaders can't restart
     * while that runs (kernel/uboot-fast/jump/patches/restart-bl31.py). Here it is off. */
    { "/proc/sys/kernel/panic", "5" },
    { "/proc/sys/kernel/core_uses_pid", "1" },
    { "/proc/sys/kernel/pid_max", "4194304" },
    { "/proc/sys/fs/protected_hardlinks", "1" },
    { "/proc/sys/fs/protected_symlinks", "1" },
    { "/proc/sys/fs/protected_regular", "1" },
    { "/proc/sys/fs/protected_fifos", "1" },
    { "/proc/sys/net/ipv4/conf/default/rp_filter", "2" },
    { "/proc/sys/net/ipv4/conf/default/accept_source_route", "0" },
    { "/proc/sys/net/ipv4/conf/default/promote_secondaries", "1" },
};

#define ARGV(...) ((const char *const[]){ __VA_ARGS__, NULL })
#define ENV(...) ((const char *const[]){ __VA_ARGS__, NULL })

#define PW_ENV ENV("PIPEWIRE_RUNTIME_DIR=/run/pipewire", \
                   "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/dbus/system_bus_socket", \
                   "GIO_USE_VFS=local")

/* RetroArch's six writable views. ROCKNIX's tmp-*.mount units carry the
 * options; the SYSTEM build fails if bird-mounts.fstab, made from them by
 * units.sh, stops matching this table (console.sh). */
static const struct { const char *where, *options; } overlays[] = {
    { "/tmp/joypads", "lowerdir=/usr/share/libretro/autoconfig,upperdir=/storage/joypads,workdir=/storage/.tmp/joypads-workdir" },
    { "/tmp/overlays", "lowerdir=/usr/share/retroarch-overlays,upperdir=/storage/overlays,workdir=/storage/.tmp/overlays-workdir" },
    { "/tmp/cores", "lowerdir=/usr/lib/libretro,upperdir=/storage/cores,workdir=/storage/.tmp/cores-workdir" },
    { "/tmp/assets", "lowerdir=/usr/share/retroarch-assets,upperdir=/storage/assets,workdir=/storage/.tmp/assets-workdir" },
    { "/tmp/database", "lowerdir=/usr/share/libretro-database,upperdir=/storage/database,workdir=/storage/.tmp/database-workdir" },
    { "/tmp/shaders", "lowerdir=/usr/share/common-shaders:/usr/share/glsl-shaders:/usr/share/slang-shaders,upperdir=/storage/shaders,workdir=/storage/.tmp/shaders-workdir" },
};

/* A build split into parts (BIRD_ALPHA_PARTS=1) mounts the last game's emulator
 * before that game is read ahead. A whole build has nothing to wait for. */
#ifdef BIRD_PARTS
#define LAST_GAME_AFTER "bird-readahead bird-parts"
#else
#define LAST_GAME_AFTER "bird-readahead"
#endif

static const struct service services[] = {
    { .name = "userconfig", .kind = ONESHOT, .argv = ARGV("/usr/bin/userconfig-setup"),
      .unless_exists = "/storage/.configured" },
    { .name = "bird-mounts", .kind = ONESHOT,
      .argv = ARGV("/usr/lib/systemd/systemd", "--overlays") },
    /* So rocknix-autostart finds its files in memory. */
    { .name = "bird-warm", .kind = ONESHOT, .after = "userconfig", .ignore_failure = true,
      .argv = ARGV("/usr/bin/bird-ready", "warm") },
    /* The built-in devices' udev records, checked against sysfs
     * (bird-dev.c). udevd runs only around device events: the coldplug
     * after the menu or a queued game, a USB or Bluetooth device. */
    { .name = "bird-dev", .kind = ONESHOT, .ignore_failure = true,
      .argv = ARGV(BIRD_DEV, "restore") },
    { .name = "bird-dev-watch", .kind = SIMPLE, .after = "bird-dev",
      .argv = ARGV(BIRD_DEV, "watch"), .restart = ON_FAILURE, .restart_ms = 1000 },
    { .name = "systemd-udevd", .kind = SIMPLE, .on_demand = true,
      .argv = ARGV("/usr/lib/systemd/systemd-udevd"), .restart = ALWAYS, .restart_ms = 0 },
    /* Only Bluetooth and the network stack use the system bus; they pull
     * it in. Audio runs without it. */
    { .name = "dbus", .kind = SIMPLE, .on_demand = true,
      .argv = ARGV("/usr/bin/dbus-daemon", "--system", "--nofork", "--nopidfile", "--syslog-only"),
      .restart = ON_FAILURE, .restart_ms = 1000, .ready_path = "/run/dbus/system_bus_socket" },
    /* All audio is one process (docs/AUDIO_SESSION.md): the PipeWire daemon
     * with birdOS's session module and the Pulse server loaded into it, in
     * place of WirePlumber and pipewire-pulse. Powering the codec up takes
     * 0.27 s, so aplay does it with empty input while the daemon loads. The
     * shell, BusyBox's because it is smaller than bash, becomes the daemon.
     * Its module waits for that child before it probes the card
     * (bird-audio.c). The Pulse socket does not wait: a client that comes
     * first plays on a dummy output until the speaker appears.
     * It ends with 0 on a stray TERM, and without it there is no sound until
     * the next start. So it comes back whatever ended it. */
    { .name = "pipewire", .kind = SIMPLE, .after = "bird-mounts bird-dev",
      .argv = ARGV("/usr/bin/busybox", "sh", "-c",
                   /* bird-click, with menu clicks on, already holds it. So does the small
                    * player (apps/player/play-sound.h) if this service died in its game:
                    * then aplay comes after its lock. */
                   "h=; [ ! -f /run/bird-click.pid ] || read h </run/bird-click.pid; "
                   "[ -n \"$h\" ] && kill -0 $h 2>/dev/null || { "
                   "l=; [ ! -e /run/bird-player.sound ] || l='flock /run/bird-player.sound'; "
                   "$l aplay -N -q -D hw:Codec,0 -t raw -c 2 -f S16_LE -r 48000 -B 20000 -F 5000 /dev/null & h=$!; }; "
                   "export BIRD_CODEC_JOB=$h; "
                   "exec /usr/bin/pipewire -c bird.conf"),
      .restart = ALWAYS, .restart_ms = 1000, .env = PW_ENV,
      .ready_path = "/var/run/0-runtime-dir/pulse/native" },
    { .name = "seatd", .kind = SIMPLE, .argv = ARGV("/usr/bin/seatd", "-u", "root"),
      .restart = ALWAYS, .restart_ms = 1000 },
    /* The early start mounted the folders. bird-ready checks that, and runs
     * /flash/bird/fixed-storage.sh, which repairs, only when something differs. */
    { .name = "rocknix-automount", .kind = ONESHOT, .after = "userconfig",
      .argv = ARGV("/usr/bin/bird-ready", "storage") },
    { .name = "input", .kind = SIMPLE, .after = "bird-dev",
      .argv = ARGV("/flash/bird/bird-fixed-controls"), .restart = ALWAYS, .restart_ms = 250,
      /* C's CPU mask stays fixed. */
      .binds = ARGV("ro /sys/devices/system/cpu/cpu1/online", "ro /sys/devices/system/cpu/cpu2/online",
                    "ro /sys/devices/system/cpu/cpu3/online") },
    { .name = "bird-screen-off-charge", .kind = ONESHOT, .after = "input rocknix-automount", .nice = 19,
      .if_exists = "/storage/.config/bird-screen-off-charge/activate.sh",
      .argv = ARGV("/usr/bin/busybox", "sh", "/storage/.config/bird-screen-off-charge/activate.sh",
                   "activate") },
    { .name = "powerstate", .kind = SIMPLE, .after = "rocknix-automount",
      .argv = ARGV("/flash/bird/bird-powerstate", "--charge-policy"),
      .restart = ON_FAILURE, .restart_ms = 1000 },
    /* Without it no game starts and nothing in the menu switches the handheld
     * off. So it starts again whatever ended it (it ends with 0 on a stray
     * TERM), and also when rocknix-automount failed. */
    { .name = "essway", .kind = SIMPLE, .after = "rocknix-automount seatd",
      .argv = ARGV("/flash/bird/supervisor.sh"), .restart = ALWAYS, .restart_ms = 1000,
      .restart_backs_off = true, .post = ARGV("/usr/bin/bird-scope", "recover"), .stop_ms = 20000,
      .env = ENV("BIRD_INLINE_PANEL=1") },
    /* bird-ready compares what the start-up scripts would write and hands
     * over to them (/flash/bird/bird-autostart) at the first difference.
     * RetroArch may start half way, on the profile contract. Applications
     * are ready without sound and without the views bird-mounts makes: a
     * launch waits for both itself (bird-run.h), and so does the volume
     * worker for sound. */
    { .name = "rocknix-autostart", .kind = ONESHOT,
      .after = "userconfig bird-dev rocknix-automount seatd powerstate essway",
      .binds = ARGV("/dev/null /dev/console"),
      .argv = ARGV("/usr/bin/bird-ready", "start") },
#ifdef BIRD_PARTS
    /* The emulator of the game played last, where the build keeps them in parts.
     * Beside the read ahead, at normal priority: a launch may wait for the same
     * mount. */
    { .name = "bird-parts", .kind = ONESHOT, .after = "rocknix-autostart", .ignore_failure = true,
      .wait_ms = 4000, .argv = ARGV("/usr/bin/bird-scope", "parts") },
#endif
    /* A game chosen before the shell (essway) is there (bird-first.h): a start
     * straight into the last game, whose menu has ended by now and left this
     * file. On B 0.1 s to the game's picture with /init's quick hand-over
     * (docs/APPS_READY_PATH.md). The same if somebody chose a game before PID 1
     * comes to this line. In any other start the file isn't there yet,
     * no program runs for it, and the shell starts the game. */
    { .name = "bird-first-game", .kind = ONESHOT, .after = "rocknix-automount seatd", .ignore_failure = true,
      /* Shorter than essway's, whose shell waits for a stuck one to be killed. */
      .if_exists = "/run/bird/bird-launch-action", .stop_ms = 18000,
      .argv = ARGV("/usr/bin/bird-scope", "first") },
    /* A game may start now, and would wait at about 200 places for the card
     * and the unpacking. Bring RetroArch, its libraries and the driver into
     * memory first (docs/SD_CARD.md). The other devices can wait a second.
     * It reads block by block, so other card reads hardly wait for it. It takes
     * a second. If a read hangs, the drivers below are loaded without it. */
    { .name = "bird-readahead", .kind = ONESHOT, .after = "rocknix-autostart", .nice = 19, .idle_io = true,
      .ignore_failure = true, .wait_ms = 4000, .argv = ARGV("/usr/bin/bird-ready", "unpack") },
    /* Then what most people start again: the game played last, and its core.
     * The second card waits for it, but not for a read that hangs. */
    { .name = "bird-last-game", .kind = ONESHOT, .after = LAST_GAME_AFTER, .nice = 19, .idle_io = true,
      .ignore_failure = true, .wait_ms = 10000, .argv = ARGV("/usr/bin/bird-ready", "last") },
    /* The emulator and the game somebody rests on in the menu, which asks for them
     * (launcher/bird-ahead.h, docs/APPS_READY_PATH.md). Off unless the person turns
     * Read ahead on: bird-last-game, or the menu itself, makes this file then, so
     * PID 1 never looks at the card for it. A launch may wait for its mount, so it
     * takes the lowest priority itself, for the reading. */
    { .name = "bird-ahead", .kind = ONESHOT, .on_demand = true, .after = "bird-last-game",
      .ignore_failure = true, .if_exists = "/run/bird/ahead-on",
      .argv = ARGV("/usr/bin/bird-scope", "ahead") },
    /* The menu's sounds and music, when the person chose them (docs/MENU.md).
     * After applications are ready and their files are in memory. The menu
     * restarts it when the choice changes; without the file it is skipped. */
    { .name = "bird-chime", .kind = SIMPLE, .after = "bird-last-game", .ignore_failure = true,
      .if_exists = "/storage/bird-data/Bird/state/menu-sound", .argv = ARGV("/usr/bin/bird-chime"),
      .restart = ON_FAILURE, .restart_ms = 2000, .stop_ms = 1000, .env = PW_ENV },
    /* The drivers of the USB ports for accessories are modules. Loading them
     * reads kmod from the card, so applications come first. bird-dev-watch
     * hears of what is plugged in. The USB cable's port is in the kernel. */
    { .name = "bird-usb-hosts", .kind = ONESHOT, .after = "rocknix-autostart", .ignore_failure = true,
      .argv = ARGV(BIRD_DEV, "hosts") },
    /* User hardware database rules (/storage/.config/hwdb.d), as ROCKNIX's
     * systemd-hwdb-update: compiled only when a rule file is nonempty, with
     * /run seen as /etc/udev so it writes /run/hwdb.bin. Otherwise libudev
     * reads the image's prebuilt database. Before the remaining devices,
     * which do without a rule file that takes too long. */
    { .name = "bird-hwdb", .kind = ONESHOT, .after = "rocknix-autostart", .ignore_failure = true,
      .wait_ms = 10000,
      .binds = ARGV("/run /etc/udev"),
      .argv = ARGV("/bin/sh", "-c",
                   "for f in /storage/.config/hwdb.d/*.hwdb; do [ -s \"$f\" ] || continue; "
                   "ln -sfn /storage/.config/hwdb.d /run/hwdb.d && exec systemd-hwdb update; done") },
    /* When nobody is waiting: the kinds of device whose driver is a module
     * (Wi-Fi, Bluetooth, the crash log's memory) or whose record a later
     * reader opens. The built-in ones a game needs are in bird-dev's table,
     * and no rule does anything for the other three quarters. */
    { .name = "bird-coldplug", .kind = ONESHOT, .after = "rocknix-autostart bird-hwdb bird-readahead",
      .ignore_failure = true,
      .argv = ARGV("/bin/sh", "-c",
                   "set -- /run/bird/content-runner-*.state; [ ! -e \"$1\" ] || sleep 4; "
                   BIRD_DEV " udevd || exit 1; "
                   "exec udevadm trigger --settle --type=devices --action=add "
                   "--subsystem-match=block --subsystem-match=net --subsystem-match=sdio "
                   "--subsystem-match=platform --subsystem-match=i2c --subsystem-match=serial "
                   "--subsystem-match=bluetooth --subsystem-match=rfkill --subsystem-match=rtc "
                   "--subsystem-match=misc --subsystem-match=usb") },
    /* What the release check left for later: the menu's background. */
    { .name = "bird-picture", .kind = ONESHOT, .after = "bird-coldplug", .nice = 19, .idle_io = true,
      .ignore_failure = true, .argv = ARGV("/usr/bin/bird-ready", "picture") },
    /* A card in the second slot (docs/SECOND_CARD.md). bird-dev asks again
     * whenever one goes in or out. Without one this is a shell that ends. */
    { .name = "bird-second-card", .kind = ONESHOT, .after = "bird-coldplug bird-last-game", .nice = 19, .idle_io = true,
      .ignore_failure = true, .stop_ms = 1000,
      .argv = ARGV("/usr/bin/busybox", "sh", "-c",
                   "[ -e /sys/class/block/mmcblk1 ] || [ -e /run/bird/second-card.json ] || exit 0; "
                   "exec python3 -B /flash/bird/bird-second-card.py settle") },
    /* The replay loads ramoops. Save how the previous boot ended
     * (docs/CRASH_LOG.md). */
    { .name = "bird-crashlog", .kind = ONESHOT, .after = "bird-coldplug", .nice = 19,
      .if_exists = "/storage/bird-data/Bird", .argv = ARGV("/usr/bin/bird-crashlog") },
    /* The card gave up on a write (card-write-errors.patch): the menu says so. Looked at
     * once applications are ready, so it costs the start nothing. The log above finds a
     * card that drops what it is given without a word (docs/SD_CARD.md). */
    { .name = "bird-card-refuses", .kind = ONESHOT, .on_demand = true, .after = "rocknix-autostart",
      .ignore_failure = true, .counts = "/sys/block/mmcblk0/write_errors",
      .argv = ARGV("/usr/bin/bird-crashlog", "refused") },
    /* Bluetooth, from rocknix-bluetooth enable. The audio session has no
     * Bluetooth or bus, so headsets get a WirePlumber instance of their own
     * (audio.sh), which lives and stops with bluetoothd. */
    { .name = "bluetooth", .kind = SIMPLE, .on_demand = true, .after = "dbus", .requires = "dbus",
      .if_exists = "/sys/class/bluetooth", .argv = ARGV("/usr/libexec/bluetooth/bluetoothd"),
      .binds = ARGV("/storage/.cache/bluetooth /var/lib/bluetooth"), .ready_bus = "org.bluez",
      .restart = ON_FAILURE, .restart_ms = 1000 },
    { .name = "wireplumber-bluetooth", .kind = SIMPLE, .on_demand = true,
      .after = "bluetooth pipewire", .requires = "bluetooth",
      .argv = ARGV("/usr/bin/wireplumber", "-p", "bluetooth"), .restart = ON_FAILURE,
      .restart_ms = 1000, .env = PW_ENV },
    /* Bluetooth that was left on comes back once the adapter can exist. */
    { .name = "bird-bluetooth", .kind = ONESHOT, .after = "bird-coldplug", .ignore_failure = true,
      .argv = ARGV("/usr/bin/bird-bluetooth-start", "start") },
    /* Wi-Fi that was left switched on (docs/WIFI.md) comes back once the menu
     * and applications are up. The test is one look at the card's switch file. */
    { .name = "bird-wifi", .kind = ONESHOT, .after = "bird-coldplug bird-last-game", .nice = 19,
      .ignore_failure = true, .if_exists = "/storage/bird-data/Bird/state/wifi-on",
      .argv = ARGV("/bin/bash", "/flash/bird/bird-network.sh", "wifi-start", "kept") },
    /* The pages of the menu that a program fills (launcher/bird-page.h). The menu asks
     * for one when its row is opened, and says when it is left. Asked again before the
     * last one has put the radio away, the new one waits for that. Two of them leave
     * something running: a last try to join, and the link the game then plays over. */
    { .name = "bird-page-wifi", .kind = SIMPLE, .on_demand = true, .ignore_failure = true, .leaves = true,
      .argv = ARGV("/flash/bird/bird-input-tester", "--wifi-page"), .stop_ms = 15000 },
    { .name = "bird-page-bluetooth", .kind = SIMPLE, .on_demand = true, .ignore_failure = true,
      .argv = ARGV("/usr/bin/bird-bluetooth", "page"), .stop_ms = 15000 },
    { .name = "bird-page-players", .kind = SIMPLE, .on_demand = true, .ignore_failure = true,
      .argv = ARGV("/usr/bin/bird-players", "page"), .stop_ms = 2000 },
    { .name = "bird-page-together", .kind = SIMPLE, .on_demand = true, .ignore_failure = true, .leaves = true,
      .argv = ARGV("/usr/bin/bird-together", "page"), .stop_ms = 15000 },
    /* The network stack, from bird-network.sh. As with systemd's Type=dbus
     * and notify units, a start returns once the daemon is on the bus. */
    { .name = "systemd-rfkill", .kind = SIMPLE, .on_demand = true,
      .argv = ARGV("/usr/lib/systemd/systemd-rfkill") },
    { .name = "systemd-resolved", .kind = SIMPLE, .on_demand = true, .after = "dbus", .requires = "dbus",
      .argv = ARGV("/usr/lib/systemd/systemd-resolved"), .restart = ON_FAILURE, .restart_ms = 1000,
      .ready_bus = "org.freedesktop.resolve1" },
    { .name = "systemd-timesyncd", .kind = SIMPLE, .on_demand = true, .after = "dbus", .requires = "dbus",
      .argv = ARGV("/usr/lib/systemd/systemd-timesyncd"), .restart = ON_FAILURE, .restart_ms = 1000,
      .ready_bus = "org.freedesktop.timesync1" },
    { .name = "iwd", .kind = SIMPLE, .on_demand = true, .after = "dbus", .requires = "dbus",
      .if_exists = "/run/bird/network-request", .argv = ARGV("/usr/lib/iwd"),
      /* iwd waits one fixed second after TERM and saves nothing that lasts. */
      .restart = ON_FAILURE, .restart_ms = 1000, .ready_bus = "net.connman.iwd", .stop_ms = 100 },
    { .name = "NetworkManager", .kind = SIMPLE, .on_demand = true, .after = "dbus iwd", .requires = "dbus",
      .argv = ARGV("/usr/sbin/NetworkManager", "--no-daemon"), .restart = ON_FAILURE, .restart_ms = 1000,
      .ready_bus = "org.freedesktop.NetworkManager", .stop_ms = 1000 },
#ifdef BIRD_INIT_CHECK
    /* Guest checks only (tools/system/check-system.py --bird-init). */
    { .name = "bird-check", .kind = ONESHOT,
      .after = "rocknix-autostart rocknix-automount pipewire seatd bird-mounts bird-hwdb",
      .argv = ARGV(BIRD_INIT_CHECK) },
#endif
    /* The USB link, kiosk compositor and content guard start as
     * transient services through the systemd-run shim (bird-init.c). */
};
