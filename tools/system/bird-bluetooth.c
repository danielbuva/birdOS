/* Bluetooth switch and pairing (docs/BLUETOOTH.md).
 *
 * BlueZ reconnects bonded devices by itself. An agent is only needed while
 * a new one pairs, so this program registers one for that long and exits.
 * No birdOS process stays behind, and without an agent BlueZ refuses to
 * pair with anybody.
 */
#define _GNU_SOURCE
#include <dbus/dbus.h>
#include <fcntl.h>
#include <glob.h>
#include <linux/gpio.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "bird-bluetooth.h"
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#else
#include "bird-device-contract.h"
#endif

#define BLUEZ "org.bluez"
#define ADAPTER "org.bluez.Adapter1"
#define DEVICE "org.bluez.Device1"
#define AGENT "org.bluez.Agent1"
#define AGENT_PATH "/bird/agent"
/* Exists while the built-in radio has an adapter. */
#define UART_ADAPTER "/sys/bus/serial/devices/serial0-0/bluetooth"
#define OBJECTS "org.freedesktop.DBus.ObjectManager"
#define PROPERTIES "org.freedesktop.DBus.Properties"
/* The radio's Wi-Fi function: there whenever the chip answered at start. */
#ifndef BIRD_WIFI_CARD
#define BIRD_WIFI_CARD "/sys/bus/sdio/devices/mmc2:0001:1"
#endif
#ifndef BIRD_GPIOCHIP
#define BIRD_GPIOCHIP "/dev/gpiochip%d"
#endif
#ifndef BIRD_BLUETOOTH_START_ONLY
#define BIRD_BLUETOOTH_START_ONLY 0
#endif
#ifndef BIRD_BONDS
#define BIRD_BONDS "/storage/.cache/bluetooth"
#endif
#ifndef BIRD_SWITCH_LOCK
#define BIRD_SWITCH_LOCK "/run/bird/bluetooth.lock"
#endif

extern char **environ;

static DBusConnection *bus;
static struct bird_device devices[BIRD_DEVICES];
static char adapter[64];        /* /org/bluez/hci0, or empty */
static char allowed[128];       /* the one device being paired or removed */
static bool live;               /* print devices as they are found */
static volatile sig_atomic_t stop;
/* Tools > Bluetooth: the built-in pad while the screen is open, whether
 * BlueZ changed a device since the last draw, and why a step failed. */
static int screen_input = -1;
static bool changed, cancelled, agent_object;
static const char *failure;
static void screen_key(void);

static void on_signal(int sig)
{
    (void)sig;
    stop = 1;
}

