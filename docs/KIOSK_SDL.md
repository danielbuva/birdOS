# SDL2 under bird-kiosk (task 29)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Verified source, proposals only.** The Buildroot 2025.02.20 lock and its
SDL2 package hash resolve SDL2 2.30.12. The source archive was checked
against that hash. [birdOS enables PulseAudio and Wayland][build]; its
[SDL Wayland patch][patch] guards window teardown, not frame pacing.
These are the settings of the native birdOS kiosk path at 3fca818, not
measured per-port settings or an on-device latency result.

## Which settings reach the game?

- The [native game environment][game-env] selects `SDL_VIDEODRIVER=wayland`,
  `SDL_AUDIODRIVER=pulseaudio`, `WAYLAND_DISPLAY=wayland-1`,
  `XDG_RUNTIME_DIR=/var/run/0-runtime-dir`, and the SDL controller DB.
  The [child builds its own environment][launch], with PortMaster Python
  overrides but no SDL swap, renderer-vsync or audio-spec override. Port
  launchers and bundled libraries may still choose differently. Verify the
  loaded SDL and driver, the renderer/API, and the opened audio spec
  before applying these conclusions. SDL's PulseAudio client talks to
  [birdOS's pipewire-pulse service][pulse], not a separate PulseAudio daemon.
- [The compositor has a separate environment][kiosk-env]: DRM card1,
  DRM/libinput, permission to start with no input devices, XKB path,
  `DRIRC_CONFIGDIR=/dev/null`, and the listen FD. Its
  [output initialization][output] picks the preferred mode of the named
  internal panel. Its [frame handler][frame] sends frame-done with a
  monotonic timestamp when a flip ends, and since 2026-12-22 commits the
  scene just before the next refresh ([frame latency](FRAME_LATENCY.md)).
  The callback comes before that commit, so it is no proof that the frame
  reached scanout. Keep EGL submit, callback, KMS presentation and
  panel light distinct in any latency trace.

## Video: choose the applicable path

| Path | What the pinned source does |
| --- | --- |
| SDL renderer | [SDL_CreateRenderer][render] honors an explicit `SDL_RENDER_VSYNC` hint; otherwise it uses the app's flags. [GLES2][gles2] sets swap interval 1 when present-vsync is requested and 0 otherwise. SDL may use a [software timer fallback][simulate] when the renderer can't supply the requested pacing. A direct EGL/GL app is not controlled by the renderer hint. |
| SDL Wayland EGL | [The EGL default is zero][egl]. [The Wayland setter and swap path][swap] clamp SDL's requested interval to −1…1 but set EGL itself to 0. SDL waits for its own callback for either nonzero interval. The timeout is integer `3000 / refresh_rate` ms, or 50 ms if the rate is unknown. A hidden window skips the swap. Interval 0 bypasses SDL's callback wait, not all EGL, compositor or hardware scheduling. |
| Front/back order | [Window creation][window] reads `SDL_VIDEO_DOUBLE_BUFFER`, false if unset. In the [default order][swap], wait first, then submit; with the hint enabled, submit first and then wait if the interval is nonzero. This is a change in where SDL waits, not proof that the EGL driver allocates exactly two buffers. A [Wayland callback][callback] marks ready and rearms itself on a dedicated GL queue. The separate surface-damage callback doesn't unstall the GL swap. |

## Audio: request, server and actual output differ

[SDL's AudioSpec defaults][spec] fill only zero-valued fields:
`SDL_AUDIO_FREQUENCY` otherwise defaults to 22,050 Hz,
`SDL_AUDIO_FORMAT` to signed 16-bit (`AUDIO_S16`),
`SDL_AUDIO_CHANNELS` to stereo and `SDL_AUDIO_SAMPLES` to the next
power of two at or above `(freq / 1000) * 46` (integer division).
This is **1,024 frames / 46.4 ms** at 22,050 Hz, **2,048 / 46.4 ms**
at 44.1 kHz, and **4,096 / 85.3 ms** at 48 kHz, before negotiation.
Those durations are one SDL buffer, not measured output delay. Setting
an environment value does not change an app's nonzero request.
[OpenAudioDevice][negotiate] can round samples for a backend that
requires a power of two or preserve the app-facing contract through
a conversion stream.

[SDL PulseAudio][pa] uses an output mix buffer of one spec buffer;
`fragsize=spec.size`, playback `tlength=mixlen`, and
`prebuf`, `maxlength` and `minreq` set to −1 (server choice), with
`PA_STREAM_ADJUST_LATENCY`. This is a request to the server; it does
not fix PipeWire's graph quantum or ALSA's device buffer. Read the
requested and obtained SDL specs, negotiated Pulse stream latency, and
actual sink/graph during a trial. A silent change to the client value
or a lower requested buffer is not proof of a shorter acoustic path.

## Proposals and what would reject them

Use a disposable shared kiosk profile, one knob at a time, same content and
input replay, same panel mode/governor, cold and warm launches, and a busy
save/audio case. Keep the current default until a matched device trial.

| Trial | Evidence needed; reject if… |
| --- | --- |
| Try `SDL_VIDEO_DOUBLE_BUFFER=1` on the Wayland EGL path with nonzero interval | Log input, submit, callback and actual presentation, then compare p95/p99 input-to-light and missed/duplicated frames. Reject without a latency win, if p99 pacing or dropped frames worsen, or if hide/resume/lid or return hangs. Carry a software-renderer negative control. |
| Keep renderer vsync app-owned; A/B `SDL_RENDER_VSYNC=0/1` only to isolate pacing | Include an SDL renderer, direct GL client and a title that paces itself. Reject global use if it double-paces, changes game speed, causes cadence/tear regressions, spins at interval 0 or delays input. Do not replace vsync by relabeling callbacks or sending frame-done early. |
| `SDL_AUDIO_SAMPLES=1024` for games requesting zero samples ([guest](AUDIO_SESSION.md#press-to-sound): press to sound 147 to 46 ms, no gaps) | Compare obtained 48 kHz buffers (for example 4,096 → 1,024 if accepted) and input-to-PCM/output tails. Test ordinary playback, speaker/headphone switch, lid and underruns during save work. Reject if the change is swallowed, regresses audio/dropouts or A/V sync, increases wake work without latency gain, or changes explicit client requests. Don't change the global PipeWire sink policy on this evidence. |

No shared environment/build option is switched here. Port binaries selecting
their own audio/video backend, RetroArch direct KMS, and client/API differences
keep their existing behavior.

[build]: ../tools/system/buildroot.patch#L32-L47
[patch]: ../tools/system/sdl2-wayland.patch
[game-env]: ../tools/system/bird-run.h#L62-L78
[launch]: ../tools/system/bird-run.h#L809-L846
[pulse]: ../tools/system/bird-init.h#L147-L149
[kiosk-env]: ../tools/system/bird-run.h#L577-L605
[output]: ../kernel/rocknix/stock-root/bird-kiosk.c#L210-L241
[frame]: ../kernel/rocknix/stock-root/bird-kiosk.c#L184-L237
[render]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/render/SDL_render.c#L977-L984
[gles2]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/render/opengles2/SDL_render_gles2.c#L2123-L2130
[simulate]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/render/SDL_render.c#L4228-L4276
[egl]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/video/SDL_egl.c#L1044-L1049
[swap]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/video/wayland/SDL_waylandopengles.c#L74-L188
[window]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/video/wayland/SDL_waylandwindow.c#L1980-L2022
[callback]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/video/wayland/SDL_waylandwindow.c#L438-L476
[spec]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/audio/SDL_audio.c#L1232-L1298
[negotiate]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/audio/SDL_audio.c#L1427-L1474
[pa]: https://github.com/libsdl-org/SDL/blob/release-2.30.12/src/audio/pulseaudio/SDL_pulseaudio.c#L647-L669
