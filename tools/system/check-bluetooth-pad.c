/* A Bluetooth adapter and a gamepad in range of it, for the Bluetooth guest
 * (tools/cloud/bluetooth_guest.py). Built with BlueZ's own emulator, whose
 * adapter appears through /dev/vhci. The kernel, bluetoothd and
 * bird-bluetooth on the other side are the real ones.
 *
 *   check-bluetooth-pad             run both until killed
 *     USR1  the pad connects by itself, as when it is switched on
 *     USR2  the pad drops the link, or stops calling
 *   check-bluetooth-pad watch EVENT N
 *     print the kernel's time for N button events
 *
 * Every report toggles a button and prints when the pad sent it.
 */
#define _GNU_SOURCE
#include "emulator/bthost.c"
#include "emulator/btdev.h"
#include "emulator/vhci.h"
#include "src/shared/mainloop.h"
#include "src/shared/timeout.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <sys/signalfd.h>
#include <sys/socket.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>

#define LINK 1    /* below any PSM a pad opens: still proving who it is */
#define CONTROL 0x11
#define INTERRUPT 0x13

static struct vhci *vhci;
static struct btdev *pad;
static struct bthost *host;
static int wire[2];
static uint16_t handle, interrupt;
static uint8_t button;
static uint16_t calling;    /* LINK, then the PSM being opened */
static bool paging, encrypted;

static long long now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}

/* Eight buttons and one stick. */
static const uint8_t descriptor[] = {
    0x05, 0x01, 0x09, 0x05, 0xa1, 0x01, 0x05, 0x09, 0x19, 0x01, 0x29, 0x08, 0x15, 0x00, 0x25, 0x01,
    0x75, 0x01, 0x95, 0x08, 0x81, 0x02, 0x05, 0x01, 0x09, 0x30, 0x09, 0x31, 0x15, 0x81, 0x25, 0x7f,
    0x75, 0x08, 0x95, 0x02, 0x81, 0x02, 0xc0,
};

/* Minimal HOGP test fixture, not a model of a particular radio or pad.
 * The report map is the sole fault point: service discovery and bonding
 * are allowed to finish independently of the test. */
enum { ATT_CID = 4, MAP = 3, REPORT = 5, CCC = 6, REF = 7 };
static bool le, subscribed, silent;
static unsigned map_delay, pending;

static void le_send(const void *data, unsigned len)
{
    bthost_send_cid(host, handle, ATT_CID, data, len);
}

static bool le_map_reply(void *data)
{
    uint8_t p[1 + sizeof(descriptor)] = { 0x0b };
    pending = 0;
    if (!bthost_find_conn(host, handle))
        return false;
    memcpy(p + 1, descriptor, sizeof(descriptor));
    le_send(p, sizeof(p));
    printf("LE report map sent\n");
    return false;
}

