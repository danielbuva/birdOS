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
| Linux or Windows (WSL2) on Intel or AMD | Should work through emulation, very slowly: a test compile took 15 times as long. Plan on a day or more. Not tried to the end |

- Docker, able to run `linux/arm64`.
- `git`, `bash`, `python3`, `openssl`, `curl`, `shasum`, `cpio`, an SSH client.
- `clang`, `lld` and `llvm`, and `qemu-system-aarch64`. On a Mac:
  `brew install llvm lld qemu`. On Ubuntu: `sudo apt install clang lld llvm qemu-system-arm qemu-user-static`.
- A fast network connection. Everything is downloaded from its own project and checked against a
  recorded hash.
- Free disk space. We have not measured what one build needs; start with 100 GB.

On an Apple silicon Mac the first build takes about two and a half hours, plus the downloads.

## Once: let your computer reach the handheld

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

The first command shows the build on your card (`bird_release=`). Its build number is under
Settings > System > Software update, or in the name of the update file you installed.

(`./bird-usb.sh setup` is for our own development cards. Use the steps above instead.)

## Build

```sh
git clone https://github.com/danielbuva/birdOS
cd birdOS
tools/system/own-build.sh ~/birdos-build/39 39 38 card.pubs
```

Here the card has build 38 and the new one is 39. The arguments are the output folder, your
build's number, the number on your card, and the card's keys. The result is the folder
`~/birdos-build/39/b39`.

Your signing key is made on the first run, in `~/.config/birdos/build-keys`. Keep it: only builds
signed with it update the handheld after your first one. It never needs to leave your computer.

The build starts the result in an emulator before it signs it. If a step fails, its log is in the
output folder. Fix the cause and give the step's name as a fifth argument to go on from there:
`prepare fetch base boot cores apps providers dsperate system sign`.

To run a single stage by hand with [build.sh](../tools/system/build.sh), download its sources first:
`fetch`, then `fetch-boot`, `fetch-cores`, `fetch-providers`, `fetch-reader`, `fetch-dsperate` and
`fetch-armhf`. After those, `check` verifies what `fetch` downloaded. `own-build.sh` does this
itself.

## Install, keep or go back

```sh
./bird-update.py install ~/birdos-build/39/b39 ~/.config/birdos/build-keys/key.pub
./bird-usb.sh reboot
```

The build you had stays on the card. When the new one works:

```sh
./bird-update.py accept ~/.config/birdos/build-keys/key.pub    # deletes the old build
```

or go back before that:

```sh
./bird-update.py revert ~/.config/birdos/build-keys/key.pub
./bird-usb.sh reboot
```

Holding L2 + R2 while the handheld starts offers the way back too. If it does not start at all,
make the card again. Copy your saves off first.

**Going back to official builds** after `accept`: install an official update file as usual, from
Settings > System > Software update. Its number has to be higher than yours, so wait for one that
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
