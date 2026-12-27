# Results file: one JSON per system

The [film reader](FILM.md), the kit, the graphs and the write-up meet in this file. One file per system run,
`results/<name>.json`, kept outside the repository until published. Example with made-up numbers:
[results-example.json](results-example.json). `"format": 1`; fields are only added, never renamed.

## The file

| Field | |
| --- | --- |
| `format` | 1 |
| `system`, `version` | names as printed on graphs |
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
- From a press, film: `game_first`, `game_again`, `back`, `off`, `press` (button to changed picture).
- The system's own marks, from the chip's clock, log: `start.stage.first_stage`, `.uboot`, `.kernel_read`,
  `.initramfs`, `.dtb_early`, `.before_linux`, `.linux`, `.menu` (each the stage's own length).
- At the menu, shell: `mem_in_use`. On the computer: `image_size`, `storage_used`.
- Per console and emulator: `emu_cpu_ms_per_picture`, `sound_cpu_ms_per_s`, `display_cpu_ms_per_s`,
  `emu_speed` (%), `emu_pictures` (/s), `emu_mem`, `cpu_khz_mean`.