static void le_att(const void *data, uint16_t len, void *user)
{
    static const uint8_t type[] = { 0, 0, 3, 0x4b, 3, 0x4d, 2, 8 };
    const uint8_t *q = data;
    uint8_t p[64];
    unsigned h = len >= 3 ? get_le16(q + 1) : 0;
    unsigned end = len >= 5 ? get_le16(q + 3) : 0;
    unsigned uuid = len == 7 ? get_le16(q + 5) : 0, n = 0;
    uint8_t error = 0x0a;  /* No more matching attributes. */
    if (!len)
        return;
    switch (q[0]) {
    case 0x02: /* Exchange MTU. */
        if (len != 3)
            break;
        le_send((uint8_t[]){ 0x03, 64, 0 }, 3);
        return;
    case 0x10: /* Read primary service group. */
        if (h == 1 && uuid == 0x2800) {
            le_send((uint8_t[]){ 0x11, 6, 1, 0, REF, 0, 0x12, 0x18 }, 8);
            return;
        }
        break;
    case 0x08: /* Discover the two HID characteristics. */
        if (uuid != 0x2803)
            break;
        p[0] = 0x09; p[1] = 7; n = 2;
        for (unsigned i = 2; i <= 4; i += 2)
            if (i >= h && i <= end) {
                const uint8_t attrs[] = { i, 0, i == 2 ? 2 : 0x12, i + 1, 0, type[i + 1], 0x2a };
                memcpy(p + n, attrs, sizeof(attrs)); n += sizeof(attrs);
            }
        if (n > 2) {
            le_send(p, n);
            return;
        }
        break;
    case 0x04: /* Find report descriptors. */
        p[0] = 0x05; p[1] = 1; n = 2;
        for (unsigned i = CCC; i <= REF; i++)
            if (i >= h && i <= end) {
                const uint8_t attr[] = { i, 0, type[i], 0x29 };
                memcpy(p + n, attr, sizeof(attr)); n += sizeof(attr);
            }
        if (n > 2) {
            le_send(p, n);
            return;
        }
        break;
    case 0x0a:
        if (h == REF) {
            le_send((uint8_t[]){ 0x0b, 0, 1 }, 3); /* No report ID, input. */
            return;
        }
        if (h == CCC) {
            le_send((uint8_t[]){ 0x0b, subscribed, 0 }, 3);
            return;
        }
        if (h == REPORT) {
            le_send((uint8_t[]){ 0x0b, button, 0, 0 }, 4);
            return;
        }
        if (h == MAP) {
            printf("LE report map requested (%s, %u ms)\n",
                   silent ? "silent" : "reply", map_delay);
            if (!silent) {
                if (map_delay)
                    pending = timeout_add(map_delay, le_map_reply, NULL, NULL);
                else
                    le_map_reply(NULL);
            }
            return;
        }
        break;
    case 0x12:
        if (h == CCC && len == 5) {
            subscribed = get_le16(q + 3) == 1;
            le_send((uint8_t[]){ 0x13 }, 1);
            return;
        }
        error = 0x03;
        break;
    case 0x52: /* Write command has no response. */
        return;
    default:
        error = 0x06;
        break;
    }
    le_send((uint8_t[]){ 0x01, q[0], h, h >> 8, error }, 5);
}

/* ---- The service record ---- */

static uint8_t record[512];
static size_t used;

static void bytes(const void *data, size_t n)
{
    memcpy(record + used, data, n);
    used += n;
}
static void u8(uint8_t type, uint8_t v) { bytes((uint8_t[]){ type, v }, 2); }
static void u16(uint8_t type, uint16_t v) { bytes((uint8_t[]){ type, v >> 8, v }, 3); }
static size_t open_seq(void) { bytes((uint8_t[]){ 0x35, 0 }, 2); return used; }
static void close_seq(size_t start) { record[start - 1] = used - start; }
#define SEQ(...) do { size_t start_ = open_seq(); __VA_ARGS__; close_seq(start_); } while (0)
#define ATTRIBUTE(id) u16(0x09, id)
#define UUID(v) u16(0x19, v)

static void make_record(void)
{
    static const uint8_t le_adv[] = {
        2, 0x01, 0x06, 3, 0x03, 0x12, 0x18, 3, 0x19, 0xc4, 0x03,
        12, 0x09, 'B', 'i', 'r', 'd', ' ', 'L', 'E', ' ', 'p', 'a', 'd',
    };
    if (le) {
        /* The emulator's legacy distributed-key path is incomplete.
         * Exercise normal secure-connections bonding instead. */
        bthost_set_io_capability(host, 0x03); /* no input, no output */
        bthost_set_auth_req(host, 0x01); /* bonding */
        bthost_set_sc_support(host, true);
        bthost_set_adv_data(host, le_adv, sizeof(le_adv));
        bthost_set_adv_enable(host, 1);
        printf("LE advertising\n");
        return;
    }
    static const char name[] = "Bird test pad";
    /* Attribute lists, then this one record's attributes. */
    bytes((uint8_t[]){ 0x36, 0, 0, 0x36, 0, 0 }, 6);
    ATTRIBUTE(0x0000), bytes((uint8_t[]){ 0x0a, 0, 1, 0, 1 }, 5);
    ATTRIBUTE(0x0001); SEQ(UUID(0x1124));
    ATTRIBUTE(0x0004); SEQ(SEQ(UUID(0x0100); u16(0x09, CONTROL)); SEQ(UUID(0x0011)));
    ATTRIBUTE(0x0005); SEQ(UUID(0x1002));
    ATTRIBUTE(0x0009); SEQ(SEQ(UUID(0x1124); u16(0x09, 0x0101)));
    ATTRIBUTE(0x000d); SEQ(SEQ(SEQ(UUID(0x0100); u16(0x09, INTERRUPT)); SEQ(UUID(0x0011))));
    ATTRIBUTE(0x0100), u8(0x25, sizeof(name) - 1), bytes(name, sizeof(name) - 1);
    ATTRIBUTE(0x0201), u16(0x09, 0x0111);
    ATTRIBUTE(0x0202), u8(0x08, 0x08);
    ATTRIBUTE(0x0203), u8(0x08, 0);
    ATTRIBUTE(0x0204), u8(0x28, 1);
    ATTRIBUTE(0x0205), u8(0x28, 1);
    ATTRIBUTE(0x0206);
    SEQ(SEQ(u8(0x08, 0x22); u8(0x25, sizeof(descriptor)); bytes(descriptor, sizeof(descriptor))));
    ATTRIBUTE(0x020e), u8(0x28, 0);
    record[1] = (used - 3) >> 8, record[2] = used - 3;
    record[4] = (used - 6) >> 8, record[5] = used - 6;
}

