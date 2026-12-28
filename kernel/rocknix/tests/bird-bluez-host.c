/* A stand-in for BlueZ, for test-menu-pages.py: an adapter, a pad that is known and two
 * things in the room. What Pair, Connect and Disconnect do shows as signals. */
#include <dbus/dbus.h>
#include <stdio.h>
#include <string.h>

#define COUNT 3
static struct device { const char *path, *address, *name, *icon; dbus_bool_t paired, connected; int heard; } devices[COUNT] = {
    { "/org/bluez/hci0/dev_1", "00:AA:01:01:00:01", "8BitDo Zero 2", "input-gaming", TRUE, FALSE, 0 },
    { "/org/bluez/hci0/dev_2", "00:AA:01:01:00:02", "Kitchen Speaker", "audio-card", FALSE, FALSE, 1 },
    { "/org/bluez/hci0/dev_3", "00:AA:01:01:00:03", "Wireless Controller", "input-gaming", FALSE, FALSE, 1 },
};
static DBusConnection *bus;

static void entry(DBusMessageIter *dict, const char *key, int type, const char *signature, const void *value)
{
    DBusMessageIter e, v;
    dbus_message_iter_open_container(dict, DBUS_TYPE_DICT_ENTRY, NULL, &e);
    dbus_message_iter_append_basic(&e, DBUS_TYPE_STRING, &key);
    dbus_message_iter_open_container(&e, DBUS_TYPE_VARIANT, signature, &v);
    dbus_message_iter_append_basic(&v, type, value);
    dbus_message_iter_close_container(&e, &v);
    dbus_message_iter_close_container(dict, &e);
}

static void properties(DBusMessageIter *to, const struct device *d)
{
    DBusMessageIter dict;
    dbus_int16_t near = -50;
    dbus_message_iter_open_container(to, DBUS_TYPE_ARRAY, "{sv}", &dict);
    if (d) {
        entry(&dict, "Address", DBUS_TYPE_STRING, "s", &d->address);
        entry(&dict, "Name", DBUS_TYPE_STRING, "s", &d->name);
        entry(&dict, "Icon", DBUS_TYPE_STRING, "s", &d->icon);
        entry(&dict, "Paired", DBUS_TYPE_BOOLEAN, "b", &d->paired);
        entry(&dict, "Connected", DBUS_TYPE_BOOLEAN, "b", &d->connected);
        if (d->heard)
            entry(&dict, "RSSI", DBUS_TYPE_INT16, "n", &near);
    }
    dbus_message_iter_close_container(to, &dict);
}

static void object(DBusMessageIter *to, const char *interface, const struct device *d)
{
    DBusMessageIter all, e;
    dbus_message_iter_open_container(to, DBUS_TYPE_ARRAY, "{sa{sv}}", &all);
    dbus_message_iter_open_container(&all, DBUS_TYPE_DICT_ENTRY, NULL, &e);
    dbus_message_iter_append_basic(&e, DBUS_TYPE_STRING, &interface);
    properties(&e, d);
    dbus_message_iter_close_container(&all, &e);
    dbus_message_iter_close_container(to, &all);
}

static void objects(DBusMessage *reply)
{
    DBusMessageIter i, all, e;
    const char *path = "/org/bluez/hci0";
    dbus_message_iter_init_append(reply, &i);
    dbus_message_iter_open_container(&i, DBUS_TYPE_ARRAY, "{oa{sa{sv}}}", &all);
    for (int n = -1; n < COUNT; n++) {
        if (n >= 0 && !devices[n].paired)
            continue;
        dbus_message_iter_open_container(&all, DBUS_TYPE_DICT_ENTRY, NULL, &e);
        dbus_message_iter_append_basic(&e, DBUS_TYPE_OBJECT_PATH, n < 0 ? &path : &devices[n].path);
        object(&e, n < 0 ? "org.bluez.Adapter1" : "org.bluez.Device1", n < 0 ? NULL : &devices[n]);
        dbus_message_iter_close_container(&all, &e);
    }
    dbus_message_iter_close_container(&i, &all);
}

static void changed(const struct device *d)
{
    const char *interface = "org.bluez.Device1";
    DBusMessageIter i, none;
    DBusMessage *m = dbus_message_new_signal(d->path, "org.freedesktop.DBus.Properties", "PropertiesChanged");
    dbus_message_iter_init_append(m, &i);
    dbus_message_iter_append_basic(&i, DBUS_TYPE_STRING, &interface);
    properties(&i, d);
    dbus_message_iter_open_container(&i, DBUS_TYPE_ARRAY, "s", &none);
    dbus_message_iter_close_container(&i, &none);
    dbus_connection_send(bus, m, NULL);
    dbus_message_unref(m);
}

static void appeared(const struct device *d)
{
    DBusMessageIter i;
    DBusMessage *m = dbus_message_new_signal("/", "org.freedesktop.DBus.ObjectManager", "InterfacesAdded");
    dbus_message_iter_init_append(m, &i);
    dbus_message_iter_append_basic(&i, DBUS_TYPE_OBJECT_PATH, &d->path);
    object(&i, "org.bluez.Device1", d);
    dbus_connection_send(bus, m, NULL);
    dbus_message_unref(m);
}

int main(void)
{
    bus = dbus_bus_get(DBUS_BUS_SYSTEM, NULL);
    if (!bus || dbus_bus_request_name(bus, "org.bluez", 0, NULL) != DBUS_REQUEST_NAME_REPLY_PRIMARY_OWNER)
        return 1;
    puts("ready");
    fflush(stdout);
    while (dbus_connection_read_write(bus, -1)) {
        DBusMessage *m;
        while ((m = dbus_connection_pop_message(bus))) {
            const char *what = dbus_message_get_member(m), *path = dbus_message_get_path(m);
            if (dbus_message_get_type(m) == DBUS_MESSAGE_TYPE_METHOD_CALL) {
                DBusMessage *reply = dbus_message_new_method_return(m);
                printf("%s %s\n", what, path);
                fflush(stdout);
                if (!strcmp(what, "GetManagedObjects"))
                    objects(reply);
                for (int n = 0; n < COUNT; n++) {
                    struct device *d = &devices[n];
                    if (!strcmp(what, "StartDiscovery") && !d->paired)
                        appeared(d);
                    if (strcmp(path, d->path))
                        continue;
                    if (!strcmp(what, "Pair"))
                        d->paired = TRUE;
                    if (!strcmp(what, "Connect") || !strcmp(what, "Disconnect"))
                        d->connected = what[0] == 'C';
                    changed(d);
                }
                dbus_connection_send(bus, reply, NULL);
                dbus_message_unref(reply);
            }
            dbus_message_unref(m);
        }
    }
    return 0;
}
