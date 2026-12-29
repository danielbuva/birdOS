/* SPDX-License-Identifier: GPL-3.0-or-later
 *
 * birdOS audio session, a module inside the PipeWire daemon. It does the
 * session manager's fixed jobs for this device and nothing else:
 *   - one device per sound card, the best profile and jack route (ACP);
 *   - the saved volume on every route before the first sample;
 *   - the default output and input;
 *   - connecting each application's stream to its output;
 *   - closing an output 5 s after its last sound;
 *   - its own thread ahead of a busy game while a Pulse program plays;
 *   - an attached TV first, the codec again when it is unplugged.
 * It keeps no state files, runs on the daemon's main loop and never wakes
 * while nothing changes. Bluetooth audio still comes from WirePlumber's own
 * instance, started with bluetoothd. See docs/AUDIO_SESSION.md. */
#define _GNU_SOURCE             /* SCHED_RESET_ON_FORK */
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <linux/netlink.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/wait.h>

#include <spa/monitor/device.h>
#include <spa/monitor/event.h>
#include <spa/monitor/utils.h>
#include <spa/node/command.h>
#include <spa/param/audio/raw-utils.h>
#include <spa/param/format-utils.h>
#include <spa/param/param.h>
#include <spa/param/port-config.h>
#include <spa/param/props.h>
#include <spa/param/route.h>
#include <spa/pod/builder.h>
#include <spa/pod/dynamic.h>
#include <spa/pod/iter.h>
#include <spa/pod/parser.h>
#include <spa/utils/keys.h>
#include <spa/utils/names.h>
#include <spa/utils/result.h>
#include <spa/utils/string.h>

#include <pipewire/impl.h>
#include <pipewire/pipewire.h>

#include "bird-music.h"
#include "bird-audio.h"

PW_LOG_TOPIC_STATIC(topic, "mod.bird-audio");
#define PW_LOG_TOPIC_DEFAULT topic

#define SUSPEND_SECONDS 5
#define LINK_RETRIES 5
#define MAX_PORTS 64
#define PULSE_PRIORITY 5            /* pulse-thread.patch: the same at the program's end */

enum kind { SINK, SOURCE, PLAYBACK, CAPTURE };

struct impl {
    struct pw_context *context;
    struct pw_loop *loop;
    struct pw_impl_module *module;
    struct spa_hook module_listener, context_listener;
    struct pw_impl_metadata *metadata;
    struct spa_hook metadata_listener;
    struct spa_source *work;        /* one pass over the graph */

    struct spa_handle *monitor;     /* api.alsa.enum.udev */
    struct spa_hook monitor_listener;
    struct spa_source *codec;       /* the job that powers the codec up */
    pid_t codec_job;
    struct spa_list cards, headsets, nodes;

    char wanted[2][256];            /* default.configured.audio.{sink,source} */
    char chosen[2][256];            /* default.audio.{sink,source} */
    float level;                    /* linear volume of every ACP route */

    char hdmi_status[256];          /* whether a TV takes sound */
    struct spa_source *hdmi;        /* kernel uevents, once an HDMI output exists */
    bool tv, tv_arrived;
    bool ahead;                     /* this thread is at real-time PULSE_PRIORITY */
};

/* A card stands between ACP and the daemon's device: it names the nodes
 * ACP announces and passes volume changes to them. */
struct card {
    struct spa_list link;
    struct impl *impl;
    uint32_t id;
    struct spa_handle *handle;
    struct spa_device *acp;
    struct spa_hook acp_listener;
    struct spa_device proxy;
    struct spa_hook_list hooks;
    struct pw_impl_device *device;
    struct spa_hook device_listener;
    char name[128], description[128];
    int32_t profile;                    /* the last one chosen here */
    int32_t route[BIRD_MAX_DEVICES];    /* active port of each ACP device */
    bool changed;
};

/* A Bluetooth device, in WirePlumber's process. Its answers arrive later. */
struct headset {
    struct spa_list link;
    struct spa_device *remote;
    struct spa_hook remote_listener, device_listener;
    struct best_profile { int32_t index, priority; bool yes; } best;
    int32_t profile, route;             /* the last ones chosen and levelled here */
    int asked, end, routes;             /* our questions' numbers */
};

struct node {
    struct spa_list link;
    struct impl *impl;
    struct pw_impl_node *node;
    struct spa_hook listener;
    enum kind kind;
    uint32_t id;
    struct spa_source *timer;       /* outputs and inputs: suspend */
    struct node *target;            /* streams */
    struct spa_list links;
    uint32_t failures;              /* streams count failed links, devices count failed starts */
    char wanted[256];               /* target.object metadata */
    struct spa_audio_info_raw format;   /* the ports we asked for */
    bool configured, synced, hdmi;
    bool pulse_plays;               /* streams */
};

struct connection {
    struct spa_list link;
    struct node *stream;
    struct pw_impl_link *impl_link;
    struct spa_hook listener;
    bool failed;
};

static void schedule(struct impl *impl)
{
    pw_loop_signal_event(impl->loop, impl->work);
}

static const char *prop(struct node *n, const char *key)
{
    return pw_properties_get(pw_impl_node_get_properties(n->node), key);
}

static bool flag(struct node *n, const char *key)
{
    const char *s = prop(n, key);
    return s && spa_atob(s);
}

/* ---- Cards ---- */

struct route {
    int32_t index, device, available;
    const struct spa_pod *props;
};

struct route_visit {
    void (*each)(struct card *card, const struct route *r, void *data);
    struct card *card;
    void *data;
};

static void route_result(void *data, int seq, int res, uint32_t type, const void *result)
{
    struct route_visit *v = data;
    const struct spa_result_device_params *p = result;
    struct route r = { .device = -1, .available = SPA_PARAM_AVAILABILITY_unknown };
    if (type != SPA_RESULT_TYPE_DEVICE_PARAMS || p->id != SPA_PARAM_Route ||
        spa_pod_parse_object(p->param, SPA_TYPE_OBJECT_ParamRoute, NULL,
                             SPA_PARAM_ROUTE_index, SPA_POD_Int(&r.index),
                             SPA_PARAM_ROUTE_device, SPA_POD_OPT_Int(&r.device),
                             SPA_PARAM_ROUTE_available, SPA_POD_OPT_Id(&r.available),
                             SPA_PARAM_ROUTE_props, SPA_POD_OPT_Pod(&r.props)) < 0 ||
        r.device < 0 || r.device >= BIRD_MAX_DEVICES)
        return;
    v->each(v->card, &r, v->data);
}

/* The active route of each device in the card's profile. */
static void for_each_route(struct card *card,
                           void (*each)(struct card *, const struct route *, void *), void *data)
{
    static const struct spa_device_events events = {
        SPA_VERSION_DEVICE_EVENTS, .result = route_result,
    };
    struct route_visit v = { each, card, data };
    struct spa_hook listener = { 0 };
    spa_device_add_listener(card->acp, &listener, &events, &v);
    spa_device_enum_params(card->acp, 0, SPA_PARAM_Route, 0, UINT32_MAX, NULL);
    spa_hook_remove(&listener);
}

struct routes {
    unsigned n;
    struct { int32_t index, device; uint32_t channels; } item[BIRD_MAX_DEVICES];
};