static uint16_t sdp;

static void on_sdp(const void *data, uint16_t len, void *user)
{
    static const uint8_t none[] = { 0x35, 0 };
    const uint8_t *request = data, *lists = none;
    uint8_t reply[600];
    size_t n = sizeof(none);
    if (len < 10 || request[0] != 0x06)
        return;
    /* The search pattern is a sequence holding one UUID, of any length. */
    for (int i = 7; i + 1 < len && i < 14; i++)
        if ((request[i] == 0x01 && request[i + 1] == 0x00) ||
            (request[i] == 0x11 && request[i + 1] == 0x24)) {
            lists = record;
            n = used;
            break;
        }
    reply[0] = 0x07;
    memcpy(reply + 1, request + 1, 2);
    reply[3] = (n + 3) >> 8, reply[4] = n + 3;
    reply[5] = n >> 8, reply[6] = n;
    memcpy(reply + 7, lists, n);
    reply[7 + n] = 0;
    bthost_send_cid(host, handle, sdp, reply, n + 8);
}

static void on_control(const void *data, uint16_t len, void *user)
{
    const uint8_t ok = 0;
    if (len && (*(const uint8_t *)data & 0xf0) != 0x10)
        bthost_send_cid(host, handle, (uintptr_t)user, &ok, 1);
}

static void on_channel(uint16_t h, uint16_t cid, void *user)
{
    uintptr_t psm = (uintptr_t)user;
    if (psm == 1) {
        sdp = cid;
        bthost_add_cid_hook(host, h, cid, on_sdp, NULL);
    } else if (psm == CONTROL)
        bthost_add_cid_hook(host, h, cid, on_control, (void *)(uintptr_t)cid);
    else {
        interrupt = cid;
        calling = 0;
        printf("PAD interrupt channel\n");
    }
}

/* The pad opens its own channels when it was the one to connect. The host
 * first answers "pending" while it checks the link key, so look for the
 * channel it finally names. */
static void dial(uint16_t psm)
{
    struct bt_l2cap_pdu_conn_req q = { .psm = cpu_to_le16(psm), .scid = cpu_to_le16(0x100 + psm) };
    calling = psm;
    bthost_l2cap_req(host, handle, BT_L2CAP_PDU_CONN_REQ, &q, sizeof(q), NULL, NULL);
}

static void answered(void)
{
    struct btconn *conn = bthost_find_conn(host, handle);
    struct l2conn *c = conn ? btconn_find_l2cap_conn_by_scid(conn, 0x100 + calling) : NULL;
    if (!c || !c->dcid || c->dcid == c->scid)
        return;
    if (calling == CONTROL) {
        dial(INTERRUPT);
        return;
    }
    calling = 0;
    interrupt = c->dcid;
    printf("PAD reconnected\n");
}

static void on_link(uint16_t h, void *user)
{
    handle = h;
    if (le) {
        subscribed = false;
        if (pending)
            timeout_remove(pending);
        pending = 0;
        bthost_add_cid_hook(host, h, ATT_CID, le_att, NULL);
        printf("LE link\n");
        return;
    }
    printf("PAD link\n");
    /* It proves who it is and encrypts first, or the host refuses. */
    if (calling)
        bthost_request_auth(host, h);
}

