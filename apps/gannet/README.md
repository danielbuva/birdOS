# Gannet: the menu as a dive into the sea

A [look](../../docs/FRONTENDS.md#adding-a-look), named after the bird that dives. Home is the sunlit surface and every
level of the menu lies deeper. A dives, B rises, and the water, the animals and a depth gauge at the right edge say
where you are. **State: on main, in no build, on no unit.** The owner's look at the video is owed.

| Level | Water | Who lives there |
| --- | --- | --- |
| Home, 0 m | the surface in daylight | a gannet folding into its dive, a sea turtle, silver fish |
| A root's page, 40 m | blue | a manta |
| 200 m | twilight | moon jellies, lanternfish |
| 1000 m | black | an anglerfish with its lamp, a chain of siphonophores |
| 4000 m ("Add to", emulator and power) | the floor | a dumbo octopus, glass sponges, sea pens, one sea pig |

The chosen row is a lit pill in that level's colour, carried by a small animal: a gold fish where there is sun, a
glowing jelly below. White words carry a dark edge and the water behind them is shaded near the surface. A game with
a picture shows it in a lit window and the large animals leave; a game without one keeps them.

All animals are drawn by [our generator](../../tools/gannet/generate-assets.py) from curves; nothing is traced or taken.
The letters are Nunito (SIL OFL). The sounds are [made from sine waves and noise](../../tools/gannet/generate-sound.py):
a bubble for a step, a plunge for A, a rise for B.

## Movement

A press is drawn in the first frame: the new words stand where they stay, and the water moves past behind them for
260 ms with a few bubbles. The light glides between rows in 130 ms. **At rest nothing moves and nothing wakes.**

| Build | Before applications are ready |
| --- | --- |
| Plain | Dives and glides from the first press |
| `-DLOOK_ANIMATE_AFTER_APPS` | Jumps; dives once applications are ready |
| `-DGANNET_MOTION=0` | Always jumps (for comparison) |

The owner decides between the first two after a handheld has timed them. Both are built by
[the test](../../kernel/rocknix/tests/test-gannet.sh); the other two are in the [trial variants](../../tools/gannet/trial-variants).

## Cost (computer measurements and estimates, no handheld)

| | |
| --- | --- |
| Early program, gzip -9 | 342,423 bytes, against 216,920 for ours built the same way (clang 18) |
| So the usable menu comes | about 5 ms later (estimate, [4.2 ms per 100 KB](../../docs/FRONTENDS.md#size-is-the-start-time)) |
| A whole frame (each frame of a dive) | 7.9 million x86-64 instructions (valgrind), 1.4 MB to the screen |
| A light move's rows | 4.2 million |
| Memory | one 1.4 MB screen out of sight |

The instruction counts are x86-64, not A53, so they only compare builds of this look. Whether a dive holds 60 frames a
second on the handheld has not been measured.

## Build and check

```sh
sh apps/gannet/build.sh /tmp/gannet                  # the theme's folder
python3 -B tools/look/demo.py gannet /tmp/out        # the tour, filmed
python3 -B tools/gannet/generate-assets.py --sheet /tmp/sheet.png   # every animal on one picture
sh kernel/rocknix/tests/test-gannet.sh
```

The [emulated handheld check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24 (`adaaa=10 uaa=22 uaua=11`,
Ubuntu's 6.8 arm64 kernel): no wake-ups while nothing happens. Not tried: other menu languages (their letters are the
launcher's plain ones), game clips, the in-game menu in these colours.