static long now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static int run(const char *const argv[])
{
    pid_t pid;
    int status;
    if (posix_spawnp(&pid, argv[0], NULL, NULL, (char *const *)argv, environ))
        return -1;
    while (waitpid(pid, &status, 0) < 0)
        if (stop)
            return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static int unit(const char *verb, const char *name)
{
    return run((const char *const[]){ "systemctl", verb, name, NULL });
}

/* The settings file has other writers. Use their lock and format. */
static int setting(const char *value)
{
    return run((const char *const[]){ "bash", "-c",
        ". /etc/profile && set_setting controllers.bluetooth.enabled \"$1\"", "bash", value, NULL });
}

/* BlueZ writes each bond to ADAPTER/DEVICE/info. */
static bool bonded_audio(void)
{
    glob_t g;
    bool found = false;
    if (glob(BIRD_BONDS "/*/*/info", 0, NULL, &g) == 0)
        for (size_t i = 0; i < g.gl_pathc && !found; i++)
            found = bird_bond_audio(g.gl_pathv[i]);
    globfree(&g);
    return found;
}

/* ---- What BlueZ knows, kept current by its signals ---- */

static struct bird_device *find(const char *path, bool add)
{
    struct bird_device *spare = NULL;
    for (int i = 0; i < BIRD_DEVICES; i++) {
        if (!strcmp(devices[i].path, path))
            return &devices[i];
        if (!spare && !devices[i].path[0])
            spare = &devices[i];
    }
    if (!add || !spare || strlen(path) >= sizeof(spare->path))
        return NULL;
    memset(spare, 0, sizeof(*spare));
    strcpy(spare->path, path);
    return spare;
}

static void show(const struct bird_device *d)
{
    printf("%s\t%s\t%s\t%s\n", d->address, bird_kind_name(bird_device_kind(d)),
           d->connected ? "connected" : d->paired ? "paired" : "new", d->name[0] ? d->name : d->address);
    fflush(stdout);
}

static void read_device(const char *path, DBusMessageIter *dict)
{
    struct bird_device *d = find(path, true);
    DBusMessageIter e, kv, v;
    bool seen = false;
    if (!d || dbus_message_iter_get_arg_type(dict) != DBUS_TYPE_ARRAY)
        return;
    dbus_message_iter_recurse(dict, &e);
    for (; dbus_message_iter_get_arg_type(&e) == DBUS_TYPE_DICT_ENTRY; dbus_message_iter_next(&e)) {
        const char *key, *s;
        dbus_bool_t b;
        dbus_message_iter_recurse(&e, &kv);
        dbus_message_iter_get_basic(&kv, &key);
        dbus_message_iter_next(&kv);
        dbus_message_iter_recurse(&kv, &v);
        switch (dbus_message_iter_get_arg_type(&v)) {
        case DBUS_TYPE_STRING:
            dbus_message_iter_get_basic(&v, &s);
            if (!strcmp(key, "Address"))
                bird_clean(d->address, sizeof(d->address), s);
            else if (!strcmp(key, "Name"))
                bird_clean(d->name, sizeof(d->name), s);
            else if (!strcmp(key, "Icon"))
                bird_clean(d->icon, sizeof(d->icon), s);
            break;
        case DBUS_TYPE_BOOLEAN:
            dbus_message_iter_get_basic(&v, &b);
            if (!strcmp(key, "Paired"))
                d->paired = b;
            else if (!strcmp(key, "Trusted"))
                d->trusted = b;
            else if (!strcmp(key, "Connected"))
                d->connected = b;
            break;
        case DBUS_TYPE_INT16:
            /* Only present for a device this discovery heard. */
            if (!strcmp(key, "RSSI"))
                seen = d->seen = true;
            break;
        }
    }
    changed = true;
    if (live && seen && !d->shown && d->address[0]) {
        d->shown = true;
        show(d);
    }
}

/* An object's a{sa{sv}}: note the adapter and any device. */
static void read_object(const char *path, DBusMessageIter *interfaces)
{
    DBusMessageIter e, kv;
    if (dbus_message_iter_get_arg_type(interfaces) != DBUS_TYPE_ARRAY)
        return;
    dbus_message_iter_recurse(interfaces, &e);
    for (; dbus_message_iter_get_arg_type(&e) == DBUS_TYPE_DICT_ENTRY; dbus_message_iter_next(&e)) {
        const char *name;
        dbus_message_iter_recurse(&e, &kv);
        dbus_message_iter_get_basic(&kv, &name);
        dbus_message_iter_next(&kv);
        if (!strcmp(name, ADAPTER) && !adapter[0] && strlen(path) < sizeof(adapter))
            strcpy(adapter, path);
        else if (!strcmp(name, DEVICE))
            read_device(path, &kv);
    }
}

static DBusHandlerResult on_message(DBusConnection *c, DBusMessage *m, void *data)
{
    DBusMessageIter i;
    const char *path;
    (void)c;
    (void)data;
    if (dbus_message_get_type(m) != DBUS_MESSAGE_TYPE_SIGNAL || !dbus_message_iter_init(m, &i))
        return DBUS_HANDLER_RESULT_NOT_YET_HANDLED;
    if (dbus_message_has_signature(m, "oa{sa{sv}}") &&
        dbus_message_is_signal(m, OBJECTS, "InterfacesAdded")) {
        dbus_message_iter_get_basic(&i, &path);
        dbus_message_iter_next(&i);
        read_object(path, &i);
    } else if (dbus_message_has_signature(m, "oas") &&
               dbus_message_is_signal(m, OBJECTS, "InterfacesRemoved")) {
        dbus_message_iter_get_basic(&i, &path);
        struct bird_device *d = find(path, false);
        if (d)
            memset(d, 0, sizeof(*d));
        changed = true;
        if (!strcmp(path, adapter))
            adapter[0] = 0;
    } else if (dbus_message_has_signature(m, "sa{sv}as") &&
               dbus_message_is_signal(m, PROPERTIES, "PropertiesChanged")) {
        const char *name;
        dbus_message_iter_get_basic(&i, &name);
        dbus_message_iter_next(&i);
        if (!strcmp(name, DEVICE))
            read_device(dbus_message_get_path(m), &i);
    }
    return DBUS_HANDLER_RESULT_NOT_YET_HANDLED;
}

/* ---- Calls. Signals and agent requests are served while one waits. ---- */

static bool serve(long until)
{
    long left = until - now();
    int fd = -1;
    if (stop || left <= 0)
        return false;
    if (screen_input < 0 || !dbus_connection_get_unix_fd(bus, &fd))
        return dbus_connection_read_write_dispatch(bus, left > 500 ? 500 : (int)left);
    /* With the screen open, the pad is heard at once, so B cancels a step. */
    if (dbus_connection_get_dispatch_status(bus) == DBUS_DISPATCH_DATA_REMAINS)
        return dbus_connection_read_write_dispatch(bus, 0);
    dbus_connection_flush(bus);
    struct pollfd p[2] = { { .fd = fd, .events = POLLIN }, { .fd = screen_input, .events = POLLIN } };
    if (poll(p, 2, left > 500 ? 500 : (int)left) > 0 && p[1].revents)
        screen_key();
    return dbus_connection_read_write_dispatch(bus, 0) && !stop;
}

static DBusMessage *call(DBusMessage *m, int ms, char *error, size_t size)
{
    DBusPendingCall *pending = NULL;
    DBusMessage *reply = NULL;
    long until = now() + ms;
    if (error)
        *error = 0;
    /* libdbus only times a call out for a main loop. This has none. */
    if (!m || !dbus_connection_send_with_reply(bus, m, &pending, DBUS_TIMEOUT_INFINITE) || !pending)
        goto out;
    while (!dbus_pending_call_get_completed(pending) && serve(until))
        ;
    if (!dbus_pending_call_get_completed(pending)) {
        dbus_pending_call_cancel(pending);
        goto out;
    }
    reply = dbus_pending_call_steal_reply(pending);
    if (reply && dbus_message_get_type(reply) == DBUS_MESSAGE_TYPE_ERROR) {
        if (error)
            snprintf(error, size, "%s", dbus_message_get_error_name(reply));
        dbus_message_unref(reply);
        reply = NULL;
    }
out:
    if (pending)
        dbus_pending_call_unref(pending);
    if (m)
        dbus_message_unref(m);
    if (!reply && error && !*error)
        snprintf(error, size, "no answer");
    return reply;
}

static DBusMessage *method(const char *path, const char *interface, const char *name)
{
    return dbus_message_new_method_call(BLUEZ, path, interface, name);
}

static bool simple(const char *path, const char *interface, const char *name, int ms,
                   char *error, size_t size)
{
    DBusMessage *r = call(method(path, interface, name), ms, error, size);
    if (r)
        dbus_message_unref(r);
    return r;
}

static bool set_true(const char *path, const char *interface, const char *name)
{
    DBusMessage *m = method(path, PROPERTIES, "Set");
    DBusMessageIter i, v;
    dbus_bool_t yes = TRUE;
    dbus_message_iter_init_append(m, &i);
    dbus_message_iter_append_basic(&i, DBUS_TYPE_STRING, &interface);
    dbus_message_iter_append_basic(&i, DBUS_TYPE_STRING, &name);
    dbus_message_iter_open_container(&i, DBUS_TYPE_VARIANT, "b", &v);
    dbus_message_iter_append_basic(&v, DBUS_TYPE_BOOLEAN, &yes);
    dbus_message_iter_close_container(&i, &v);
    m = call(m, 5000, NULL, 0);
    if (m)
        dbus_message_unref(m);
    return m;
}

static bool open_bus(void)
{
    DBusMessage *r;
    DBusMessageIter i, e, kv;
    bus = dbus_bus_get_private(DBUS_BUS_SYSTEM, NULL);
    if (!bus)
        return false;
    dbus_connection_set_exit_on_disconnect(bus, FALSE);
    dbus_connection_add_filter(bus, on_message, NULL, NULL);
    dbus_bus_add_match(bus, "type='signal',sender='" BLUEZ "'", NULL);
    /* Ask for no activation: bird-init owns the daemon. */
    if (!dbus_bus_name_has_owner(bus, BLUEZ, NULL))
        return false;
    r = call(method("/", OBJECTS, "GetManagedObjects"), 5000, NULL, 0);
    if (!r)
        return false;
    if (dbus_message_has_signature(r, "a{oa{sa{sv}}}") && dbus_message_iter_init(r, &i)) {
        dbus_message_iter_recurse(&i, &e);
        for (; dbus_message_iter_get_arg_type(&e) == DBUS_TYPE_DICT_ENTRY; dbus_message_iter_next(&e)) {
            const char *path;
            dbus_message_iter_recurse(&e, &kv);
            dbus_message_iter_get_basic(&kv, &path);
            dbus_message_iter_next(&kv);
            read_object(path, &kv);
        }
    }
    dbus_message_unref(r);
    return true;
}

/* The radio takes its firmware after the daemon is up. */
static bool wait_adapter(void)
{
    long until = now() + 8000;
    while (!adapter[0] && serve(until))
        ;
    if (!adapter[0])
        fprintf(stderr, "no Bluetooth adapter\n");
    return adapter[0];
}

/* ---- The agent, for one pairing ---- */

static DBusHandlerResult on_agent(DBusConnection *c, DBusMessage *m, void *data)
{
    const char *path = NULL, *pin = "0000";
    DBusMessage *r;
    DBusMessageIter i;
    (void)data;
    if (dbus_message_get_type(m) != DBUS_MESSAGE_TYPE_METHOD_CALL ||
        !dbus_message_has_interface(m, AGENT))
        return DBUS_HANDLER_RESULT_NOT_YET_HANDLED;
    if (dbus_message_iter_init(m, &i) && dbus_message_iter_get_arg_type(&i) == DBUS_TYPE_OBJECT_PATH)
        dbus_message_iter_get_basic(&i, &path);
    /* Release and Cancel name no device. Everything else must be about the
     * one being paired; a passkey cannot be typed on this side. */
    if (path && (strcmp(path, allowed) || dbus_message_has_member(m, "RequestPasskey")))
        r = dbus_message_new_error(m, "org.bluez.Error.Rejected", "not this device");
    else {
        r = dbus_message_new_method_return(m);
        if (r && dbus_message_has_member(m, "RequestPinCode"))
            dbus_message_append_args(r, DBUS_TYPE_STRING, &pin, DBUS_TYPE_INVALID);
    }
    if (r) {
        dbus_connection_send(c, r, NULL);
        dbus_message_unref(r);
    }
    return DBUS_HANDLER_RESULT_HANDLED;
}

static bool register_agent(void)
{
    static const DBusObjectPathVTable table = { .message_function = on_agent };
    const char *path = AGENT_PATH, *io = "NoInputNoOutput";
    DBusMessage *m, *r;
    if (!agent_object && !dbus_connection_register_object_path(bus, path, &table, NULL))
        return false;
    agent_object = true;
    m = method("/org/bluez", "org.bluez.AgentManager1", "RegisterAgent");
    dbus_message_append_args(m, DBUS_TYPE_OBJECT_PATH, &path, DBUS_TYPE_STRING, &io, DBUS_TYPE_INVALID);
    if (!(r = call(m, 5000, NULL, 0)))
        return false;
    dbus_message_unref(r);
    m = method("/org/bluez", "org.bluez.AgentManager1", "RequestDefaultAgent");
    dbus_message_append_args(m, DBUS_TYPE_OBJECT_PATH, &path, DBUS_TYPE_INVALID);
    if (!(r = call(m, 5000, NULL, 0)))
        return false;
    dbus_message_unref(r);
    return true;
}

/* The screen outlives a pairing. Without an agent BlueZ again refuses
 * everyone, as when no birdOS process runs. */
static void unregister_agent(void)
{
    const char *path = AGENT_PATH;
    DBusMessage *m = method("/org/bluez", "org.bluez.AgentManager1", "UnregisterAgent");
    allowed[0] = 0;
    dbus_message_append_args(m, DBUS_TYPE_OBJECT_PATH, &path, DBUS_TYPE_INVALID);
    if ((m = call(m, 5000, NULL, 0)))
        dbus_message_unref(m);
}

/* BlueZ may answer while the link still closes and then keep the device and
 * its bond. Only its signal that the device is gone counts. */
static bool forget(const char *path)
{
    for (int tries = 0; tries < 4 && find(path, false) && !stop; tries++) {
        DBusMessage *m = method(adapter, ADAPTER, "RemoveDevice");
        long until;
        dbus_message_append_args(m, DBUS_TYPE_OBJECT_PATH, &path, DBUS_TYPE_INVALID);
        if ((m = call(m, 5000, NULL, 0)))
            dbus_message_unref(m);
        until = now() + 1000;
        while (find(path, false) && serve(until))
            ;
    }
    return !find(path, false);
}

static bool join(const char *path, int tries)
{
    char error[128] = "";
    while (tries-- > 0 && !stop) {
        struct bird_device *d = find(path, false);
        if (!d)
            return false;
        /* A controller often opens the connection itself right after pairing. */
        if (simple(path, DEVICE, "Connect", 20000, error, sizeof(error)) ||
            !strcmp(error, "org.bluez.Error.AlreadyConnected"))
            return true;
        long until = now() + 1000;
        while (serve(until))
            ;
    }
    fprintf(stderr, "connecting failed: %s\n", error);
    failure = "PAIRED, BUT COULDN'T CONNECT";
    return false;
}

static bool pair_one(struct bird_device *d)
{
    char error[128], path[sizeof(d->path)];
    enum bird_kind kind = bird_device_kind(d);
    strcpy(path, d->path);
    strcpy(allowed, path);
    fprintf(stderr, "pairing %s\n", d->name[0] ? d->name : d->address);
    if (!d->paired) {
        if (!simple(path, DEVICE, "Pair", 40000, error, sizeof(error)) &&
            strcmp(error, "org.bluez.Error.AlreadyExists")) {
            fprintf(stderr, "pairing failed: %s\n", error);
            failure = "PAIRING FAILED. TRY AGAIN";
            return false;
        }
    }
    /* A trusted device may come back without an agent. */
    if (!set_true(path, DEVICE, "Trusted"))
        return false;
    /* BlueZ offers a headset the audio profile only once PipeWire has
     * registered with it. */
    if (kind == BIRD_AUDIO)
        unit("start", "wireplumber-bluetooth");
    if (!join(path, 3))
        return false;
    if ((d = find(path, false)))
        show(d);
    return true;
}

static int pair(const char *what, int seconds)
{
    long until = now() + seconds * 1000L;
    char error[128];
    failure = "BLUETOOTH IS NOT READY";
    if (!wait_adapter() || !register_agent())
        return 1;
    failure = "PAIRING FAILED. TRY AGAIN";
    set_true(adapter, ADAPTER, "Powered");
    while (!stop && now() < until) {
        struct bird_device *d = NULL;
        if (!simple(adapter, ADAPTER, "StartDiscovery", 10000, error, sizeof(error)) &&
            strcmp(error, "org.bluez.Error.InProgress")) {
            fprintf(stderr, "searching failed: %s\n", error);
            failure = "SEARCH FAILED";
            return 1;
        }
        while (!d) {
            for (int i = 0; i < BIRD_DEVICES && !d; i++)
                if (bird_wanted(&devices[i], what))
                    d = &devices[i];
            if (!d && !serve(until))
                break;
        }
        /* Paging a device while still searching for others is slow. */
        simple(adapter, ADAPTER, "StopDiscovery", 5000, NULL, 0);
        if (!d)
            break;
        char path[sizeof(d->path)];
        strcpy(path, d->path);
        /* Heard, but bonded already: it was reset or paired elsewhere since,
         * or it is just switched on. Only drop a bond that no longer works. */
        if (d->paired && !d->connected && !join(path, 1)) {
            fprintf(stderr, "renewing an old pairing\n");
            if (!forget(path))
                return 1;
            continue;
        }
        if (!(d = find(path, false)))
            continue;
        if (d->paired) {
            show(d);
            return 0;
        }
        if (pair_one(d))
            return 0;
        allowed[0] = 0;
        if ((d = find(path, false))) {
            /* Paired, but nothing here can use it. Trying again won't help. */
            if (d->paired)
                return 1;
            d->seen = false;
        }
    }
    if (!stop) {
        fprintf(stderr, "nothing to pair with was found\n");
        failure = "NO CONTROLLER FOUND IN PAIRING MODE";
    }
    return 1;
}

static int scan(int seconds)
{
    long until = now() + seconds * 1000L;
    if (!wait_adapter())
        return 1;
    set_true(adapter, ADAPTER, "Powered");
    live = true;
    if (!simple(adapter, ADAPTER, "StartDiscovery", 10000, NULL, 0))
        return 1;
    while (serve(until))
        ;
    return 0;
}

/* One switching at a time, the saved setting included. Else the start-up's
 * "start", which read "on", could bring the daemon up after an "off". */
static int hold_switch(void)
{
    int fd = open(BIRD_SWITCH_LOCK, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    while (fd >= 0 && flock(fd, LOCK_EX) && !stop)
        ;
    return fd;
}

static int start(void)
{
    /* The radio's Wi-Fi half didn't answer at start, which leaves the whole
     * chip without power (bird-network.sh, recover_wifi_chip). Try it again
     * before a driver goes looking for it. */
    if (access(BIRD_WIFI_CARD, F_OK))
        run((const char *const[]){ "bash", "/flash/bird/bird-network.sh", "chip", NULL });
    /* SYSTEM does not load the radio's driver at boot: while the chip is
     * silent it asks ten times a second for ever. Loading it here may fail on
     * a unit with only a USB adapter. uhid comes first: BlueZ needs it when a
     * Low Energy controller connects, and does not try again. */
    run((const char *const[]){ "modprobe", "uhid", NULL });
    run((const char *const[]){ "modprobe", "hci_uart", NULL });
    if (unit("start", "bluetooth"))
        return 1;
    /* Controllers need no audio process. */
    if (bonded_audio())
        unit("start", "wireplumber-bluetooth");
    return 0;
}

/* Drive the built-in radio's enable (PG19) low. Until something drives it the
 * pin floats, and the chip's Bluetooth half may run. It keeps the level after
 * release, and the driver takes it over when it loads. While the driver holds
 * it, the request fails and nothing changes. */
static void hold_radio_off(void)
{
    for (int n = 0; n < 4; n++) {
        char path[32];
        struct gpiochip_info info = { 0 };
        snprintf(path, sizeof(path), BIRD_GPIOCHIP, n);
        int chip = open(path, O_RDONLY | O_CLOEXEC);
        if (chip < 0)
            continue;
        if (!ioctl(chip, GPIO_GET_CHIPINFO_IOCTL, &info) && !strcmp(info.label, "300b000.pinctrl")) {
            /* An output starts low. */
            struct gpio_v2_line_request line = { .offsets = { 6 * 32 + 19 }, .num_lines = 1,
                .consumer = "bird-bluetooth", .config.flags = GPIO_V2_LINE_FLAG_OUTPUT };
            if (!ioctl(chip, GPIO_V2_GET_LINE_IOCTL, &line))
                close(line.fd);
        }
        close(chip);
    }
}

static int on(void)
{
    int held = hold_switch(), failed = setting("1") || start();
    close(held);
    return failed;
}

static int off(void)
{
    int held = hold_switch(), failed = setting("0");
    unit("stop", "wireplumber-bluetooth");
    failed |= unit("stop", "bluetooth") != 0;
    run((const char *const[]){ "modprobe", "-r", "uhid", NULL });
    /* Unloading the driver takes the chip's enable low; stopping the daemon
     * leaves the radio powered. Only with an adapter: without one, unloading
     * frees memory the kernel still uses. */
    if (!access(UART_ADAPTER, F_OK))
        failed |= run((const char *const[]){ "modprobe", "-r", "hci_uart", NULL }) != 0;
    close(held);
    return failed;
}


/* ---- Tools > Bluetooth (docs/BLUETOOTH.md#the-screen) ----
 *
 * The launcher hands the panel over and exits; this process draws on the
 * framebuffer, reads the built-in pad and talks to BlueZ itself, then exits
 * back to the menu. It is the same program as the command so that a device's
 * state arrives as BlueZ's own signals, with no second process, socket or
 * polling, and it sleeps in poll() between presses. Off, it opens no bus. */

enum { LIST_X = ((int)BIRD_DEVICE_FB_WIDTH - 544) / 2 };
#define FB_STRIDE (BIRD_DEVICE_FB_STRIDE / 4U)
#define PAPER 0x00efe2d9U
#define PANEL 0x00240a12U
#define MUTED 0x00a08f87U
#define GROUND 0x000a0e14U
#define LIST_Y 116
#define LIST_END 376
#define SLOTS ((LIST_END - LIST_Y) / 30)

static unsigned *fb;
static bool screen_on;          /* the saved switch */
static bool searching;          /* the page's own discovery runs */
static struct bird_row rows[BIRD_ROWS];
static int row_count, selected, first;
static char held[18];           /* the device under the highlight */
static char connecting[18];     /* the device being connected to */
/* What each place on the panel shows, so a signal redraws only changes. */
static char drawn[SLOTS][64];
static int drawn_end = LIST_Y;
static char armed[18];          /* the device X will forget on a second press */
static const char *status;

/* The built-in pad. It is not grabbed: no game runs. */
static int open_pad(void)
{
    return open(BIRD_DEVICE_INPUT_NODE, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
}

static void close_bus(void)
{
    if (bus) {
        dbus_connection_close(bus);
        dbus_connection_unref(bus);
    }
    bus = NULL;
    memset(devices, 0, sizeof(devices));
    adapter[0] = 0;
    agent_object = false;
    searching = false;
    changed = true;
}

static int hint_letters(int x, int y, unsigned color, const char *text, int bytes)
{
    char part[BIRD_SCREEN_COLUMNS * 2];
    snprintf(part, sizeof(part), "%.*s", bytes, text);
    bird_screen_draw(fb, FB_STRIDE, x, y, part, 2, color);
    return x + bytes * 12;
}
#define HINT_PIXEL(x, y, color) fb[(unsigned)(y) * FB_STRIDE + (unsigned)(x)] = (color)
#define HINT_LETTERS hint_letters
#define HINT_MEASURE(text, bytes) ((void)(text), (bytes) * 12)
#include "bird-hint.h"

static void draw_hint(int y, unsigned color, unsigned behind, const char *text)
{
    int left, right;
    hint_span(text, &left, &right);
    int gap = BIRD_DEVICE_FB_WIDTH - (right - left);
    hint_draw((gap > 0 ? gap / 2 : 0) - left, y, color, behind, hint_mix(color, behind, 5), color, text);
}

static const char *hint(void)
{
    const struct bird_row *row = &rows[selected];
    if (row->kind == BIRD_ROW_SWITCH)
        return screen_on ? "A TURN BLUETOOTH OFF" : "A TURN BLUETOOTH ON";
    const struct bird_device *d = &devices[row->device];
    if (!d->paired)
        return "A PAIR";
    if (!strcasecmp(armed, d->address))
        return "PRESS X AGAIN TO FORGET IT";
    return d->connected ? "A DISCONNECT   X FORGET" : "A CONNECT   X FORGET";
}

/* The rows as BlueZ has them now. The highlight stays with its device. */
static void build(void)
{
    row_count = bird_page_rows(devices, screen_on, rows);
    if (held[0])
        for (int i = 0; i < row_count; i++)
            if (rows[i].kind == BIRD_ROW_DEVICE && !strcasecmp(devices[rows[i].device].address, held)) {
                selected = i;
                return;
            }
    if (selected >= row_count)
        selected = row_count - 1;
    while (!bird_selectable(&rows[selected]))
        selected--;
}

static void hold(void)
{
    snprintf(held, sizeof(held), "%s",
             rows[selected].kind == BIRD_ROW_DEVICE ? devices[rows[selected].device].address : "");
}

/* The switch's state at the right of its row, "< ON >", with the arrows the
 * menu puts around a setting's value. */
static void draw_value(int y, const char *value, unsigned tone)
{
    int x = LIST_X + 514 - (int)strlen(value) * 18;
    bird_screen_draw(fb, FB_STRIDE, x, y, value, 3, tone);
    for (int r = 0; r < 5; r++) {
        int in = 3 * (r < 3 ? r : 4 - r);
        bird_screen_fill(fb, FB_STRIDE, x - 15 - in, y + 3 + r * 3, 3, 3, tone);
        bird_screen_fill(fb, FB_STRIDE, LIST_X + 523 + in, y + 3 + r * 3, 3, 3, tone);
    }
}

static void draw_row(const struct bird_row *row, int y, bool is_selected)
{
    char line[BIRD_SCREEN_COLUMNS + 1], name[BIRD_SCREEN_COLUMNS + 1];
    unsigned ink = is_selected ? PANEL : PAPER, back = is_selected ? PAPER : PANEL;
    bird_screen_fill(fb, FB_STRIDE, LIST_X, y, 544, bird_row_height(row), GROUND);
    if (!bird_selectable(row)) {
        const char *text = row->kind == BIRD_ROW_KNOWN ? "KNOWN DEVICES"
                           : row->kind == BIRD_ROW_OTHER ? "OTHER DEVICES"
                                                         : "PUT A CONTROLLER IN PAIRING MODE";
        bird_screen_draw(fb, FB_STRIDE, LIST_X + 20, y + 8, text, 2, MUTED);
        if (row->kind == BIRD_ROW_OTHER && searching)
            bird_screen_draw(fb, FB_STRIDE, LIST_X + 524 - 12 * 12, y + 8, "SEARCHING...", 2, MUTED);
        return;
    }
    bird_screen_fill(fb, FB_STRIDE, LIST_X, y, 544, 44, back);
    if (row->kind == BIRD_ROW_SWITCH) {
        bird_screen_draw(fb, FB_STRIDE, LIST_X + 20, y + 12, "BLUETOOTH", 3, ink);
        draw_value(y + 12, screen_on ? "ON" : "OFF", ink);
        return;
    }
    const struct bird_device *d = &devices[row->device];
    bird_screen_text(name, sizeof(name), d->name[0] ? d->name : d->address);
    bird_screen_line(line, name, d->paired && d->connected ? "CONNECTED" : "");
    if (!strcasecmp(connecting, d->address)) {
        line[18] = 0;       /* the word beside it is smaller, so the name keeps its room */
        bird_screen_draw(fb, FB_STRIDE, LIST_X + 524 - 13 * 12, y + 15, "CONNECTING...", 2, ink);
    }
    bird_screen_draw(fb, FB_STRIDE, LIST_X + 20, y + 12, line, 3, ink);
}

/* A busy step hears only B, which cancels it. */
static bool busy;
static bool page_left;          /* the menu's page was left */
#define PAGE_STATE "/storage/bird-data/Bird/state/"
#define PAGE_LANGUAGES "/storage/bird-data/Bird/languages/"
#include "bird-bluetooth-page.h"

/* Rows only change when a press or BlueZ changes them. */
static void draw(void)
{
    int y = LIST_Y, slot = 0;
    if (paged) {
        page_draw();
        return;
    }
    build();
    first = bird_first_shown(rows, first, selected, LIST_END - LIST_Y);
    for (int i = first; i < row_count && slot < SLOTS; i++, slot++) {
        const struct bird_row *row = &rows[i];
        char look[sizeof(drawn[0])];
        const struct bird_device *d = row->kind == BIRD_ROW_DEVICE ? &devices[row->device] : NULL;
        if (y + bird_row_height(row) > LIST_END)
            break;
        snprintf(look, sizeof(look), "%d %d %d %d%d%d%d%.40s", y, row->kind, i == selected,
                 screen_on, searching, d && d->paired && d->connected,
                 d && !strcasecmp(connecting, d->address), d ? d->name[0] ? d->name : d->address : "");
        if (strcmp(look, drawn[slot])) {
            draw_row(row, y, i == selected);
            strcpy(drawn[slot], look);
        }
        y += bird_row_height(row);
    }
    for (; slot < SLOTS; slot++)
        drawn[slot][0] = 0;
    if (y < drawn_end)
        bird_screen_fill(fb, FB_STRIDE, LIST_X, y, 544, drawn_end - y, GROUND);
    drawn_end = y;
    bird_screen_fill(fb, FB_STRIDE, LIST_X, 380, 544, 36, PANEL);
    if (status)
        bird_screen_draw(fb, FB_STRIDE, LIST_X + 20, 391, status, 2, PAPER);
    else
        draw_hint(391, PAPER, PANEL, hint());
    __sync_synchronize();
    changed = false;
}

static void say(const char *text)
{
    status = text;
    draw();
}

static int read_key(void)
{
    struct input_event e;
    if (paged)
        return page_key();
    while (read(screen_input, &e, sizeof(e)) == sizeof(e)) {
        static int pair;        /* Select and Start together leave at once */
        int bit = e.type != EV_KEY ? 0 : e.code == BTN_SELECT ? 1 : e.code == BTN_START ? 2 : 0;
        pair = e.value ? pair | bit : pair & ~bit;
        if (pair == 3) {
            page_left = true;
            return BTN_SOUTH;
        }
        if (e.type == EV_KEY && e.value == 1)
            return e.code;
    }
    return -1;
}

static void screen_key(void)
{
    int key;
    while ((key = read_key()) >= 0)
        if (busy && key == BTN_SOUTH) {     /* the B legend */
            cancelled = true;
            stop = 1;
        }
}

/* After start() the daemon may still be taking its name. */
static bool reopen_bus(void)
{
    for (int n = 0; n < 25 && !stop; n++) {
        if (open_bus())
            return true;
        close_bus();
        usleep(200000);
    }
    return false;
}

/* Off, there is no daemon to ask: the paired devices are read from its bonds. */
static void load_bonds(void)
{
    glob_t g;
    int n = 0;
    memset(devices, 0, sizeof(devices));
    if (glob(BIRD_BONDS "/*/*/info", 0, NULL, &g) == 0)
        for (size_t i = 0; i < g.gl_pathc && n < BIRD_DEVICES; i++)
            n += bird_read_bond(g.gl_pathv[i], &devices[n]);
    globfree(&g);
    changed = true;
}

/* Forgetting while off: what BlueZ kept for the device goes, and the daemon
 * stays stopped. */
static bool forget_bond(const char *folder)
{
    static const char *const files[] = { "info", "attributes" };
    char path[160];
    for (int i = 0; i < 2; i++) {
        snprintf(path, sizeof(path), "%s/%s", folder, files[i]);
        unlink(path);
    }
    return !rmdir(folder);
}

/* What is nearby is listed while the page is open, as on a phone. BlueZ ends
 * a search by itself when the program leaves the bus. */
static void search_start(void)
{
    char error[128] = "";
    int pad = screen_input;
    if (searching || !bus || !adapter[0] || !screen_on || stop)
        return;
    screen_input = -1;      /* presses wait in the pad's queue meanwhile */
    set_true(adapter, ADAPTER, "Powered");
    searching = simple(adapter, ADAPTER, "StartDiscovery", 3000, error, sizeof(error)) ||
                !strcmp(error, "org.bluez.Error.InProgress");
    screen_input = pad;
    changed |= searching;
}

/* Reaching a device while searching for others is slow. */
static void search_stop(void)
{
    if (searching && bus)
        simple(adapter, ADAPTER, "StopDiscovery", 5000, NULL, 0);
    searching = false;
}

static void switch_on(void)
{
    say("TURNING ON");
    screen_on = !on();
    if (!screen_on || !reopen_bus() || !wait_adapter()) {
        screen_on = bird_enabled(BIRD_SETTINGS);
        status = "BLUETOOTH DIDN'T RESPOND";
    } else {
        status = NULL;
    }
}

static void switch_off(void)
{
    say("TURNING OFF");
    close_bus();
    status = off() ? "COULDN'T TURN IT OFF" : NULL;
    screen_on = bird_enabled(BIRD_SETTINGS);
    if (!screen_on)
        load_bonds();
}

/* A known device picked while Bluetooth is off: on, then to that device. */
static void connect_from_off(const char *address)
{
    snprintf(connecting, sizeof(connecting), "%s", address);
    screen_on = true;       /* the switch and the row say what is happening */
    say("CONNECTING. B CANCELS");
    struct bird_device *d = NULL;
    if (!on()) {
        memset(devices, 0, sizeof(devices));    /* the daemon has them now */
        if (reopen_bus() && wait_adapter()) {
            long until = now() + 3000;
            do
                for (int i = 0; i < BIRD_DEVICES && !d; i++)
                    if (devices[i].paired && !strcasecmp(devices[i].address, connecting))
                        d = &devices[i];
            while (!d && serve(until));
        }
    }
    if (d) {
        char path[sizeof(d->path)];
        strcpy(path, d->path);
        say("CONNECTING. B CANCELS");
        if (bird_device_kind(d) == BIRD_AUDIO)
            unit("start", "wireplumber-bluetooth");
        status = join(path, 3) ? NULL : "NOT CONNECTED. IS IT TURNED ON?";
    } else {
        screen_on = bird_enabled(BIRD_SETTINGS);
        status = "BLUETOOTH DIDN'T RESPOND";
        if (!screen_on)
            load_bonds();
    }
    connecting[0] = 0;
}

static void pair_from_screen(const char *address)
{
    char what[18];
    snprintf(what, sizeof(what), "%s", address);
    say("PAIRING. B CANCELS");
    failure = NULL;
    int failed = pair(what, 60);
    searching = false;      /* pair() stops the search it uses */
    if (cancelled) {        /* B, not a request to end */
        stop = 0;
        simple(adapter, ADAPTER, "StopDiscovery", 5000, NULL, 0);
    }
    unregister_agent();
    status = cancelled ? "PAIRING CANCELED" : failed ? failure : "PAIRED. IT WILL RECONNECT AUTOMATICALLY";
}

static void device_from_screen(int key)
{
    struct bird_device *d = &devices[rows[selected].device];
    char path[sizeof(d->path)];
    if (!d->path[0])
        return;
    if (!d->paired) {
        if (key == BTN_EAST)
            pair_from_screen(d->address);
        return;
    }
    strcpy(path, d->path);
    if (!screen_on && key == BTN_EAST) {
        connect_from_off(d->address);
        armed[0] = 0;
        return;
    }
    if (key == BTN_NORTH) {                 /* the X legend */
        if (strcasecmp(armed, d->address)) {
            snprintf(armed, sizeof(armed), "%s", d->address);
            status = NULL;
            return;
        }
        say("FORGETTING");
        search_stop();
        if (screen_on) {
            status = forget(strcpy(allowed, path)) ? "DEVICE FORGOTTEN" : "COULDN'T FORGET THE DEVICE";
            allowed[0] = 0;
        } else {
            status = forget_bond(path) ? "DEVICE FORGOTTEN" : "COULDN'T FORGET THE DEVICE";
            load_bonds();
        }
    } else if (d->connected) {
        say("DISCONNECTING");
        status = simple(path, DEVICE, "Disconnect", 10000, NULL, 0) ? NULL : "COULDN'T DISCONNECT";
    } else {
        snprintf(connecting, sizeof(connecting), "%s", d->address);
        say("CONNECTING. B CANCELS");
        search_stop();
        if (bird_device_kind(d) == BIRD_AUDIO)
            unit("start", "wireplumber-bluetooth");
        status = join(path, 3) ? NULL : "NOT CONNECTED. IS IT TURNED ON?";
        connecting[0] = 0;
    }
    armed[0] = 0;
}

static void press(int key)
{
    if (changed && !paged)
        draw();             /* rows follow BlueZ's latest signals */
    status = NULL;
    if (key != BTN_NORTH)
        armed[0] = 0;
    if (key == BTN_DPAD_UP || key == BTN_DPAD_DOWN) {
        do
            selected = (selected + (key == BTN_DPAD_UP ? row_count - 1 : 1)) % row_count;
        while (!bird_selectable(&rows[selected]));
        hold();
        return;
    }
    /* Left and right change the switch, as they change a setting. */
    if ((key == BTN_DPAD_LEFT || key == BTN_DPAD_RIGHT) && rows[selected].kind == BIRD_ROW_SWITCH)
        key = BTN_EAST;
    if (key != BTN_EAST && key != BTN_NORTH)  /* the A legend, then X */
        return;
    hold();
    busy = true;
    if (rows[selected].kind == BIRD_ROW_SWITCH) {
        if (key == BTN_EAST)
            screen_on ? switch_off() : switch_on();
    } else if (bus || !screen_on) {
        device_from_screen(key);
    }
    busy = false;
    if (cancelled) {
        stop = 0;
        if (!status || strcmp(status, "PAIRING CANCELED"))
            status = "CANCELED";
    }
    cancelled = false;
}

static bool open_panel(void)
{
    int fbfd = open(BIRD_DEVICE_FRAMEBUFFER_NODE, O_RDWR | O_CLOEXEC);
    screen_input = open_pad();
    if (fbfd < 0 || screen_input < 0) {
        fprintf(stderr, "no panel or pad\n");
        return false;
    }
    fb = mmap(NULL, BIRD_DEVICE_FB_MAPPING_BYTES, PROT_READ | PROT_WRITE, MAP_SHARED, fbfd, 0);
    close(fbfd);
    if (fb == MAP_FAILED)
        return false;
    bird_screen_fill(fb, FB_STRIDE, 0, 0, BIRD_DEVICE_FB_WIDTH, BIRD_DEVICE_FB_HEIGHT, 0x000a0e14U);
    bird_screen_fill(fb, FB_STRIDE, LIST_X, 54, 544, 52, PAPER);
    bird_screen_draw(fb, FB_STRIDE, LIST_X + 20, 70, "NETWORK / BLUETOOTH", 3, PANEL);
    draw_hint(432, MUTED, 0x000a0e14U, "A SELECT   X FORGET   B BACK");
    return true;
}

/* page: rows of the menu itself, instead of the whole panel. */
static int screen(bool page)
{
    paged = page;
    if (page) {
        page_words();
        screen_input = page_listen();
    }
    if (page ? screen_input < 0 : !open_panel())
        return 1;
    /* The first frame needs only the saved switch. */
    screen_on = bird_enabled(BIRD_SETTINGS);
    draw();
    busy = true;            /* B leaves even while the bus opens */
    if (screen_on && !open_bus())
        close_bus();
    else if (!screen_on)
        load_bonds();
    busy = false;
    draw();
    while (!stop && !page_left) {
        struct pollfd p[2] = { { .fd = screen_input, .events = POLLIN }, { .fd = -1 } };
        int key, ready;
        if (bus) {
            if (dbus_connection_get_dispatch_status(bus) == DBUS_DISPATCH_DATA_REMAINS) {
                dbus_connection_dispatch(bus);
                continue;
            }
            dbus_connection_flush(bus);
            dbus_connection_get_unix_fd(bus, &p[1].fd);
            p[1].events = POLLIN;
        }
        search_start();
        if (changed)
            draw();
        ready = poll(p, 2, paged ? PAGE_LOOK_MS : -1);
        if (!ready && !page_tell(NULL))
            break;
        if (ready < 0)
            continue;               /* a signal sets stop */
        if (p[0].revents & (POLLERR | POLLHUP | POLLNVAL))
            break;
        if (bus && p[1].revents && !dbus_connection_read_write_dispatch(bus, 0)) {
            close_bus();            /* the daemon or the bus went away */
            screen_on = bird_enabled(BIRD_SETTINGS);
            if (!screen_on)
                load_bonds();
        }
        while (!stop && (key = read_key()) >= 0) {
            if (key == BTN_SOUTH)   /* the B legend */
                stop = 1;
            else {
                press(key);
                draw();
            }
        }
    }
    close_bus();
    if (!paged)
        munmap(fb, BIRD_DEVICE_FB_MAPPING_BYTES);
    close(screen_input);
    return 0;
}

static int usage(void)
{
    fputs("Usage: bird-bluetooth COMMAND\n"
          "  on | off             switch Bluetooth and remember it\n"
          "  start                start it if it was left on\n"
          "  pair [ADDRESS|audio] pair the first controller found, a device, or headphones\n"
          "  scan [SECONDS]       print devices as they are found\n"
          "  list                 print paired devices\n"
          "  connect ADDRESS | disconnect ADDRESS | remove ADDRESS\n"
          "  screen               the Bluetooth screen on the panel\n"
          "  page                 the same as a page of the menu\n"
          "Lines are ADDRESS, KIND, STATE and NAME, separated by tabs.\n", stderr);
    return 2;
}

int main(int argc, char **argv)
{
    const char *command = argc > 1 ? argv[1] : "", *arg = argc > 2 ? argv[2] : NULL;
    struct sigaction sa = { .sa_handler = on_signal };
    bool address = arg && bird_address(arg);
    if (argc > 3)
        return BIRD_BLUETOOTH_START_ONLY ? 2 : usage();
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
    if (!strcmp(command, "start") && !arg) {
        hold_switch();          /* until this program ends */
        if (bird_enabled(BIRD_SETTINGS))
            return start();
        hold_radio_off();
        return 0;
    }
    /* The one-shot restores the switch without loading the UI or libdbus.
     * Deliberately link it without libdbus so a new dependency fails the build. */
    if (BIRD_BLUETOOTH_START_ONLY)
        return 2;
    if (!strcmp(command, "on") && !arg)
        return on();
    if (!strcmp(command, "off") && !arg)
        return off();
    if ((!strcmp(command, "screen") || !strcmp(command, "page")) && !arg)
        return screen(command[0] == 'p');

    int seconds = 30;
    bool pairing = !strcmp(command, "pair") && (!arg || address || !strcmp(arg, "audio"));
    bool scanning = !strcmp(command, "scan") && (!arg || (seconds = atoi(arg)) > 0);
    bool listing = !strcmp(command, "list") && !arg;
    bool one = address && (!strcmp(command, "connect") || !strcmp(command, "disconnect") ||
                           !strcmp(command, "remove"));
    if (!pairing && !scanning && !listing && !one)
        return usage();
    if (!open_bus()) {
        fprintf(stderr, "Bluetooth is off\n");
        return 1;
    }
    if (pairing)
        return pair(arg, 60);
    if (scanning)
        return scan(seconds);
    for (int i = 0; i < BIRD_DEVICES; i++) {
        struct bird_device *d = &devices[i];
        if (listing && d->paired)
            show(d);
        if (!one || strcasecmp(d->address, arg))
            continue;
        if (command[0] == 'r')
            return !forget(strcpy(allowed, d->path));
        if (command[0] == 'd')
            return !simple(d->path, DEVICE, "Disconnect", 10000, NULL, 0);
        if (bird_device_kind(d) == BIRD_AUDIO)
            unit("start", "wireplumber-bluetooth");
        return !join(d->path, 3);
    }
    if (one)
        fprintf(stderr, "unknown device\n");
    return one;
}