static void on_timer(int fd, uint32_t events, void *user)
{
    uint64_t n;
    uint8_t report[4] = { 0xa1 };
    struct btdev *adapter = vhci_get_btdev(vhci);
    if (read(fd, &n, sizeof(n)) != sizeof(n))
        return;
    if (le) {
        if (subscribed && bthost_find_conn(host, handle)) {
            uint8_t notification[] = { 0x1b, REPORT, 0, button ^= 1, 0, 0 };
            le_send(notification, sizeof(notification));
        }
        return;
    }
    /* A real pad pages for seconds. The emulator only looks once, so call
     * when the adapter listens. */
    if (paging && btdev_get_scan_enable(adapter) & 2) {
        paging = false;
        bthost_hci_connect(host, btdev_get_bdaddr(adapter), BDADDR_BREDR);
    }
    if (encrypted) {
        encrypted = false;
        dial(CONTROL);
    } else if (calling > LINK)
        answered();
    if (!interrupt)
        return;
    if (!bthost_find_conn(host, handle)) {
        interrupt = 0;
        printf("PAD link lost\n");
        return;
    }
    report[1] = button ^= 1;
    printf("SENT %lld %d\n", now(), button);
    bthost_send_cid(host, handle, interrupt, report, sizeof(report));
}

/* BlueZ's main loop only watches for INT and TERM. */
static void on_signal(int fd, uint32_t events, void *user)
{
    struct signalfd_siginfo sig;
    if (read(fd, &sig, sizeof(sig)) != sizeof(sig))
        return;
    if (sig.ssi_signo == SIGUSR1) {
        calling = LINK;
        paging = true;
        interrupt = 0;
    } else if (sig.ssi_signo == SIGUSR2) {
        paging = false;
        calling = 0;
        bthost_hci_disconnect(host, handle, 0x13);
    } else
        mainloop_quit();
}

/* ---- The wire between the pad's controller and its host ---- */

static void from_host(const struct iovec *iov, int n, void *user)
{
    if (writev(wire[1], iov, n) < 0)
        perror("wire");
}
static void from_controller(const struct iovec *iov, int n, void *user)
{
    if (writev(wire[0], iov, n) < 0)
        perror("wire");
}
static void to_controller(int fd, uint32_t events, void *user)
{
    uint8_t buf[4096];
    ssize_t n = read(fd, buf, sizeof(buf));
    if (n > 0)
        btdev_receive_h4(pad, buf, n);
}
/* BlueZ's emulated host never remembers a link key. Remember it here. */
static void to_host(int fd, uint32_t events, void *user)
{
    static struct bt_hci_cmd_link_key_request_reply bond;
    static bool bonded;
    uint8_t buf[4096];
    ssize_t n = read(fd, buf, sizeof(buf));
    if (n >= 25 && buf[0] == BT_H4_EVT_PKT && buf[1] == BT_HCI_EVT_LINK_KEY_NOTIFY) {
        memcpy(bond.bdaddr, buf + 3, 6);
        memcpy(bond.link_key, buf + 9, 16);
        bonded = true;
    } else if (n >= 9 && buf[0] == BT_H4_EVT_PKT && buf[1] == BT_HCI_EVT_LINK_KEY_REQUEST && bonded) {
        send_command(host, BT_HCI_CMD_LINK_KEY_REQUEST_REPLY, &bond, sizeof(bond));
        return;
    } else if (n >= 7 && buf[0] == BT_H4_EVT_PKT && buf[1] == BT_HCI_EVT_ENCRYPT_CHANGE && calling == LINK)
        encrypted = true;
    if (n > 0)
        bthost_receive_h4(host, buf, n);
}

