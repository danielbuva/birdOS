# Cloud VM and the line to the Mac

Run builds, guest boots and the host suite on a cloud Linux VM, and hand
one built image to the Mac. Handhelds stay on the Mac. A VM reaches them only
through the [gateway](#the-line-to-the-mac), which starts disabled.

Nothing built on a VM is installed or release provenance until it passes
the same checks and device trials as a Mac build.

## Bootstrap

```sh
git clone https://github.com/danielbuva/birdOS && cd birdOS
tools/cloud/bootstrap.sh setup     # packages, Docker, arm64/armhf emulation, test inputs
tools/cloud/bootstrap.sh doctor    # what this VM can and cannot run, and why
```

Setup expects Debian or Ubuntu with root or passwordless sudo. It installs
clang, lld, the ASan runtime, SquashFS, e2fsprogs, dosfstools, cpio, zstd,
lz4, QEMU (system and user), the pinned Python test modules and Chromium for
the configurator tests. It starts `dockerd` when no init system does and
registers qemu-user for arm64 and armhf containers.

Doctor checks every host named in the source locks, plus Buildroot's
mirror, the builder image's Ubuntu snapshot and Docker Hub. Allow every host
it lists as unreachable, or give the VM full network access.

| Missing | What it blocks |
| --- | --- |
| Docker daemon | Every `tools/system/build.sh` stage, `boot-test`, update tests, `trial.sh compose` |
| arm64 containers | Same. On x86-64 they run under qemu-user, several times slower (not measured here). A native arm64 VM avoids that |
| armhf containers | `apps-armhf`, `saves-armhf`, the multilib SYSTEM |
| Source hosts | `fetch*` stages. Later stages run with `--network none` |
| qemu-system-aarch64 | `boot-test`, the 2048 MiB handoff fixture, update and power-cut guests |
| Test inputs, U-Boot source | 12 host tests that used to need the Mac's `kernel/work` |

## Pinned test inputs

Some host tests read two trees that used to exist only on the Mac:
`kernel/work/rocknix-system-exact-20260701` (514 files from the stock
SYSTEM) and `kernel/work/rocknix-official-initramfs-20260701`. Bootstrap
places them from `$BIRD_TEST_INPUTS` (a local `cloud-test-inputs-20260701.tar.xz`),
from the Mac gateway's `inputs` verb, or from a draft release asset of that
name. It accepts them only when [tree_digest.py](tree_digest.py) gives the
pinned digest in [bootstrap.sh](bootstrap.sh). The U-Boot archive comes from
its locked codeload URL into the path the tests expect.

With both in place, an x86-64 cloud container passed 85 of 89 host tests
(2026-12-20). `test-bird-init.py` timed out once in the full run and passed
alone. Not covered there: the two Chromium suites (its network
refused the browser download; CI runs them) and the macOS-only `lockf`
section of `test-bird-usb-host.sh`. `test-powerstate.sh` fails on Linux on
untouched `main`.

## What to run there

- `./run-host-tests.sh` in full.
- The independent build: `tools/system/build.sh fetch`, `check`, `base`,
  `fetch-armhf`, `armhf`, `apps-armhf`, `fetch-boot`, `firmware`, `kernel`,
  `early`, `apps`, `cores`, `system-multilib` and its test. See the
  [system README](../system/README.md).
- `boot-test`, `BIRD_PROFILE=console-multilib boot-test`, update and
  power-cut guests.
- Two-build reproducibility on fresh volume pairs, per
  [COMPOSITION_REPRODUCIBILITY](../../docs/COMPOSITION_REPRODUCIBILITY.md).
- Kernel configuration and size experiments.

Build volumes live only as long as the VM. Run one writer per volume. Remove
your volumes and images with `docker volume rm` and `docker image rm` by
name when done; never prune globally.

## Sending a build to the Mac

```sh
tools/system/trial.sh compose kernel/work/trial          # kernel, early archive, SYSTEM, STORAGE, fixture
tools/cloud/mac.sh send-build kernel/work/trial i-$(git rev-parse --short HEAD)
```

`send-build` writes `SHA256SUMS` and streams a tar. The Mac verifies every
file and refuses anything unlisted, unsafe or over 4 GiB. Accepted builds
land in `kernel/work/cloud-inbox/NAME`. The Mac keeps the two newest.

## The line to the Mac

```
Dot's VM --tailnet--> Mac sshd --forced command--> gateway.py --> unit wrapper --> USB --> B or C
```

The VM's key runs [gateway.py](gateway.py) and nothing else. It works only
from tailnet addresses and gets no terminal, port forwarding or agent.

| Verb | Does |
| --- | --- |
| `status` | What is enabled, hung units, inbox builds |
| `inputs` | The pinned test-input trees as a tar |
| `put-build NAME` | Receive a build (`mac.sh send-build`) |
| `snapshot U`, `logs U` | Read-only diagnostics |
| `bench U boot-sample\|boot-clock\|mem [--clock]` | Measurements |
| `bench U boot N` | N restarts (at most 10), measured |
| `trial U send BUILD` | Copy an inbox build to the unit's RAM |
| `trial U run source\|installed SECONDS [--idle] [COMMAND]` | Run it beside the installed system, at most 600 s |

Guards:

- **Off by default.** `files` turns on inputs and the inbox. Each unit is
  enabled on its own, only by dani on the Mac (`tools/cloud/gateway.py enable C`).
  Enable a unit only when no Mac worker uses it.
- **Never A.** Only B and C exist in the gateway, through their
  identity-checking wrappers in `kernel/work/integration-08fe2b7`. Override
  wrapper paths in `~/.config/birdos-gateway/config.json`.
- **No card, loader or partition writes.** Trials run from RAM with card,
  watchdog and power writes nulled. They don't install anything. An install
  verb waits for a reviewed install path.
- **One user at a time.** A per-unit lock, and refusal while any Mac process
  runs that unit's wrapper.
- **Power.** Measurements need external power and at least 20%. `trial.py`
  also checks the 70% limiter, heat and the fixed CPU mask.
- **Hang watchdog.** No retries. After a failure or timeout the gateway
  checks for three minutes whether the unit answers. If not, it writes
  `~/.config/birdos-gateway/hung-U`, disables the unit and shows a Mac
  notification. Only dani clears it.
- Every request is logged to `~/.config/birdos-gateway/gateway.log`.

### Setup

On the Mac (once):

1. Install Tailscale and sign in.
2. Turn on Remote Login (System Settings > General > Sharing).
3. Run `tools/cloud/gateway-install.sh 'ssh-ed25519 ... birdos-dot-vm'` with
   the line `tools/cloud/mac.sh key` prints on the VM. `--remove` undoes it.
4. In the tailnet policy, tag the VM and grant it only the Mac's port 22.
   Replace the default allow-all rule, or the VM reaches every tailnet device:

```json
{
  "tagOwners": {"tag:birdos-dot": ["autogroup:admin"]},
  "grants": [
    {"src": ["autogroup:member"], "dst": ["*"], "ip": ["*"]},
    {"src": ["tag:birdos-dot"], "dst": ["MAC-TAILNET-NAME"], "ip": ["tcp:22"]}
  ]
}
```

5. Create a reusable, ephemeral auth key with `tag:birdos-dot` and give it
   to the VM as the secret `TS_AUTHKEY`.

On the VM: set `BIRD_MAC_HOST` (the Mac's tailnet name) and `BIRD_MAC_USER`,
then `tools/cloud/mac.sh up` and `tools/cloud/mac.sh status`. A VM that
loses its files between sessions keeps the private key from `mac.sh key` as
the secret `BIRD_MAC_SSH_KEY`.

A sleeping or offline Mac cuts the line. Requests fail cleanly and nothing
on a unit is left half done, because trials live in RAM.
