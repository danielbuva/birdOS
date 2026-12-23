# Brattoi

[Brattoi](https://github.com/Habbening/Brattoi) by Habbening (MIT), a potato that
runs a very small language model on the handheld: help questions, silly prompts
and chat. An optional [app](../../docs/APPS.md), in no build, tried on no handheld.

`python3 -B tools/apps/app.py build brattoi KEY OUT` needs cmake,
`aarch64-linux-gnu-g++` and squashfs-tools. It made a 7.0 MB package.

## What we change

Brattoi's screens and llama.cpp come from upstream at the pins in
[upstream.tsv](upstream.tsv). [birdos.py](birdos.py) sets the folders, points the
help at [help.jsonl](help.jsonl), shows the note a help answer reads before the
model starts, hides downloads (the store fetches models, so the app has no
network code), and reads the help model ahead while the person picks. The three
patches say why in `upstream.tsv`; all three could be offered to Brattoi.

When a birdOS screen or button changes, change `help.jsonl` with it.

## Models and memory

Upstream's picks: Granite 4.0 350M (228 MB) for help, and Qwen2.5 0.5B (353 MB)
or SmolLM2 360M (230 MB) for chat. All Apache 2.0, pinned by upstream's hashes.
Nothing is loaded in the menus and everything ends with the app.

Peak memory of one help answer from Granite, x86 build of the same llama.cpp,
a Q4_0 made from the BF16 file (includes the model file's pages):

| Settings | Peak |
| --- | ---: |
| Upstream (no context size) | 1387 MB |
| `-c 2048` | 547 MB |
| `-c 2048 -ub 128` (ours) | 540 MB |

In the AArch64 build `-ub 128` takes the work buffer from 210 MB to 52 MB (qemu).
`--no-repack` would save about 210 MB more, but read the prompt 2.6 times slower
on x86, so repacking stays.

## Speed

Not measured on a handheld. Upstream reports 5 to 7 tokens a second and about
9 s to wake Granite on a GKD Pixel 2 (four Cortex-A35). The H700's A53 should
be somewhat faster; that is an estimate.

## Before it is published

- The logo is Brotato's avatar, redrawn with their OK given to Brattoi's author.
  Ask whether it covers birdOS shipping it.
- Granite 350M often repeats only the first sentence of a note. LFM2.5 350M,
  Granite 4.0 H 350M, Falcon-H1 0.5B and Qwen3.5 0.8B are newer (Brattoi lists
  them, unrated). None has been compared on an A53, so the picks are unchanged.