static void ready(void)
{
    static const uint8_t le_adv[] = {
        2, 0x01, 0x06, 3, 0x03, 0x12, 0x18, 3, 0x19, 0xc4, 0x03,
        12, 0x09, 'B', 'i', 'r', 'd', ' ', 'L', 'E', ' ', 'p', 'a', 'd',
    };
    if (le) {
        /* The emulator's legacy distributed-key path is incomplete.
         * Exercise normal secure-connections bonding instead. */
        bthost_set_io_capability(host, 0x03); /* no input, no output */
        bthost_set_auth_req(host, 0x01); /* bonding */
        bthost_set_sc_support(host, true);
        bthost_set_adv_data(host, le_adv, sizeof(le_adv));
        bthost_set_adv_enable(host, 1);
        printf("LE advertising\n");
        return;
    }
    static const char name[] = "Bird test pad\t\x1b[31m";
    struct bt_hci_cmd_write_class_of_dev class = { .dev_class = { 0x08, 0x25, 0x00 } };
    struct bt_hci_cmd_write_ext_inquiry_response eir = { 0 };
    struct bt_hci_cmd_write_inquiry_mode mode = { .mode = 2 };
    struct bt_hci_cmd_write_local_name local = { 0 };
    memcpy(local.name, name, sizeof(name));
    send_command(host, BT_HCI_CMD_WRITE_LOCAL_NAME, &local, sizeof(local));
    eir.data[0] = sizeof(name);
    eir.data[1] = 0x09;
    memcpy(eir.data + 2, name, sizeof(name) - 1);
    send_command(host, BT_HCI_CMD_WRITE_CLASS_OF_DEV, &class, sizeof(class));
    send_command(host, BT_HCI_CMD_WRITE_EXT_INQUIRY_RESPONSE, &eir, sizeof(eir));
    send_command(host, BT_HCI_CMD_WRITE_INQUIRY_MODE, &mode, sizeof(mode));
    bthost_write_ssp_mode(host, 1);
    bthost_write_scan_enable(host, 3);
    printf("PAD ready\n");
}

static int watch(const char *path, int count)
{
    struct input_event e;
    int fd = open(path, O_RDONLY), clock = CLOCK_MONOTONIC;
    if (fd < 0 || ioctl(fd, EVIOCSCLOCKID, &clock))
        return 1;
    while (count && read(fd, &e, sizeof(e)) == sizeof(e))
        if (e.type == EV_KEY) {
            printf("GOT %lld %d\n", e.input_event_sec * 1000000LL + e.input_event_usec, e.value);
            count--;
        }
    close(fd);
    return count != 0;
}

int main(int argc, char **argv)
{
    struct itimerspec every = { { 0, 50000000 }, { 0, 50000000 } };
    int timer = timerfd_create(CLOCK_MONOTONIC, TFD_NONBLOCK);
    sigset_t mask;
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (argc == 4 && !strcmp(argv[1], "watch"))
        return watch(argv[2], atoi(argv[3]));
    if (argc == 3 && !strcmp(argv[1], "le")) {
        char *end;
        le = true;
        silent = !strcmp(argv[2], "silent");
        unsigned long delay = silent ? 0 : strtoul(argv[2], &end, 10);
        if (!silent && (!*argv[2] || *end || delay > 29000))
            return 2;
        map_delay = delay;
    } else if (argc != 1)
        return 2;
    if (!le)
        make_record();
    mainloop_init();
    enum btdev_type type = le ? BTDEV_TYPE_LE : BTDEV_TYPE_BREDR;
    if (!(vhci = vhci_open(type)) || !(pad = btdev_create(type, 7)) ||
        !(host = bthost_create()) || socketpair(AF_UNIX, SOCK_SEQPACKET, 0, wire))
        return perror("emulator"), 1;
    btdev_set_send_handler(pad, from_controller, NULL);
    bthost_set_send_handler(host, from_host, NULL);
    mainloop_add_fd(wire[0], EPOLLIN, to_controller, NULL, NULL);
    mainloop_add_fd(wire[1], EPOLLIN, to_host, NULL, NULL);
    timerfd_settime(timer, 0, &every, NULL);
    mainloop_add_fd(timer, EPOLLIN, on_timer, NULL, NULL);
    sigemptyset(&mask);
    sigaddset(&mask, SIGUSR1);
    sigaddset(&mask, SIGUSR2);
    sigaddset(&mask, SIGTERM);
    sigprocmask(SIG_BLOCK, &mask, NULL);
    mainloop_add_fd(signalfd(-1, &mask, 0), EPOLLIN, on_signal, NULL, NULL);
    bthost_set_connect_cb(host, on_link, NULL);
    bthost_add_l2cap_server(host, 1, on_channel, NULL, (void *)1);
    bthost_add_l2cap_server(host, CONTROL, on_channel, NULL, (void *)CONTROL);
    bthost_add_l2cap_server(host, INTERRUPT, on_channel, NULL, (void *)INTERRUPT);
    bthost_notify_ready(host, ready);
    bthost_start(host);
    return mainloop_run();
}