static bool add_route(struct routes *list, const struct route *r)
{
    float volumes[SPA_AUDIO_MAX_CHANNELS];
    const struct spa_pod_prop *p;
    if (list->n == BIRD_MAX_DEVICES || !r->props ||
        !(p = spa_pod_find_prop(r->props, NULL, SPA_PROP_channelVolumes)))
        return false;
    list->item[list->n].index = r->index;
    list->item[list->n].device = r->device;
    list->item[list->n++].channels =
        spa_pod_copy_array(&p->value, SPA_TYPE_Float, volumes, SPA_AUDIO_MAX_CHANNELS);
    return true;
}

static void collect_route(struct card *card, const struct route *r, void *data)
{
    if (card->route[r->device] != r->index)
        add_route(data, r);
}

static void profile_result(void *data, int seq, int res, uint32_t type, const void *result)
{
    struct best_profile *best = data;
    const struct spa_result_device_params *p = result;
    int32_t index, priority = 0;
    uint32_t available = SPA_PARAM_AVAILABILITY_unknown;
    const char *name = NULL;
    if (type != SPA_RESULT_TYPE_DEVICE_PARAMS || p->id != SPA_PARAM_EnumProfile ||
        spa_pod_parse_object(p->param, SPA_TYPE_OBJECT_ParamProfile, NULL,
                             SPA_PARAM_PROFILE_index, SPA_POD_Int(&index),
                             SPA_PARAM_PROFILE_name, SPA_POD_String(&name),
                             SPA_PARAM_PROFILE_priority, SPA_POD_OPT_Int(&priority),
                             SPA_PARAM_PROFILE_available, SPA_POD_OPT_Id(&available)) < 0 ||
        available == SPA_PARAM_AVAILABILITY_no)
        return;
    bool yes = available == SPA_PARAM_AVAILABILITY_yes;
    if (!bird_better_profile(name, yes, priority, best->index >= 0, best->yes, best->priority))
        return;
    bool off = !strcmp(name, "off");
    *best = (struct best_profile) { index, off ? -1 : priority, yes && !off };
}

static void set_profile(struct spa_device *device, int32_t index)
{
    uint8_t buffer[128];
    struct spa_pod_builder b = SPA_POD_BUILDER_INIT(buffer, sizeof(buffer));
    spa_device_set_param(device, SPA_PARAM_Profile, 0,
        spa_pod_builder_add_object(&b, SPA_TYPE_OBJECT_ParamProfile, SPA_PARAM_Profile,
                                   SPA_PARAM_PROFILE_index, SPA_POD_Int(index)));
}

/* ACP would open a headset whose jack it cannot sense as raw channels.
 * Take the best ordinary profile. A choice made by hand stays until the
 * card itself changes. */
static void choose_profile(struct card *card)
{
    static const struct spa_device_events events = {
        SPA_VERSION_DEVICE_EVENTS, .result = profile_result,
    };
    struct best_profile best = { .index = -1 };
    struct spa_hook listener = { 0 };
    spa_device_add_listener(card->acp, &listener, &events, &best);
    spa_device_enum_params(card->acp, 0, SPA_PARAM_EnumProfile, 0, UINT32_MAX, NULL);
    spa_hook_remove(&listener);
    if (best.index < 0 || best.index == card->profile)
        return;
    card->profile = best.index;
    set_profile(card->acp, best.index);
}

static void set_route_level(struct spa_device *device, int32_t index, int32_t port, uint32_t channels, float level)
{
    uint8_t buffer[1024];
    float volumes[SPA_AUDIO_MAX_CHANNELS];
    struct spa_pod_builder b = SPA_POD_BUILDER_INIT(buffer, sizeof(buffer));
    struct spa_pod_frame f[2];
    for (uint32_t c = 0; c < channels; c++)
        volumes[c] = level;
    spa_pod_builder_push_object(&b, &f[0], SPA_TYPE_OBJECT_ParamRoute, SPA_PARAM_Route);
    spa_pod_builder_add(&b, SPA_PARAM_ROUTE_index, SPA_POD_Int(index),
                        SPA_PARAM_ROUTE_device, SPA_POD_Int(port), 0);
    spa_pod_builder_prop(&b, SPA_PARAM_ROUTE_props, 0);
    spa_pod_builder_push_object(&b, &f[1], SPA_TYPE_OBJECT_Props, SPA_PARAM_Route);
    spa_pod_builder_add(&b, SPA_PROP_mute, SPA_POD_Bool(false),
                        SPA_PROP_channelVolumes,
                        SPA_POD_Array(sizeof(float), SPA_TYPE_Float, channels, volumes), 0);
    spa_pod_builder_pop(&b, &f[1]);
    struct spa_pod *param = spa_pod_builder_pop(&b, &f[0]);
    if (param)
        spa_device_set_param(device, SPA_PARAM_Route, 0, param);
}

/* Every new route starts audible at the current volume, so the jack
 * never changes loudness and no stored mute can silence the device. */
static void level_routes(struct card *card)
{
    struct routes list = { 0 };
    for_each_route(card, collect_route, &list);
    for (unsigned i = 0; i < list.n; i++) {
        card->route[list.item[i].device] = list.item[i].index;
        set_route_level(card->acp, list.item[i].index, list.item[i].device, list.item[i].channels,
                        card->impl->level);
    }
}

static struct node *card_node(struct card *card, int32_t device)
{
    struct pw_global *global = card->device ? pw_impl_device_get_global(card->device) : NULL;
    struct node *n;
    uint32_t id, index;
    if (global)
        spa_list_for_each(n, &card->impl->nodes, link)
            if (spa_atou32(prop(n, PW_KEY_DEVICE_ID), &id, 10) && id == pw_global_get_id(global) &&
                spa_atou32(prop(n, "card.profile.device"), &index, 10) && (int32_t)index == device)
                return n;
    return NULL;
}

/* A node created after its route was set has not seen the software part of
 * the volume. The hardware part and the props are the route's own. */
static void sync_node(struct card *card, const struct route *r, void *data)
{
    struct node *n = card_node(card, r->device);
    if (!n || n->synced || !r->props)
        return;
    n->synced = true;
    pw_impl_node_set_param(n->node, SPA_PARAM_Props, 0, r->props);
}

/* Some cards have no mixer route at all. Their volume is the node's. */
static void level_node(struct node *n)
{
    uint8_t buffer[512];
    float volumes[SPA_AUDIO_MAX_CHANNELS];
    struct spa_pod_builder b = SPA_POD_BUILDER_INIT(buffer, sizeof(buffer));
    int32_t channels = pw_properties_get_int32(pw_impl_node_get_properties(n->node), PW_KEY_AUDIO_CHANNELS, 2);
    if (channels < 1 || channels > (int32_t)SPA_AUDIO_MAX_CHANNELS)
        return;
    for (int32_t i = 0; i < channels; i++)
        volumes[i] = n->impl->level;
    pw_impl_node_set_param(n->node, SPA_PARAM_Props, 0,
        spa_pod_builder_add_object(&b, SPA_TYPE_OBJECT_Props, SPA_PARAM_Props,
            SPA_PROP_channelVolumes, SPA_POD_Array(sizeof(float), SPA_TYPE_Float, channels, volumes)));
}

static void find_unavailable(struct card *card, const struct route *r, void *data)
{
    struct { struct node *node; bool no; } *q = data;
    if (r->available == SPA_PARAM_AVAILABILITY_no && card_node(card, r->device) == q->node)
        q->no = true;
}

