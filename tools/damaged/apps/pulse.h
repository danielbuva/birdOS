/* SPDX-License-Identifier: GPL-2.0-or-later
 * Stands in for <pulse/pulseaudio.h>: enough to compile tools/system/bird-gain.c. No sound
 * service answers. */
#include <stdint.h>
typedef struct pa_mainloop pa_mainloop;
typedef struct pa_mainloop_api pa_mainloop_api;
typedef struct pa_context pa_context;
typedef struct pa_operation pa_operation;
typedef struct pa_proplist pa_proplist;
typedef struct { uint8_t channels; uint32_t values[32]; } pa_cvolume;
typedef struct { const char *name; } pa_sink_port_info;
typedef struct { const char *name; uint32_t index; pa_cvolume volume; int mute; pa_sink_port_info *active_port; } pa_sink_info;
typedef struct { uint32_t index; pa_proplist *proplist; } pa_client_info;
typedef struct { uint32_t index, client; pa_proplist *proplist; } pa_sink_input_info;
#define PA_INVALID_INDEX ((uint32_t)-1)
#define PA_VOLUME_NORM 0x10000u
#define PA_PROP_APPLICATION_PROCESS_ID "application.process.id"
#define pa_cvolume_valid(v) ((v)->channels > 0)
#define pa_cvolume_set(v, n, level) ((void)(v), (void)(n), (void)(level))
#define PA_CONTEXT_IS_GOOD(state) (state)
enum { PA_OPERATION_RUNNING, PA_OPERATION_DONE, PA_CONTEXT_READY = 1, PA_CONTEXT_NOAUTOSPAWN };
#define pa_operation_get_state(op) PA_OPERATION_DONE
#define pa_operation_unref(op) ((void)(op))
#define pa_operation_cancel(op) ((void)(op))
#define pa_context_get_state(c) 0
#define pa_mainloop_iterate(l, block, result) (-1)
#define pa_mainloop_new() ((pa_mainloop *)0)
#define pa_mainloop_get_api(l) ((pa_mainloop_api *)0)
#define pa_context_new(api, name) ((pa_context *)0)
#define pa_context_connect(...) (-1)
#define pa_proplist_gets(p, key) ((const char *)0)
#define NO_ANSWER(...) ((pa_operation *)0)
#define pa_context_get_sink_info_by_name(c, name, with, data) ((void)(with), NO_ANSWER())
#define pa_context_get_sink_info_by_index(c, index, with, data) ((void)(with), NO_ANSWER())
#define pa_context_set_sink_volume_by_index(c, index, v, with, data) ((void)(with), NO_ANSWER())
#define pa_context_set_sink_mute_by_index(c, index, mute, with, data) ((void)(with), NO_ANSWER())
#define pa_context_set_sink_input_mute(c, index, mute, with, data) ((void)(with), NO_ANSWER())
#define pa_context_get_client_info_list(c, with, data) ((void)(with), NO_ANSWER())
#define pa_context_get_sink_input_info_list(c, with, data) ((void)(with), NO_ANSWER())
#define pa_context_suspend_sink_by_index(c, index, on, with, data) ((void)(with), NO_ANSWER())
