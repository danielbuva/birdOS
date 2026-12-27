# Time a handheld from a phone film

Use the original 240 fps file. Keep the phone and handheld still, lock exposure
and focus, and include the button, light and screen in the shot. Start recording
while the button is up and the light is off. Leave a few frames between actions.
A visible press tells you when the button looks down. The film cannot show
exactly when the contacts inside closed.

[film.py](film.py) needs Python 3, NumPy, Pillow, ffmpeg and ffprobe.
Start at the repository root. Replace `/path/to/films` with the directory
containing your take.

```sh
bench="$PWD/tools/bench"
cd /path/to/films
python3 "$bench/film.py" sheet take.mov --from 0 --to 5 --step 0.1 -o overview.jpg
cp "$bench/specs/handheld.json" take.json
# Set the rectangles, references and times in take.json for this shot.
python3 "$bench/film.py" read take.mov take.json -o times.json --sheet check.png
```

Without `-o`, `read` prints JSON. The sheet defaults to `times.frames.png` beside
`times.json`, or `take.frames.png` in the current directory for stdout.
`sheet` also accepts `--rect x,y,width,height` to inspect a small area.
For an export slowed uniformly from 240 to 60 fps, add `--slow 4` to each
command. A spec can also set `"slow": 4`. The command line takes precedence.
Use the original if an editor changed speed partway through.

## Set up one take

The [example](specs/handheld.json) fits the 320 × 240 film made by the
[host test](../../kernel/rocknix/tests/test-film-times.py). In your own copy,
give each event a name and a rectangle `[x, y, width, height]` in upright pixels
from the top left. A missing rectangle means the full frame. Set `anchor` to a
fixed detail on the case away from hands, reflections and the screen. Leave it
out only when you can check camera movement yourself.

| Event | What to watch |
| --- | --- |
| `button_press` | Match a clear view of the depressed button. Keep the moving finger outside the crop if possible. |
| `power_light_on` | Put a small rectangle around the light. It should cover more than 2% of the crop when on. |
| `first_picture` | Watch inside the screen for light and dark detail. A flat backlight does not count. |
| `menu_visible` | Match a distinctive part of the complete menu. End the window before leaving it. |
| `menu_moves` | Include both the old and new rows of the highlight. Start on a settled menu and end before launch. |
| `game_visible` | Match a detail of the game's first picture. Exclude the loading screen. |
| `back_at_menu` | Match the menu again after the game. Use a separate reference if the returned menu looks different. |
| `light_off` | Watch the same light go dark. The screen can go dark earlier. |

All times are seconds on the film's presentation clock divided by `slow`.
A window includes `from` and excludes `to`. Instead of `from`, use `after`
to start on a preceding event. Instead of `to`, use `within` for a duration
(default 10 seconds). Start with the signal absent. The reader marks the first
frame of a single sustained match. `hold` defaults to three consecutive frames.

| `kind` | Test and default `level` |
| --- | --- |
| `match` | Brightness pattern correlation of at least 0.90 with `ref_frame` (zero-based) or the first frame at or after `ref` seconds. Pick a reference with detail. |
| `change` | Mean absolute brightness difference of at least 8 from the first frame of this window. |
| `move` | Like `change`, subtracting the absolute change in mean brightness. Parts must get lighter and others darker. A uniform exposure change scores zero. |
| `picture` | Brightness standard deviation of at least 18. |
| `lit`, `dark` | Mean brightness at least 45 or at most 30, respectively. |
| `light_on`, `light_off` | The 98th percentile of the brightest channel per pixel reaches 100 or falls to 45. A light can change color while staying on. |
| `red`, `green` | At the 98th percentile, the channel exceeds both other channels by at least 25 or 20, respectively. |
| `click` | One sharp sound in a quiet window. Inspect possible sounds with `film.py clicks take.mov`. Game audio can sound like a button. |

With the stand, the handheld and the framing unchanged, one spec can serve every film. Copy the
rectangles. Add `"ref_film": "menu.mov"` to a `match` event to take its `ref_frame` or `ref` from that
film (a path beside the spec), if the take has no settled view of its own. Where every take has the same
presses in the same order, give each `click` event `"nth": 3, "of": 8` instead of its own window: the third
click of exactly eight. Any other count is left for review. Game sounds count too, so look at the sheet.

You can repeat the same kind under different names for launch, return or
power presses. For an explicit mark by hand, use `{"name": "press", "frame": 123}`
or `"at"` in seconds for the first frame at or after that time. Use `frame` or
`ref_frame` when copying a number from a sheet. Its displayed seconds are rounded.

## Read and check the result

Each accepted row shows the whole frame, then the crop before, at and after
the marked frame. Check the outline, the transition and the event name.
The first frame is **0**. The integer `pts` multiplied by the file's
`time_base` gives presentation seconds. `s` is that time divided by `slow`.
The reader keeps a nonzero start and never divides the frame number by 240.

The observed edge lies between `previous_s` and `s`. Both `uncertainty_ms` and
`frame_gap_ms` give the full width of this interval. For example, a gap of
three intervals at 240 fps gives 12.5 ms. A `click` also gives the sound onset
as `click_s` and marks the first video frame at or after it. The gap describes
video sampling only. It excludes sound travel, camera exposure, display scan
and any difference between a visible press and electrical contact.

For each measure, `ms` is the difference between marked frames. `min_ms` and
`max_ms` use the outer limits of both intervals. `uncertainty_ms` is the full
width of that range. Use distinct start and end frames.

**Check `status` before using any number.** A missing, brief, already present
or repeated signal, an unusable reference, a shifted anchor or missing frame
timestamps can require review. Such rows have `status: "review"`, a reason
and null results. Candidate frame numbers are clues for inspection. The sheet
shows up to four. Narrow the window, choose a clearer reference or leave the
result unresolved. Independent windows still run.

With a `run` object in the spec, `--log runs.jsonl` appends only confirmed
[measures](RESULTS.md). A measure that depends on a review row stays out of
the log.

From the repository root, run `./run-host-tests.sh film-times cfw-bench` to
check the reader and chart with generated films. To keep a working example,
run `python3 kernel/rocknix/tests/test-film-times.py --example /tmp/film-demo`.
This creates a new directory with the take, JSON and contact sheet.