static bool node_available(struct impl *impl, struct node *n)
{
    struct { struct node *node; bool no; } q = { n, false };
    struct card *card;
    if (!n->hdmi)
        spa_list_for_each(card, &impl->cards, link)
            for_each_route(card, find_unavailable, &q);
    return bird_output_usable(n->hdmi, impl->tv, q.no);
}

static void acp_info(void *data, const struct spa_device_info *info)
{
    struct card *card = data;
    spa_device_emit_info(&card->hooks, info);
    if (card->device && info->change_mask & SPA_DEVICE_CHANGE_MASK_PARAMS) {
        card->changed = true;
        schedule(card->impl);
    }
}

static void acp_result(void *data, int seq, int res, uint32_t type, const void *result)
{
    struct card *card = data;
    spa_device_emit_result(&card->hooks, seq, res, type, result);
}

static void acp_event(void *data, const struct spa_event *event)
{
    struct card *card = data;
    int32_t device;
    struct spa_pod *props = NULL;
    const struct spa_pod_prop *p;
    float volumes[SPA_AUDIO_MAX_CHANNELS];
    uint32_t n;

    spa_device_emit_event(&card->hooks, event);
    if (SPA_EVENT_TYPE(event) != SPA_TYPE_EVENT_Device ||
        SPA_DEVICE_EVENT_ID(event) != SPA_DEVICE_EVENT_ObjectConfig ||
        spa_pod_parse_object(&event->pod, SPA_TYPE_EVENT_Device, NULL,
                             SPA_EVENT_DEVICE_Object, SPA_POD_Int(&device),
                             SPA_EVENT_DEVICE_Props, SPA_POD_OPT_Pod(&props)) < 0 || !props)
        return;
    struct node *node = card_node(card, device);
    if (node)
        pw_impl_node_set_param(node->node, SPA_PARAM_Props, 0, props);
    /* A level set on a known output is the user's. Follow it to the next
     * route. A capture device has its own gain. */
    if (node && node->kind == SINK && (p = spa_pod_find_prop(props, NULL, SPA_PROP_channelVolumes)) &&
        (n = spa_pod_copy_array(&p->value, SPA_TYPE_Float, volumes, SPA_AUDIO_MAX_CHANNELS))) {
        float level = 0;
        for (uint32_t i = 0; i < n; i++)
            level = SPA_MAX(level, volumes[i]);
        card->impl->level = level;
    }
}

/* Keep WirePlumber's names, descriptions and priorities. bird-gain, the
 * volume script and saved PortMaster settings know them. */
static void name_node(struct card *card, struct pw_properties *p)
{
    const char *stream = pw_properties_get(p, SPA_KEY_API_ALSA_PCM_STREAM);
    const char *profile = pw_properties_get(p, "device.profile.name");
    const char *text = pw_properties_get(p, "device.profile.description");
    const char *nick = pw_properties_get(p, "alsa.name");
    bool capture = stream && spa_streq(stream, "capture");
    char name[256];
    int32_t device = pw_properties_get_int32(p, "alsa.device", 0);

    if (!profile)
        profile = capture ? "capture" : "playback";
    bird_node_name(name, sizeof(name), capture, card->name, profile);
    pw_properties_set(p, PW_KEY_NODE_NAME, name);
    pw_properties_setf(p, PW_KEY_NODE_DESCRIPTION, "%s %s", card->description, text ? text : profile);
    pw_properties_set(p, PW_KEY_NODE_NICK, nick ? nick : card->description);
    pw_properties_set(p, PW_KEY_MEDIA_CLASS, capture ? "Audio/Source" : "Audio/Sink");
    int priority = bird_priority(capture, device, profile);
    if (!capture && (bird_hdmi_name(name) || bird_hdmi_name(pw_properties_get(p, "api.alsa.card.name"))))
        priority = BIRD_HDMI_PRIORITY;
    pw_properties_setf(p, PW_KEY_PRIORITY_DRIVER, "%d", priority);
    pw_properties_setf(p, PW_KEY_PRIORITY_SESSION, "%d", priority);
    pw_properties_set(p, PW_KEY_NODE_PAUSE_ON_IDLE, "false");
    pw_properties_set(p, "node.adapter", SPA_NAME_AUDIO_ADAPT);
    pw_properties_set(p, "adapter.auto-port-config", "{ mode = dsp monitor = true position = preserve }");
}

static void acp_object_info(void *data, uint32_t id, const struct spa_device_object_info *info)
{
    struct card *card = data;
    if (id < BIRD_MAX_DEVICES)
        card->route[id] = -1;
    if (!info || !info->props) {
        spa_device_emit_object_info(&card->hooks, id, info);
        return;
    }
    struct pw_properties *p = pw_properties_new_dict(info->props);
    if (!p)
        return;
    name_node(card, p);
    struct spa_device_object_info named = *info;
    named.props = &p->dict;
    spa_device_emit_object_info(&card->hooks, id, &named);
    pw_properties_free(p);
}

static const struct spa_device_events acp_events = {
    SPA_VERSION_DEVICE_EVENTS,
    .info = acp_info,
    .result = acp_result,
    .event = acp_event,
    .object_info = acp_object_info,
};

static int proxy_add_listener(void *object, struct spa_hook *listener,
                              const struct spa_device_events *events, void *data)
{
    struct card *card = object;
    struct spa_hook_list save;
    struct spa_hook once = { 0 };
    spa_hook_list_isolate(&card->hooks, &save, listener, events, data);
    /* ACP describes itself again to a new listener. */
    if (events->info || events->object_info) {
        spa_device_add_listener(card->acp, &once, &acp_events, card);
        spa_hook_remove(&once);
    }
    spa_hook_list_join(&card->hooks, &save);
    return 0;
}

static int proxy_sync(void *object, int seq)
{
    struct card *card = object;
    return spa_device_sync(card->acp, seq);
}

static int proxy_enum_params(void *object, int seq, uint32_t id, uint32_t start, uint32_t max,
                             const struct spa_pod *filter)
{
    struct card *card = object;
    return spa_device_enum_params(card->acp, seq, id, start, max, filter);
}

static int proxy_set_param(void *object, uint32_t id, uint32_t flags, const struct spa_pod *param)
{
    struct card *card = object;
    return spa_device_set_param(card->acp, id, flags, param);
}

static const struct spa_device_methods proxy_methods = {
    SPA_VERSION_DEVICE_METHODS,
    .add_listener = proxy_add_listener,
    .sync = proxy_sync,
    .enum_params = proxy_enum_params,
    .set_param = proxy_set_param,
};

static void card_destroy(struct card *card)
{
    spa_list_remove(&card->link);
    if (card->device) {
        spa_hook_remove(&card->device_listener);
        pw_impl_device_destroy(card->device);
    }
    if (card->acp)
        spa_hook_remove(&card->acp_listener);
    if (card->handle)
        pw_unload_spa_handle(card->handle);
    free(card);
}

static void device_gone(void *data)
{
    struct card *card = data;
    spa_hook_remove(&card->device_listener);
    card->device = NULL;
}

static const struct pw_impl_device_events device_events = {
    PW_VERSION_IMPL_DEVICE_EVENTS, .destroy = device_gone,
};

