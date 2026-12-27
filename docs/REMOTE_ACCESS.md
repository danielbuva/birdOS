# Remote access: SSH and SFTP from a computer

**Settings > Network > Remote access** ([`apps/remote-access`](../apps/remote-access/remote.c)). A terminal and
all files of the handheld from a computer on the same Wi-Fi, with a password.

**State: tested on a computer, on no handheld, in no build.** It is an app package of 144 KB, meant for build 20.
It uses the `sshd` that SYSTEM already has (OpenSSH 9.9p2). Without the app nothing changes. With it, nothing runs,
listens or takes memory until a person turns it on, so start-up pays nothing.

## The safety design

| Question | Answer |
| --- | --- |
| Off by default | Not preinstalled. Opening the row does nothing: A on **Turn on**, under a warning, does |
| Password | New every time it is turned on, shown on the screen, 8 characters without look-alikes (`abcd-efgh`, 40 bits). No fixed one, no shared one, none stored |
| Who | `root`, with that password, and no other way: no keys, no other account. birdOS has only `root`, so **whoever has the password can do anything**, and the screen says so before it starts |
| What listens | `sshd` on the Wi-Fi address only, port 22. A shell and SFTP (so `scp` too). No tunnels into the home network |
| How long it stays on | While its screen is open, and no longer. After 30 minutes with nobody connected it turns itself off |
| Leaving | B (it asks first if someone is connected) or the exit chord. Every session and everything a session started is ended |
| Wrong passwords | After five it shuts until a person presses A. `sshd` also makes an address wait after each failure |
| Unknown network | It joins only networks the person saved. On one without a password it asks again first. A changed or lost network turns it off |
| Sleep | Lid or power button turns it off. Waking doesn't turn it on |
| Kid and kiosk mode | The row is hidden with the rest of Settings. The program also refuses while `Bird/state/lock` exists, and turns off if it appears |
| A game still saving | It doesn't start until the save has landed |

**How the password stays private.** The card's `/etc/shadow` is read-only and is never changed. The program makes a
copy with a fresh hash for `root` and mounts it over that file in a mount namespace of its own, which only its `sshd`
and the sessions under it see. The copy's name is removed at once. When the last of them ends, the kernel drops it.
So nothing has to be undone, also after a crash or a power cut.

**What is kept:** the handheld's own SSH key, in the app's folder, so that a computer knows it again. The screen shows
its fingerprint.

## What it is not

| | |
| --- | --- |
| [File sharing](TRANSFER.md) | For games, music and saves from a browser. It puts each file in its place and never replaces a save without asking. **Remote access guards nothing:** a file written over SFTP is simply written, saves too |
| The developer link over USB | For development. Key only, over the cable, from the start, and only when the owner's key is on the card ([DEV_WORKFLOW](../DEV_WORKFLOW.md)). The two don't touch: each listens on its own address |

**Its limits.** The connection is encrypted, but a computer that connects for the first time believes the key it is
given: compare the fingerprint on a network you don't trust. Anyone on the network can knock five times and shut it.
The games drive is exFAT, where replacing a file isn't safe against a power cut. A program started as a system service
from a session outlives it, as `root` may do anything.

**Left out on purpose:** staying on in the background while a game runs, and reaching it over Tailscale. Both are
possible later, and both need their own thought about who can reach it.

## Checked on a computer

`test-app-remote-access.py`, 61 checks with a real `sshd` and a real `ssh`, also with OpenSSH 9.9p2 and with the
program built against musl: who gets in, no tunnel, the card's shadow file unchanged, nothing left after B, sleep,
locking or a killed screen, five wrong passwords, the idle limit, and the screen's questions. The AArch64 program
was built and has not run.

`test-app-remote-access-crowd.py` does it again among 3,000 other connections. While someone is connected, the
program looks every two seconds in the kernel's list of connections (`/proc/net/tcp`) for the ones that `sshd`
reported. The list holds every program's connections, so it reads line by line, stops when it has found them all, and
counts one as gone only after reading to the end. Asking the kernel for one connection alone would need `INET_DIAG`,
which a smaller kernel may have only as a module or not at all.

## On a handheld

None is installed. With a unit that has Wi-Fi saved:

| | Check |
| --- | --- |
| R1 | Start-up time to the menu with the app installed is unchanged |
| R2 | Turn on: time to the screen with the password. `ssh`, `scp` and FileZilla or Cyberduck from the Mac get in |
| R3 | Before and after, `ss -ltn` over the USB link shows nothing on the Wi-Fi address. After B no `sshd` of ours is left and Wi-Fi is off |
| R4 | Close the lid during a large upload: the upload ends, the handheld sleeps, and on waking the screen says it is off |
| R5 | Press the exit chord with a session open: the menu comes back and the computer is disconnected |
| R6 | Upload games over SFTP, leave: they are in the menu. Speed for 700 MB |
| R7 | The developer link over USB still works while it is on |
