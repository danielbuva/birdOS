/* Link only into the disposable guest probe. Use the real Pulse server,
 * callbacks and readback. Replace only the attempted gain write. */
#include <pulse/pulseaudio.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

pa_operation *__wrap_pa_context_set_sink_volume_by_index(pa_context *c, uint32_t index,
    const pa_cvolume *volume, pa_context_success_cb_t callback, void *data)
{
    const char *fault = getenv("BIRD_GAIN_FAULT");
    if (!fault || volume->channels != 2)
        abort();
    puts(fault);
    if (!strcmp(fault, "failed"))
        return NULL;
    if (!strcmp(fault, "ignored"))
        return pa_context_set_sink_mute_by_index(c, index, 1, callback, data);
    if (!strcmp(fault, "switched"))
        return pa_context_set_default_sink(c, "bird_check_a", callback, data);
    abort();
}