static void card_add(struct impl *impl, uint32_t id, const struct spa_device_object_info *info)
{
    struct card *card = calloc(1, sizeof(*card)), *other;
    struct pw_properties *p = pw_properties_new_dict(info->props);
    const char *s;
    char name[sizeof(card->name)];
    void *iface;

    if (!card || !p) {
        free(card);
        pw_properties_free(p);
        return;
    }
    card->impl = impl;
    card->id = id;
    card->profile = -1;
    memset(card->route, 0xff, sizeof(card->route));
    spa_hook_list_init(&card->hooks);
    spa_list_append(&impl->cards, &card->link);

    if (!(s = pw_properties_get(p, PW_KEY_DEVICE_NAME)) &&
        !(s = pw_properties_get(p, SPA_KEY_DEVICE_BUS_ID)) &&
        !(s = pw_properties_get(p, PW_KEY_DEVICE_BUS_PATH)))
        s = "card";
    bird_card_name(name, sizeof(name), s, 1);
    for (int n = 2; n < 100; n++) {
        bool taken = false;
        spa_list_for_each(other, &impl->cards, link)
            taken |= other != card && spa_streq(other->name, name);
        if (!taken)
            break;
        bird_card_name(name, sizeof(name), s, n);
    }
    strcpy(card->name, name);
    if (!(s = pw_properties_get(p, PW_KEY_DEVICE_PRODUCT_NAME)) &&
        !(s = pw_properties_get(p, "api.alsa.card.name")))
        s = "Sound card";
    bird_text(card->description, sizeof(card->description), s);

    pw_properties_set(p, PW_KEY_DEVICE_NAME, card->name);
    pw_properties_set(p, PW_KEY_DEVICE_DESCRIPTION, card->description);
    pw_properties_set(p, PW_KEY_DEVICE_NICK, card->description);
    pw_properties_set(p, "api.alsa.use-acp", "true");
    pw_properties_set(p, "api.acp.auto-profile", "false");
    /* ACP follows the jack itself. */
    pw_properties_set(p, "api.acp.auto-port", "true");
    if (spa_streq(card->name, BIRD_CODEC_CARD))
        pw_properties_update(p, &SPA_DICT_INIT_ARRAY(((struct spa_dict_item[]) {
            SPA_DICT_ITEM_INIT("device.profile-set", BIRD_CODEC_PROFILE),
            /* The profile is complete. Do not search for a UCM one. */
            SPA_DICT_ITEM_INIT("api.alsa.use-ucm", "false") })));

    card->handle = pw_context_load_spa_handle(impl->context, info->factory_name, &p->dict);
    if (!card->handle || spa_handle_get_interface(card->handle, SPA_TYPE_INTERFACE_Device, &iface) < 0) {
        pw_log_warn("%s: no usable profile: %m", card->name);
        goto fail;
    }
    card->acp = iface;
    spa_device_add_listener(card->acp, &card->acp_listener, &acp_events, card);
    choose_profile(card);
    level_routes(card);

    card->proxy.iface = SPA_INTERFACE_INIT(SPA_TYPE_INTERFACE_Device, SPA_VERSION_DEVICE,
                                           &proxy_methods, card);
    card->device = pw_context_create_device(impl->context, p, 0);
    p = NULL;
    if (!card->device)
        goto fail;
    pw_impl_device_add_listener(card->device, &card->device_listener, &device_events, card);
    if (pw_impl_device_set_implementation(card->device, &card->proxy) < 0 ||
        pw_impl_device_register(card->device, NULL) < 0)
        goto fail;
    card->changed = true;
    schedule(impl);
    return;
fail:
    pw_properties_free(p);
    card_destroy(card);
}

static void monitor_object_info(void *data, uint32_t id, const struct spa_device_object_info *info)
{
    struct impl *impl = data;
    struct card *card, *next;
    spa_list_for_each_safe(card, next, &impl->cards, link)
        if (card->id == id) {
            if (info)
                return;
            card_destroy(card);
        }
    if (info && spa_streq(info->type, SPA_TYPE_INTERFACE_Device))
        card_add(impl, id, info);
}

static const struct spa_device_events monitor_events = {
    SPA_VERSION_DEVICE_EVENTS, .object_info = monitor_object_info,
};

/* Listening makes the monitor announce every card at once, and probing one
 * opens its PCM. bird-init's shell started a job that powers the codec up
 * and holds that PCM, then became this daemon, so the job is our child: the
 * probe waits for its end, whatever the result. Clients do not. They play on
 * the Pulse server's dummy output and move when the card appears. */
static void find_cards(struct impl *impl)
{
    void *iface;
    /* Read here, not at start: a volume key can have changed it since. */
    impl->level = bird_level(bird_saved_volume(BIRD_SETTINGS));
    if (spa_handle_get_interface(impl->monitor, SPA_TYPE_INTERFACE_Device, &iface) >= 0)
        spa_device_add_listener((struct spa_device *)iface, &impl->monitor_listener, &monitor_events, impl);
}

static void codec_done(void *data, int fd, uint32_t mask)
{
    struct impl *impl = data;
    waitpid(impl->codec_job, NULL, WNOHANG);
    pw_loop_destroy_source(impl->loop, impl->codec);
    impl->codec = NULL;
    find_cards(impl);
}

static void wait_for_codec(struct impl *impl)
{
    const char *s = getenv("BIRD_CODEC_JOB");
    int32_t pid;
    int fd = s && spa_atoi32(s, &pid, 10) && pid > 1 ? (int)syscall(SYS_pidfd_open, pid, 0) : -1;
    if (fd >= 0) {
        impl->codec_job = pid;
        if ((impl->codec = pw_loop_add_io(impl->loop, fd, SPA_IO_IN, true, codec_done, impl)))
            return;
        close(fd);
    }
    find_cards(impl);
}

/* ---- Bluetooth ---- */

/* A headset connects with its profile off, then plays at full volume.
 * WirePlumber's instance only announces it, so both are set here, by the rules
 * for cards. Answers to
 * other clients' questions pass here too; the numbers tell ours apart. */
static void headset_ask(struct headset *h)
{
    h->best = (struct best_profile) { .index = -1 };
    h->asked = spa_device_enum_params(h->remote, 0, SPA_PARAM_EnumProfile, 0, UINT32_MAX, NULL);
    h->end = spa_device_sync(h->remote, 0);
    h->routes = spa_device_enum_params(h->remote, 0, SPA_PARAM_Route, 0, UINT32_MAX, NULL);
}

static void headset_route(struct card *card, const struct route *r, void *data)
{
    struct headset *h = data;
    struct routes list = { 0 };
    if (r->index == h->route || !add_route(&list, r))
        return;
    h->route = r->index;
    set_route_level(h->remote, r->index, r->device, list.item[0].channels,
                    bird_level(bird_saved_volume(BIRD_SETTINGS)));
}

static void headset_result(void *data, int seq, int res, uint32_t type, const void *result)
{
    struct headset *h = data;
    struct route_visit v = { headset_route, NULL, h };
    if (seq == h->routes)
        route_result(&v, seq, res, type, result);
    else if (seq == h->asked)
        profile_result(&h->best, seq, res, type, result);
    else if (seq == h->end && h->best.index >= 0 && h->best.index != h->profile) {
        h->profile = h->best.index;
        set_profile(h->remote, h->profile);
    }
}

static void headset_info(void *data, const struct pw_device_info *info)
{
    if (info->change_mask & PW_DEVICE_CHANGE_MASK_PARAMS)
        headset_ask(data);
}

