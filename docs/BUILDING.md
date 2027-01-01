# Building birdOS yourself

How to build birdOS from this repository, sign it with your own key and install it on your own
RG34XX-SP. You don't need to touch the bootloader: a build does not contain one, and installing
never writes one.

**You can't make a complete card from this repository alone,** because the bootloader on our cards
is not in it. Start with a card made with the configurator, then build here and install over USB.

**State:** nobody has yet gone through this page from start to finish on another computer. The
build itself is the one we run. [own-build.sh](../tools/system/own-build.sh) has been tried with
stand-ins only, and installing a build signed with a second key has been tried on test folders,
not on a handheld.

## What you need

A handheld that already runs birdOS from a card, and a USB data cable. Keep a copy of your saves.

| Computer | State |
| --- | --- |
| Mac with Apple silicon | What we build on |
| Linux on ARM64 | Should work, not tried |
| Linux on Intel or AMD | Should work through emulation, very slowly: a test compile took 15 times as long. Plan on a day or more. Not tried to the end |

On Windows with WSL2 the build may work, but installing over USB probably will not, because the USB
network belongs to Windows and not to WSL2. Not tried.

- Docker, able to run `linux/arm64`.
- `git`, `bash`, `python3`, `openssl`, `curl`, `shasum`, `cpio`, `file`, an SSH client. Python needs the packages
  `numpy` and `Pillow`.
- `clang`, `lld` and `llvm`, and `qemu-system-aarch64`. On a Mac:
  `brew install llvm lld qemu`. On Ubuntu: `sudo apt install clang lld llvm qemu-system-arm qemu-user-static`.
- A fast network connection. Everything is downloaded from its own project and checked against a
  recorded hash.
- Free disk space. We have not measured what one build needs; start with 100 GB. Docker Desktop has
  its own disk limit in its settings.
- On the card, at least 2 GB free on `BIRD-DATA`: an install holds the new build twice for a while.

On an Apple silicon Mac the first build takes about two and a half hours, plus the downloads.

## Once: let your computer reach the handheld

Get the source. Every command on this page runs in this folder:

```sh
git clone https://github.com/danielbuva/birdOS
cd birdOS
```

Make an SSH key:

```sh
mkdir -p ~/.config/birdos
ssh-keygen -t ed25519 -N '' -f ~/.config/birdos/usb_ed25519
```

Put the card in the computer. On the large `BIRD-DATA` drive, make the folder `Bird/dev` and copy
`~/.config/birdos/usb_ed25519.pub` there under the name `authorized_keys`. Don't write anything to
the small `BIRD` drive. Eject the card, put it back, start the handheld and connect the cable.
Then:

```sh
./bird-usb.sh ssh cat /proc/cmdline
./bird-usb.sh ssh 'cat /flash/bird-releases/*/update/trust.pubs' > card.pubs
```

`card.pubs` holds the public keys your card trusts. Your builds will trust them too, so that
official update files still install.

Then read the number of the build on your card:

```sh
./bird-usb.sh ssh 'r=$(sed "s/.*bird_release=//;s/ .*//" /proc/cmdline); grep -o "\"build\":[0-9]*" /storage/bird-data/Bird/runtime/$r.build.json'
```

It prints something like `"build":38`. The screen under Settings > System > Updater shows the
version and the commit, not this number.

(`./bird-usb.sh setup` is for our own development cards. Use the steps above instead.)

## Build

```sh
tools/system/own-build.sh ~/birdos-build/39 39 38 card.pubs
```

Here the card has build 38 and the new one is 39. The arguments are the output folder, your
build's number, the number on your card, and the card's keys. The result is the folder
`~/birdos-build/39/b39`.

Your signing key is made on the first run, in `~/.config/birdos/build-keys`. Keep it: only builds
signed with it update the handheld after your first one. It never needs to leave your computer.

The build starts the result in an emulator before it signs it. If a step fails, its log is in the
output folder. Fix the cause and give the step's name as a fifth argument to go on from there:
`prepare fetch base boot cores apps providers dsperate system sign`. If the fix needed a new commit,
use a new output folder too.

Your build is named `own` and its number, such as `v0.1.0-own.39-ia5ad4d8`. It is a development
build: Auto sleep is off until you choose a time, and Software update does not look online by itself.

