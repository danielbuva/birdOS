# Tilt and turn games with the left stick

The handheld has no motion sensor. In a game whose cartridge had one, the left stick is the sensor. Nothing to set up.

**State: written, in no build, on no handheld.** Tested on a computer in both built cores.

| Game | Cartridge sensor | What the stick does |
| --- | --- | --- |
| WarioWare: Twisted! | gyro | left and right turn; further is faster |
| Yoshi Topsy-Turvy (Universal Gravitation), Koro Koro Puzzle | tilt | the stick is the tilt |
| Kirby Tilt 'n' Tumble (Game Boy Color) | tilt | the same. It opens in mGBA by itself ([below](#game-boy-cartridges-with-a-tilt-sensor)) |

## For the player

- **Turning** follows the square of the push: a quarter push is slow, half a push is a normal turn, a full
  push is a fast spin.
- In these games the left stick is no second D-pad. The D-pad itself works as before.
- On a handheld without sticks, **Menu + X** turns the D-pad into the stick ([DPAD_STICK](DPAD_STICK.md)).
  It can then only turn at full speed.
- A Bluetooth controller that RetroArch reads a motion sensor from is used instead of the stick.
- Every other game is as it was: the stick is read only when a game reads its sensor.

## How it works

| Core | Change |
| --- | --- |
| mGBA | [mgba-tilt.patch](../tools/system/mgba-tilt.patch): upstream reads only a real sensor. Now the stick stands in |
| arqGBA | It did this already. [arqgba-tilt.patch](../tools/system/arqgba-tilt.patch) gives its turning the same curve |

RetroArch stops using the left stick as a D-pad as soon as a core reads it, so no setting is changed.

**The numbers.** A turn is what the cartridge's own converter reads, away from rest. GBATEK's examples are about
28 for a slow turn, 120 for a normal fast one and 800 for a jerk. A full push gives 400, half gives 100. mGBA's
desktop program and arqGBA give a full push 172, in a straight line: slower at the end. Tilt reaches as far as
mGBA's desktop program takes it. The curve's feel is a guess until someone has played with it.

**Rumble** (Twisted) goes through RetroArch's usual rumble and needed no change. Not tried on a handheld.

## Game Boy cartridges with a tilt sensor

The usual Game Boy emulator, Gambatte, refuses them (cartridge type `0x22`, MBC7). The card's indexer reads that
byte once for each new Game Boy file and chooses mGBA for the game, in the same file the Start page writes
(`cart_cores` in [bird-library-index.py](../bird-library-index.py)). Starting a game looks up nothing new.

- A choice the player made for the game stays. Taking mGBA back is not undone.
- A game on the second card is not looked at: pick mGBA on its Start page.

## Test

[check-tilt.c](../tools/system/check-tilt.c) makes a tiny game for each sensor, plays it in the built core with
the stick held in several places and reads what the game read. [cores.sh](../tools/system/cores.sh) runs it on
every build of the two cores. It fails on the core without the patch.