static void headset_gone(void *data)
{
    struct headset *h = data;
    spa_hook_remove(&h->remote_listener);
    spa_hook_remove(&h->device_listener);
    spa_list_remove(&h->link);
    free(h);
}

static void headset_add(struct impl *impl, struct pw_impl_device *device)
{
    static const struct pw_impl_device_events events = {
        PW_VERSION_IMPL_DEVICE_EVENTS, .destroy = headset_gone, .info_changed = headset_info,
    };
    static const struct spa_device_events results = {
        SPA_VERSION_DEVICE_EVENTS, .result = headset_result,
    };
    const char *api = pw_properties_get(pw_impl_device_get_properties(device), PW_KEY_DEVICE_API);
    struct spa_device *remote = pw_impl_device_get_implementation(device);
    struct headset *h = api && spa_streq(api, "bluez5") && remote ? calloc(1, sizeof(*h)) : NULL;
    if (!h)
        return;
    h->remote = remote;
    h->profile = h->route = -1;
    spa_list_append(&impl->headsets, &h->link);
    spa_device_add_listener(remote, &h->remote_listener, &results, h);
    pw_impl_device_add_listener(device, &h->device_listener, &events, h);
    headset_ask(h);
}

/* ---- HDMI ---- */

/* The kernel announces a connector change on the drm device. Nothing here
 * runs before the first TV: the watch starts with the HDMI output it brings, and
 * the socket wakes the daemon only for kernel device events. */
static bool tv_attached(struct impl *impl)
{
    char text[32];
    int fd = open(impl->hdmi_status, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text));
    if (fd >= 0)
        close(fd);
    return n > 0 && bird_hdmi_connected(text, (size_t)n);
}

static void tv_check(struct impl *impl)
{
    bool tv = tv_attached(impl);
    if (tv == impl->tv)
        return;
    pw_log_info("TV %s", tv ? "attached" : "unplugged");
    impl->tv = tv;
    impl->tv_arrived |= tv;
    schedule(impl);
}

static void hdmi_event(void *data, int fd, uint32_t mask)
{
    struct impl *impl = data;
    char buffer[4096];
    ssize_t n;
    bool drm = false;
    /* A message from anyone only makes us read the connector again. */
    while ((n = recv(fd, buffer, sizeof(buffer), MSG_DONTWAIT)) > 0)
        drm |= bird_uevent_drm(buffer, (size_t)n);
    /* ENOBUFS: more came than the socket holds, and ours may be among the lost. */
    if (drm || (n < 0 && errno == ENOBUFS))
        tv_check(impl);
}

static void hdmi_watch(struct impl *impl)
{
    struct sockaddr_nl address = { .nl_family = AF_NETLINK, .nl_groups = 1 };
    int fd;
    if (impl->hdmi)
        return;
    /* Listen first, so a plug between the read and the bind is not lost. */
    fd = socket(AF_NETLINK, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, NETLINK_KOBJECT_UEVENT);
    if (fd < 0 || bind(fd, (struct sockaddr *)&address, sizeof(address)) < 0 ||
        !(impl->hdmi = pw_loop_add_io(impl->loop, fd, SPA_IO_IN, true, hdmi_event, impl))) {
        pw_log_warn("no HDMI hotplug events: %m");
        if (fd >= 0)
            close(fd);
    }
    tv_check(impl);
}

/* A TV that arrives takes the current volume before its first sound. */
static void level_tv(struct impl *impl)
{
    struct card *card;
    struct node *n;
    impl->tv_arrived = false;
    spa_list_for_each(card, &impl->cards, link)
        for (int32_t i = 0; i < BIRD_MAX_DEVICES; i++)
            if ((n = card_node(card, i)) && n->hdmi) {
                memset(card->route, 0xff, sizeof(card->route));
                n->synced = false;
                card->changed = true;
            }
}

/* ---- Default output and input ---- */

static struct node *best_node(struct impl *impl, enum kind kind)
{
    struct node *n, *best = NULL;
    int32_t top = 0;
    const char *wanted = impl->wanted[kind];
    spa_list_for_each(n, &impl->nodes, link) {
        int32_t priority = 0;
        const char *name = prop(n, PW_KEY_NODE_NAME), *s;
        if (n->kind != kind || !name || !node_available(impl, n))
            continue;
        if (*wanted && spa_streq(name, wanted))
            return n;
        if ((s = prop(n, PW_KEY_PRIORITY_SESSION)))
            spa_atoi32(s, &priority, 10);
        if (bird_output_better(priority, best != NULL, top)) {
            best = n;
            top = priority;
        }
    }
    return best;
}

static struct node *default_node(struct impl *impl, enum kind kind)
{
    struct node *n = best_node(impl, kind);
    /* As before, an output's monitor stands in for a missing microphone. */
    return n || kind == SINK ? n : best_node(impl, SINK);
}