To run a single stage by hand with [build.sh](../tools/system/build.sh), download its sources first:
`fetch`, then `fetch-boot`, `fetch-cores`, `fetch-providers`, `fetch-reader`, `fetch-dsperate` and
`fetch-armhf`. After those, `check` verifies what `fetch` downloaded. `own-build.sh` does this
itself.

**AE3/AE7, host verified.** The download-only `fetch-reader` and
`fetch-dsperate` paths exit after verifying their own source locks; they
no longer acquire or rehash the twenty common archives. The current
locks select 45 reader archives (previously 65 total) and one DSperate
archive (previously 21 total). The
[ordinary cached-input gate](../kernel/rocknix/tests/test-isolated-source-fetch.py)
runs the actual command with authored, SHA-256-matched files, both a
complete and a component-only cache. It checks precisely the selected
archives and the unchanged common `check`, with no network or Docker.
Actual reader/DSperate builds still require their usual verified SDK
and sources. This is acquisition work, not an installed or game-time gain.

**Proposed / needs-owner-review (AE4).** Document-rich Guide currently
builds only if `BIRD_GUIDE_PAGES=1` and the MuPDF source tar is present
in the input cache; text-only remains supported. The ordinary system
and packs profiles can therefore differ with ambient reader cache even
under the same flag. The [source inventory](ALPHA_SOURCE_INVENTORY.md)
records the 41,120,423-byte MuPDF source archive inside the 45-entry
reader lock. A separate explicit Guide acquisition mode selecting just
that pinned row could avoid the unrelated 44 KOReader inputs while
retaining rich guides. Match text, picture, PDF and EPUB output and
compressed installed size on both explicit profiles before changing
default composition; do not reuse the reader's differently patched
private library. No current defaults, image format, verification,
save or deployment policy changes.

## Install, keep or go back

```sh
./bird-update.py install ~/birdos-build/39/b39 ~/.config/birdos/build-keys/key.pub
./bird-usb.sh reboot
```

The build you had stays on the card. When the new one works:

```sh
./bird-update.py accept ~/.config/birdos/build-keys/key.pub    # deletes the other build
```

or go back before that:

```sh
./bird-update.py revert ~/.config/birdos/build-keys/key.pub
./bird-usb.sh reboot
```

After going back, the build that failed is still on the card, and the next install is refused while it
is there. When the handheld has started the old build again, run `accept`: it deletes the other one.

Holding L2 + R2 while the handheld starts offers the way back too. If it does not start at all,
make the card again. Copy your saves off first.

**An official update over your build can't be taken back with L2 + R2,** because the official build
does not trust your key at that point of the start. Go back in Settings > System > Updater or
with `revert` over USB.

**Going back to official builds** after `accept`: install an official update file as usual, from
Settings > System > Updater. Its number has to be higher than yours, so wait for one that
is, and keep your numbers just above the official ones.

A look you chose for the menu is signed with a key your build does not have, so the handheld shows
the built-in menu until an official build is back.

## Change something

Commit your change first: the build is named after the commit, and only committed files go in.
Then build again into a new folder with the next number. The arguments stay the same otherwise.

| You changed | Add at the end | What runs |
| --- | --- | --- |
| The menu (`launcher/`) or PID 1 (`tools/system/bird-init.c`) | `system` | Packing SYSTEM, the checks and signing, about 20 minutes on a Mac |
| Anything else | `fetch` | Only the steps whose files changed; the emulators that did not are kept |

For example `tools/system/own-build.sh ~/birdos-build/40 40 38 card.pubs system`. If a step is
out of date, the build says which to run; run each as two arguments, such as `apps apps`.
[changed-steps.py](../tools/system/changed-steps.py) tells you in advance. There is no shortcut
yet that builds one app alone.

A script in `kernel/rocknix/stock-root` can be tried without any build, until the next restart:
`./bird-usb.sh try FILE`.

## If you pass a build on

Your own build for your own handheld carries no duties. If you give it to someone else, the
licenses of what is in it apply to you, including the source of the GPL parts
([source and license texts](ALPHA_SOURCE_OFFER.md)), and it must not be presented as an official
birdOS build.
