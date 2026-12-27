# Results file: one JSON per system

The [film reader](FILM.md), the kit, the graphs and the write-up meet in this file. One file per system run,
`results/<name>.json`, kept outside the repository until published. Example with made-up numbers:
[results-example.json](results-example.json). `"format": 1`; fields are only added, never renamed.

## The file

| Field | |
| --- | --- |
| `format` | 1 |
| `sample` | `true` when the numbers are made up; left out for real ones |
| `system`, `version` | names. Graphs print the version only to tell two of one system apart |
| `image`, `sha256` | the file written to the card |
| `unit` | which handheld. Graphs never mix two |
| `date`, `settings` | the day; what was set (volume, brightness, Wi-Fi) |
| `rows` | list of measures |

A row plus the file's `system`, `version` and `unit` is one line of the run log [chart.py](chart.py) reads.

| Row field | |
| --- | --- |
| `metric`, `value`, `of` | name below, number, `ms`, `%`, `MB`, `/s`, `kHz` |
| `source` | `film` (seen), `log` (the system's own marks), `shell` (read from outside) |
| `uncertainty_ms` | For a film measure, the full range allowed by the two frame gaps |
| `take` | 1, 2, ... one row per take; readers use the median and show lowest and highest |
| `method` | film file or command |
| `console`, `emulator`, `game` | for game measures, else left out |

A measure that wasn't taken has no row. Never write 0 or a guess for it.

## Metric names

- From the press of the power button, film: `start_light`, `start_first_picture`, `start_logo`, `start` (menu
  complete), `start_usable` (menu answers). `hold` is the power chip's hold time.
- From a press, film: `game_first`, `game_again`, `start_game` (power press to the last game's picture), `back`, `off`, `press` (button to changed picture).
- The system's own marks, from the chip's clock, log: `start.stage.first_stage`, `.uboot`, `.kernel_read`,
  `.initramfs`, `.dtb_early`, `.before_linux`, `.linux`, `.menu` (each the stage's own length).
- At the menu, shell: `mem_in_use`, and `mem_processes` (what the processes hold, PSS; shown beside it). On the computer: `image_size`, `storage_used`.
- What the memory in use is made of: see [Memory in parts](#memory-in-parts).
- Per console and emulator: `emu_cpu_ms_per_picture`, `sound_cpu_ms_per_s`, `display_cpu_ms_per_s`,
  `emu_speed` (%), `emu_pictures` (/s), `emu_mem`, `cpu_khz_mean`.

[results.py](results.py) makes a system's file and adds to it: film readings (`film.py read -o`), `kit.sh mem`
and `kit.sh cpu` outputs, and single numbers from logs.

## Memory in parts

`kit.sh mem` only reads, so it works on any system that gives a shell. It keeps all of `/proc/meminfo` and every
process's memory; results.py makes the parts the same way for every system. They add up to `mem_in_use`.

| Metric | What it is |
| --- | --- |
| `mem_part_reserve` | counted free or cache, but the kernel doesn't offer it: free + file cache - available |
| `mem_part_kernel` | unreclaimable slab, kernel stacks, page tables |
| `mem_part_sound`, `_menu`, `_network`, `_programs` | private memory of the processes, grouped by name (the list is in results.py; unknown names are programs, and large ones are printed to check) |
| `mem_part_shared` | shared memory and files kept in memory |
| `mem_part_drivers` | the rest: what drivers and the graphics chip took, and anything the kernel doesn't name |
| `mem_part_unsplit` | program memory, where the processes can't be read |

Not in `mem_in_use`, shown apart: `mem_cache` (file cache, given back when asked), `mem_fixed` (2048 MB less what
Linux counts), `mem_link` (our SSH server and session, left out of `mem_in_use` and `mem_processes`). The
program code itself is in the file cache. A system with no shell has at most `mem_in_use`, drawn as one part.

## Clocks and power beside the speed

`kit.sh clocks SECONDS` at the idle menu and again in each game (`results.py --clocks`, with `--console`, `--game`
and `--emulator` for a game). The system's clock rule (`governor`) is kept in its file; the highest clock allowed,
the processor and graphics clocks, the processor's voltage and the battery's power are `menu_*` and `game_*`
metrics, drawn on the `clocks` graphs. Clocks are time held where the kernel counts it, else a sample a second.
Battery power exists only for a run that stayed on the battery (start it detached, unplug, read afterwards) on a
kernel that reports the current; else it reads "not measured". Same scene, brightness, volume and radio on every
system.

## The graphs: every system in one file

```sh
tools/bench/chart.py --join bench.json results/*.json
tools/bench/chart.py bench.json -o graphs --png
```

The joined file is `{"format": 1, "sample": true or false, "systems": [the files above]}`. Every graph comes
from it, as SVG and with `--png` as pictures, each in light and dark:

| Picture | Measures |
| --- | --- |
| `start` | `hold`, `start_light`, `start_first_picture`, `start_logo` (only where there is one), `start`, `start_usable`: one bar cut at each mark |
| `boot` | `start.stage.*`: loader (all before Linux), Linux, menu. The loader is cut into its steps where a system has them |
| `games` | `game_first`, `game_again`, `start_game`, `back`, `press`, for each console and game |
| `cpu` | `emu_cpu_ms_per_picture` beside `cpu_khz_mean`, for each console, system and emulator |
| `memory` | `mem_in_use`, `mem_processes`, `storage_used`, `image_size` |

- A measure without a row, or with `null`, reads "not measured". A start without `start_usable` has no total and
  comes after the whole ones. A mark missing in between makes one gray part.
- `boot` has a loader only with `before_linux`, or `first_stage` and `uboot`. Write `null` for a step the system
  has but nobody measured, such as `kernel_read`, or its boot looks shorter than it is.
  `before_linux` alone is a loader that isn't split; beside other steps it is the rest.
- Zero, a wrong unit of measure, marks out of order or two handhelds in one file stop the run.
- One sample file makes the whole picture a sample, and it says so.
- Measures on no graph are named when the graphs are drawn.
- [bench-sample.json](bench-sample.json) has made-up numbers for eight systems, A to H.
- `--png` uses Playwright, or `rsvg-convert` where Playwright is missing.

Test: `./run-host-tests.sh bench-graphs`.