static void publish_default(struct impl *impl, enum kind kind)
{
    static const char *const keys[] = { "default.audio.sink", "default.audio.source" };
    struct node *n = default_node(impl, kind);
    const char *name = n ? prop(n, PW_KEY_NODE_NAME) : "";
    if (spa_streq(impl->chosen[kind], name))
        return;
    /* Bluetooth headphones are gone: music behind a closed lid pauses (docs/MUSIC.md). */
    if (kind == SINK && !strncmp(impl->chosen[kind], "bluez_output", 12) && strncmp(name, "bluez_output", 12))
    {
        int lost = open(BIRD_MUSIC_LOST, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
        if (lost >= 0)
            close(lost);
        bird_music_tell("unplugged");
    }
    snprintf(impl->chosen[kind], sizeof(impl->chosen[kind]), "%s", name);
    if (*name)
        pw_impl_metadata_set_propertyf(impl->metadata, PW_ID_CORE, keys[kind], "Spa:String:JSON",
                                       "{\"name\":\"%s\"}", name);
    else
        pw_impl_metadata_set_property(impl->metadata, PW_ID_CORE, keys[kind], NULL, NULL);
}

static int metadata_property(void *data, uint32_t subject, const char *key, const char *type,
                             const char *value)
{
    struct impl *impl = data;
    struct node *n;
    int which = !key ? -1 : spa_streq(key, "default.configured.audio.sink") ? SINK :
                spa_streq(key, "default.configured.audio.source") ? SOURCE : -1;
    if (subject == PW_ID_CORE) {
        if (which < 0)
            return 0;
        if (!value || !bird_json_name(value, impl->wanted[which], sizeof(impl->wanted[which])))
            impl->wanted[which][0] = 0;
        schedule(impl);
        return 0;
    }
    if (key && !spa_streq(key, "target.object") && !spa_streq(key, "target.node"))
        return 0;
    spa_list_for_each(n, &impl->nodes, link) {
        if (n->id != subject || (n->kind != PLAYBACK && n->kind != CAPTURE))
            continue;
        /* pactl move-sink-input writes target.node = -1 beside the serial. */
        if (key && spa_streq(key, "target.node") && value && spa_streq(value, "-1"))
            break;
        snprintf(n->wanted, sizeof(n->wanted), "%s", value && !spa_streq(value, "-1") ? value : "");
        n->failures = 0;
        schedule(impl);
        break;
    }
    return 0;
}

static const struct pw_impl_metadata_events metadata_events = {
    PW_VERSION_IMPL_METADATA_EVENTS, .property = metadata_property,
};

/* ---- Streams ---- */

static void drop_links(struct node *stream)
{
    struct connection *c;
    spa_list_consume(c, &stream->links, link)
        pw_impl_link_destroy(c->impl_link);
}

static void link_destroy(void *data)
{
    struct connection *c = data;
    spa_hook_remove(&c->listener);
    spa_list_remove(&c->link);
}

static void link_state(void *data, enum pw_link_state old, enum pw_link_state state, const char *error)
{
    struct connection *c = data;
    if (state != PW_LINK_STATE_ERROR || !c->stream || c->failed)
        return;
    /* Not from inside the link's own callback. */
    pw_log_warn("stream %u: link failed: %s", c->stream->id, error ? error : "unknown");
    c->failed = true;
    schedule(c->stream->impl);
}

static const struct pw_impl_link_events link_events = {
    PW_VERSION_IMPL_LINK_EVENTS, .destroy = link_destroy, .state_changed = link_state,
};

struct ports {
    unsigned n;
    bool monitor;
    struct pw_impl_port *port[MAX_PORTS];
};

static int collect_port(void *data, struct pw_impl_port *port)
{
    struct ports *list = data;
    const struct pw_properties *p = pw_impl_port_get_properties(port);
    const char *s = pw_properties_get(p, PW_KEY_PORT_MONITOR);
    const char *dsp = pw_properties_get(p, PW_KEY_FORMAT_DSP);
    if ((s && spa_atob(s)) == list->monitor && !pw_properties_get_bool(p, PW_KEY_PORT_CONTROL, false) &&
        (!dsp || strstr(dsp, "audio")) && list->n < MAX_PORTS)
        list->port[list->n++] = port;
    return 0;
}

static const char *channel(struct pw_impl_port *port)
{
    const char *s = pw_properties_get(pw_impl_port_get_properties(port), PW_KEY_AUDIO_CHANNEL);
    return s ? s : "";
}

static void connect_ports(struct node *stream, struct pw_impl_port *out, struct pw_impl_port *in)
{
    struct connection *c;
    spa_list_for_each(c, &stream->links, link)
        if (pw_impl_link_get_output(c->impl_link) == out && pw_impl_link_get_input(c->impl_link) == in)
            return;
    struct pw_impl_link *l = pw_context_create_link(stream->impl->context, out, in, NULL, NULL, sizeof(*c));
    if (!l) {
        if (errno != EEXIST)    /* a client linked these ports itself */
            pw_log_warn("stream %u: no link: %m", stream->id);
        return;
    }
    c = pw_impl_link_get_user_data(l);
    c->stream = stream;
    c->impl_link = l;
    spa_list_append(&stream->links, &c->link);
    pw_impl_link_add_listener(l, &c->listener, &link_events, c);
    pw_impl_link_register(l, NULL);
}

/* Ports appear in their own time. Each pass adds what is still missing. */
static void ensure_links(struct node *stream)
{
    struct node *target = stream->target;
    struct ports from = { 0 }, to = { 0 };
    bool capture = stream->kind == CAPTURE;
    struct node *a = capture ? target : stream, *b = capture ? stream : target;
    from.monitor = capture && target->kind == SINK;
    pw_impl_node_for_each_port(a->node, PW_DIRECTION_OUTPUT, collect_port, &from);
    pw_impl_node_for_each_port(b->node, PW_DIRECTION_INPUT, collect_port, &to);
    /* Match the stream's ports against the device by channel. A mono
     * stream that refuses remixing plays on every channel. */
    for (unsigned i = 0; i < from.n; i++)
        for (unsigned j = 0; j < to.n; j++) {
            const char *x = channel(from.port[i]), *y = channel(to.port[j]);
            bool same = spa_streq(x, y);
            bool mono = spa_streq(x, "MONO") || spa_streq(y, "MONO") || from.n == 1 || to.n == 1;
            if (same || mono || (strstr(x, "AUX") && i == j) || (strstr(y, "AUX") && i == j))
                connect_ports(stream, from.port[i], to.port[j]);
        }
}

static int take_config(void *data, int seq, uint32_t id, uint32_t index, uint32_t next, struct spa_pod *param)
{
    struct { uint32_t direction; struct spa_audio_info_raw format; } *q = data;
    uint32_t direction, mode;
    struct spa_pod *format = NULL;
    struct spa_audio_info_raw raw = { 0 };
    if (spa_pod_parse_object(param, SPA_TYPE_OBJECT_ParamPortConfig, NULL,
                             SPA_PARAM_PORT_CONFIG_direction, SPA_POD_Id(&direction),
                             SPA_PARAM_PORT_CONFIG_mode, SPA_POD_Id(&mode),
                             SPA_PARAM_PORT_CONFIG_format, SPA_POD_OPT_Pod(&format)) >= 0 &&
        direction == q->direction && format && mode == SPA_PARAM_PORT_CONFIG_MODE_dsp &&
        spa_format_audio_raw_parse(format, &raw) >= 0)
        q->format = raw;
    return 0;
}

/* The widest plain PCM layout the node offers. */
static int take_format(void *data, int seq, uint32_t id, uint32_t index, uint32_t next, struct spa_pod *param)
{
    struct spa_audio_info_raw *best = data, raw = { 0 };
    uint32_t type, subtype;
    if (spa_format_parse(param, &type, &subtype) < 0 || type != SPA_MEDIA_TYPE_audio ||
        subtype != SPA_MEDIA_SUBTYPE_raw)
        return 0;
    struct spa_pod *copy = spa_pod_copy(param);
    if (!copy)
        return 0;
    spa_pod_object_fixate((struct spa_pod_object *)copy);
    if (spa_format_audio_raw_parse(copy, &raw) >= 0 && raw.channels > best->channels)
        *best = raw;
    free(copy);
    return 0;
}

static bool configure(struct node *n, enum pw_direction direction, struct spa_audio_info_raw *format,
                      bool monitor)
{
    uint8_t buffer[2048];
    struct spa_pod_builder b = SPA_POD_BUILDER_INIT(buffer, sizeof(buffer));
    if (!format->channels || format->channels > SPA_AUDIO_MAX_CHANNELS)
        return false;
    format->format = SPA_AUDIO_FORMAT_F32P;
    if (!format->rate)
        format->rate = 48000;
    if (n->configured && !memcmp(format, &n->format, sizeof(*format)))
        return true;
    struct spa_pod *pod = spa_format_audio_raw_build(&b, SPA_PARAM_Format, format);
    pod = spa_pod_builder_add_object(&b, SPA_TYPE_OBJECT_ParamPortConfig, SPA_PARAM_PortConfig,
        SPA_PARAM_PORT_CONFIG_direction, SPA_POD_Id(direction),
        SPA_PARAM_PORT_CONFIG_mode, SPA_POD_Id(SPA_PARAM_PORT_CONFIG_MODE_dsp),
        SPA_PARAM_PORT_CONFIG_monitor, SPA_POD_Bool(monitor),
        SPA_PARAM_PORT_CONFIG_format, SPA_POD_Pod(pod));
    int res = pw_impl_node_set_param(n->node, SPA_PARAM_PortConfig, 0, pod);
    if (res < 0) {
        pw_log_warn("node %u: ports: %s", n->id, spa_strerror(res));
        return false;
    }
    n->format = *format;
    n->configured = true;
    return true;
}

static bool has_param(struct node *n, uint32_t id)
{
    const struct pw_node_info *info = pw_impl_node_get_info(n->node);
    for (uint32_t i = 0; info && i < info->n_params; i++)
        if (info->params[i].id == id)
            return true;
    return false;
}

/* A converting stream takes the device's layout, so the client remixes
 * once. One that refuses remixing keeps its own. */
static void configure_stream(struct node *stream)
{
    enum pw_direction direction = stream->kind == PLAYBACK ? PW_DIRECTION_OUTPUT : PW_DIRECTION_INPUT;
    if (!has_param(stream, SPA_PARAM_PortConfig))
        return;
    if (flag(stream, PW_KEY_STREAM_DONT_REMIX)) {
        struct spa_audio_info_raw raw = { 0 };
        if (!stream->configured)
            pw_impl_node_for_each_param(stream->node, 0, SPA_PARAM_EnumFormat, 0, UINT32_MAX, NULL,
                                        take_format, &raw);
        configure(stream, direction, stream->configured ? &stream->format : &raw, false);
        return;
    }
    struct { uint32_t direction; struct spa_audio_info_raw format; } q = {
        .direction = stream->target->kind == SINK ? SPA_DIRECTION_INPUT : SPA_DIRECTION_OUTPUT };
    pw_impl_node_for_each_param(stream->target->node, 0, SPA_PARAM_PortConfig, 0, UINT32_MAX, NULL,
                                take_config, &q);
    configure(stream, direction, &q.format, false);
}

/* Nodes from another process, such as a Bluetooth headset, wait for the
 * session to choose their ports. Ours configured themselves. */
static void configure_device(struct node *n)
{
    struct spa_audio_info_raw raw = { 0 };
    enum pw_direction direction = n->kind == SINK ? PW_DIRECTION_INPUT : PW_DIRECTION_OUTPUT;
    if (n->configured || !has_param(n, SPA_PARAM_PortConfig) || pw_impl_node_find_port(n->node, direction, PW_ID_ANY))
        return;
    pw_impl_node_for_each_param(n->node, 0, SPA_PARAM_EnumFormat, 0, UINT32_MAX, NULL, take_format, &raw);
    configure(n, direction, &raw, n->kind == SINK);
}

static struct node *named_target(struct node *stream, const char *want)
{
    struct node *n;
    if (!want || !*want || spa_streq(want, "-1"))
        return NULL;
    spa_list_for_each(n, &stream->impl->nodes, link) {
        const char *name = prop(n, PW_KEY_NODE_NAME), *serial = prop(n, PW_KEY_OBJECT_SERIAL);
        if (n->kind != SINK && (n->kind != SOURCE || stream->kind == PLAYBACK))
            continue;
        if ((name && spa_streq(name, want)) || (serial && spa_streq(serial, want)))
            return n;
    }
    return NULL;
}

static struct node *choose_target(struct node *stream)
{
    struct node *n = NULL;
    if (stream->wanted[0] && !flag(stream, "node.dont-move"))
        n = named_target(stream, stream->wanted);
    if (!n)
        n = named_target(stream, prop(stream, PW_KEY_TARGET_OBJECT));
    if (n || (prop(stream, PW_KEY_TARGET_OBJECT) && flag(stream, "node.dont-fallback")))
        return n;
    return default_node(stream->impl,
                        stream->kind == PLAYBACK || flag(stream, PW_KEY_STREAM_CAPTURE_SINK) ? SINK : SOURCE);
}

static void place_stream(struct node *stream)
{
    struct connection *c;
    bool failed = false;
    if (!flag(stream, PW_KEY_NODE_AUTOCONNECT))
        return;
    spa_list_for_each(c, &stream->links, link)
        failed |= c->failed;
    if (failed) {
        drop_links(stream);
        stream->failures++;
    }
    struct node *target = choose_target(stream);
    /* A stream that must stay put keeps its first output and its retry count. */
    if (target != stream->target && stream->target && !stream->wanted[0] &&
        flag(stream, PW_KEY_NODE_DONT_RECONNECT))
        target = stream->target;
    /* Given up on this output, not on the next one. */
    if (target == stream->target && stream->failures > LINK_RETRIES)
        return;
    if (target != stream->target) {
        drop_links(stream);
        stream->target = target;
        stream->failures = 0;
        if (target)
            target->failures = 0;
    }
    if (!target)
        return;
    configure_stream(stream);
    ensure_links(stream);
}

/* ---- One pass ---- */

static void run(void *data, uint64_t count)
{
    struct impl *impl = data;
    struct card *card;
    struct node *n;
    if (impl->tv_arrived)
        level_tv(impl);
    spa_list_for_each(card, &impl->cards, link)
        if (card->changed) {
            card->changed = false;
            choose_profile(card);
            level_routes(card);
            for_each_route(card, sync_node, NULL);
            for (int32_t i = 0; i < BIRD_MAX_DEVICES; i++)
                if ((n = card_node(card, i)) && !n->synced) {
                    n->synced = true;
                    if (n->kind == SINK)
                        level_node(n);
                }
        }
    spa_list_for_each(n, &impl->nodes, link)
        if (n->kind == SINK || n->kind == SOURCE)
            configure_device(n);
    publish_default(impl, SINK);
    publish_default(impl, SOURCE);
    spa_list_for_each(n, &impl->nodes, link)
        if (n->kind == PLAYBACK || n->kind == CAPTURE)
            place_stream(n);
}

/* ---- Nodes ---- */

/* The Pulse server asks a program for its next piece of sound on this
 * thread, and takes it here. At normal priority that waits behind the threads
 * of a busy game, a piece of 3 ms is missed and the sound breaks. Only while
 * such a stream plays: finding the sound cards at the start is long work. */
static void stay_ahead(struct impl *impl)
{
    struct node *n;
    bool ahead = false;
    spa_list_for_each(n, &impl->nodes, link)
        ahead |= n->pulse_plays;
    if (ahead == impl->ahead)
        return;
    impl->ahead = ahead;
    /* The nice level from bird.conf stays and counts again afterwards. */
    if (sched_setscheduler(0, ahead ? SCHED_RR | SCHED_RESET_ON_FORK : SCHED_OTHER,
                           &(struct sched_param){ .sched_priority = ahead ? PULSE_PRIORITY : 0 }) < 0)
        pw_log_warn("priority: %m");
}

static void node_destroy(void *data)
{
    struct node *n = data, *s;
    struct connection *c;
    struct impl *impl = n->impl;
    spa_hook_remove(&n->listener);
    spa_list_remove(&n->link);
    spa_list_for_each(s, &impl->nodes, link)
        if (s->target == n)
            s->target = NULL;
    /* The ports take the links down next. */
    spa_list_consume(c, &n->links, link) {
        spa_list_remove(&c->link);
        spa_list_init(&c->link);
        c->stream = NULL;
    }
    if (n->timer)
        pw_loop_destroy_source(impl->loop, n->timer);
    free(n);
    stay_ahead(impl);
    schedule(impl);
}

/* The small player can still hold the codec when the menu plays its first click.
 * After a failed start, closing the device alone leaves existing streams silent.
 * Reconnect the streams still waiting for this device. */
static void suspend(void *data, uint64_t expirations)
{
    struct node *n = data, *s;
    const struct pw_node_info *info = pw_impl_node_get_info(n->node);
    bool failed = info->state == PW_NODE_STATE_ERROR;
    if (!failed && info->state != PW_NODE_STATE_IDLE)
        return;
    pw_impl_node_send_command(n->node, &SPA_NODE_COMMAND_INIT(SPA_NODE_COMMAND_Suspend));
    if (!failed || n->failures > BIRD_START_RETRIES)
        return;
    bool retry = false;
    spa_list_for_each(s, &n->impl->nodes, link)
        if (s->target == n && !spa_list_is_empty(&s->links)) {
            drop_links(s);
            retry = true;
        }
    if (retry)
        schedule(n->impl);
}

static void node_state(void *data, enum pw_node_state old, enum pw_node_state state, const char *error)
{
    struct node *n = data;
    struct timespec after = { 0 };
    if (n->kind == PLAYBACK) {
        const char *api = prop(n, PW_KEY_CLIENT_API);
        n->pulse_plays = state == PW_NODE_STATE_RUNNING && api && !strcmp(api, "pipewire-pulse");
        stay_ahead(n->impl);
    }
    if (!n->timer)
        return;
    if (state == PW_NODE_STATE_IDLE)
        after.tv_sec = SUSPEND_SECONDS;
    if (state == PW_NODE_STATE_RUNNING)
        n->failures = 0;
    if (state == PW_NODE_STATE_ERROR) {
        uint32_t ms = bird_retry_ms(&n->failures);
        after = (struct timespec) { ms ? ms / 1000 : SUSPEND_SECONDS, ms % 1000 * 1000000L };
    }
    pw_loop_update_timer(n->impl->loop, n->timer, &after, NULL, false);
}

static void node_port(void *data, struct pw_impl_port *port)
{
    struct node *n = data;
    schedule(n->impl);
}

static void node_info(void *data, const struct pw_node_info *info)
{
    struct node *n = data;
    if (info->change_mask & (PW_NODE_CHANGE_MASK_PROPS | PW_NODE_CHANGE_MASK_PARAMS))
        schedule(n->impl);
}

static const struct pw_impl_node_events node_events = {
    PW_VERSION_IMPL_NODE_EVENTS,
    .destroy = node_destroy,
    .port_added = node_port,
    .port_removed = node_port,
    .info_changed = node_info,
    .state_changed = node_state,
};

static void global_added(void *data, struct pw_global *global)
{
    struct impl *impl = data;
    if (pw_global_is_type(global, PW_TYPE_INTERFACE_Device))
        headset_add(impl, pw_global_get_object(global));
    if (!pw_global_is_type(global, PW_TYPE_INTERFACE_Node))
        return;
    struct pw_impl_node *object = pw_global_get_object(global);
    int kind = bird_kind(pw_properties_get(pw_impl_node_get_properties(object), PW_KEY_MEDIA_CLASS));
    struct node *n = kind < 0 ? NULL : calloc(1, sizeof(*n));
    if (!n)
        return;
    n->impl = impl;
    n->node = object;
    n->kind = kind;
    n->id = pw_global_get_id(global);
    spa_list_init(&n->links);
    spa_list_append(&impl->nodes, &n->link);
    pw_impl_node_add_listener(object, &n->listener, &node_events, n);
    if (kind == SINK || kind == SOURCE) {
        struct card *card;
        const struct pw_properties *p = pw_impl_node_get_properties(object);
        n->hdmi = kind == SINK && (bird_hdmi_name(pw_properties_get(p, PW_KEY_NODE_NAME)) ||
                                   bird_hdmi_name(pw_properties_get(p, "api.alsa.card.name")));
        if (n->hdmi)
            hdmi_watch(impl);
        n->timer = pw_loop_add_timer(impl->loop, suspend, n);
        node_state(n, PW_NODE_STATE_CREATING, pw_impl_node_get_info(object)->state, NULL);
        spa_list_for_each(card, &impl->cards, link)
            card->changed = true;
    }
    schedule(impl);
}

static const struct pw_context_events context_events = {
    PW_VERSION_CONTEXT_EVENTS, .global_added = global_added,
};

/* ---- Module ---- */

static void module_destroy(void *data)
{
    struct impl *impl = data;
    struct card *card;
    struct node *n;
    if (impl->context_listener.link.next)
        spa_hook_remove(&impl->context_listener);
    spa_hook_remove(&impl->module_listener);
    if (impl->monitor) {
        if (impl->monitor_listener.link.next)
            spa_hook_remove(&impl->monitor_listener);
        pw_unload_spa_handle(impl->monitor);
    }
    spa_list_consume(card, &impl->cards, link)
        card_destroy(card);
    struct headset *h;
    spa_list_consume(h, &impl->headsets, link)
        headset_gone(h);
    spa_list_consume(n, &impl->nodes, link) {
        drop_links(n);
        node_destroy(n);
    }
    if (impl->metadata) {
        spa_hook_remove(&impl->metadata_listener);
        pw_impl_metadata_destroy(impl->metadata);
    }
    if (impl->work)
        pw_loop_destroy_source(impl->loop, impl->work);
    if (impl->hdmi)
        pw_loop_destroy_source(impl->loop, impl->hdmi);
    if (impl->codec)
        pw_loop_destroy_source(impl->loop, impl->codec);
    free(impl);
}

static const struct pw_impl_module_events module_events = {
    PW_VERSION_IMPL_MODULE_EVENTS, .destroy = module_destroy,
};

SPA_EXPORT
int pipewire__module_init(struct pw_impl_module *module, const char *args)
{
    struct impl *impl = calloc(1, sizeof(*impl));
    void *iface;
    int res;

    PW_LOG_TOPIC_INIT(topic);
    if (!impl)
        return -errno;
    impl->module = module;
    impl->context = pw_impl_module_get_context(module);
    impl->loop = pw_context_get_main_loop(impl->context);
    spa_list_init(&impl->cards);
    spa_list_init(&impl->headsets);
    spa_list_init(&impl->nodes);
    /* The audio guest points this at a file it writes. */
    struct pw_properties *options = args ? pw_properties_new_string(args) : NULL;
    const char *status = options ? pw_properties_get(options, "bird.hdmi-status") : NULL;
    snprintf(impl->hdmi_status, sizeof(impl->hdmi_status), "%s", status ? status : BIRD_HDMI_STATUS);
    pw_properties_free(options);
    pw_impl_module_add_listener(module, &impl->module_listener, &module_events, impl);

    impl->work = pw_loop_add_event(impl->loop, run, impl);
    impl->metadata = pw_context_create_metadata(impl->context, "default", NULL, 0);
    if (!impl->work || !impl->metadata)
        goto fail;
    pw_impl_metadata_add_listener(impl->metadata, &impl->metadata_listener, &metadata_events, impl);
    if (pw_impl_metadata_register(impl->metadata, NULL) < 0)
        goto fail;
    pw_context_add_listener(impl->context, &impl->context_listener, &context_events, impl);

    impl->monitor = pw_context_load_spa_handle(impl->context, SPA_NAME_API_ALSA_ENUM_UDEV,
        &SPA_DICT_INIT_ARRAY(((struct spa_dict_item[]) { SPA_DICT_ITEM_INIT("alsa.use-acp", "true") })));
    if (!impl->monitor ||
        spa_handle_get_interface(impl->monitor, SPA_TYPE_INTERFACE_Device, &iface) < 0)
        goto fail;
    wait_for_codec(impl);
    return 0;
fail:
    res = errno ? -errno : -EIO;
    pw_log_error("cannot start: %s", spa_strerror(res));
    module_destroy(impl);
    return res;
}
