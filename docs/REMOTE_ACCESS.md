# SSH and SFTP from a computer

**Settings > Network > SSH** ([`apps/remote-access`](../apps/remote-access/remote.c)). A terminal and all files of
the handheld from a computer on the same Wi-Fi, with a password.

**State: tested on a computer, on no handheld.** It is an app package. It uses the `sshd` that SYSTEM already has
(OpenSSH 9.9p2). While SSH is off, nothing runs, listens or takes memory, and start-up pays nothing.

## What a person does

| Press | What happens |
| --- | --- |
| A | Turns SSH on or off. On stays on: after leaving the screen, during games and after a restart |
| X | A new password. The old one stops working and whoever is connected is disconnected |

The screen shows the two addresses, the password and the fingerprint of the handheld's key.

## The safety design

| Question | Answer |
| --- | --- |
| Off by default | Opening the row turns nothing on |
| Password | Made at random the first time, 8 characters without look-alikes (`abcd-efgh`, 40 bits), kept until X makes another. No fixed one and no shared one |
| Who | `root`, with that password, and no other way: no keys, no other account. birdOS has only `root`, so **whoever has the password can do anything**, and the screen says so before it starts |
| What listens | `sshd` on the Wi-Fi address only, port 22. A shell and SFTP (so `scp` too). No tunnels into the home network |
| When | While SSH is on **and** Wi-Fi is on. It never turns Wi-Fi on or keeps it on |
| Wrong passwords | `sshd`'s own limits: three tries a connection, three logins in progress, and a growing wait for an address that fails |
| A network without a password | It doesn't listen there, saved or not. An unknown security counts as none |
| Sleep | The radio is off, so nothing reaches it |
| Kid and kiosk mode | The row is hidden with the rest of Settings. SSH stops listening while `Bird/state/lock` exists and goes on when the handheld is unlocked |

**Turning it off**, a new password, a changed network and the lock end every session and everything a session
started. A program started as a system service from a session outlives it, as `root` may do anything.

**How it runs.** The app's [`on wifi` hook](APPS.md#hooks) starts `remote keep`, which waits for the address,
runs `sshd` on it, and follows the address and the lock. It sleeps on the kernel's notices and on `sshd`'s log, with
no timer.

**How the password stays private.** The card's `/etc/shadow` is read-only and is never changed. The keeper makes a
copy with a fresh hash for `root` and mounts it over that file in a mount namespace of its own, which only its `sshd`
and the sessions under it see. The copy's name is removed at once. When the last of them ends, the kernel drops it.
So nothing has to be undone, also after a crash or a power cut.

**What is kept**, in the app's folder on the STORAGE partition: the switch (`on`), the password (`password`, mode
0600, readable by whoever has the card) and the handheld's own SSH key, so that a computer knows it again. A new
password leaves the key.

## What it is not

| | |
| --- | --- |
| [File sharing](TRANSFER.md) | For games, music and saves from a browser. It puts each file in its place and never replaces a save without asking. **SSH guards nothing:** a file written over SFTP is simply written, saves too, also while a game has them open |
| The developer link over USB | For development. Key only, over the cable, from the start, and only when the owner's key is on the card ([DEV_WORKFLOW](../DEV_WORKFLOW.md)). The two don't touch: each listens on its own address |

**Its limits.** The connection is encrypted, but a computer that connects for the first time believes the key it is
given: compare the fingerprint on a network you don't trust. The games drive is exFAT, where replacing a file isn't
safe against a power cut. Reaching it over Tailscale is not offered.

**Cost while on.** One `sshd` and the keeper stay in memory, also during games. Neither wakes without a connection
or a change of network. Wi-Fi's own power use is the larger part ([WIFI](WIFI.md#against-the-priorities)). Neither
is measured on a handheld.

## Checked on a computer

`test-app-remote-access.py`, 44 checks with a real `sshd` (OpenSSH 9.6) and a real `ssh`, in a network namespace
where the loopback stands for the Wi-Fi: the switch and the new password on the screen, who gets in, no tunnel, the
card's shadow file unchanged, a changed or lost address, a network without a password, the lock, and nothing left
after off. `test-bird-network-wifi.sh` checks that the network script starts and stops the hooks. The AArch64 build
of this version has not been made.

## On a handheld

With a unit that has Wi-Fi on:

| | Check |
| --- | --- |
| R1 | Start-up time to the menu is unchanged, with SSH off and on |
| R2 | Turn on: `ssh`, `scp` and FileZilla or Cyberduck from the Mac get in |
| R3 | Before turning on and after turning off, `ss -ltn` over the USB link shows nothing on the Wi-Fi address |
| R4 | Restart with SSH on: a computer gets in without anything being opened on the handheld |
| R5 | Close the lid, wake: a computer gets in again. Switch Wi-Fi off and on: the same |
| R6 | With a session open, start a game: frame pacing unchanged, the session goes on |
| R7 | Upload games over SFTP: they are in the menu at a later return. Speed for 700 MB |
| R8 | The developer link over USB still works while it is on |
| R9 | Memory of the keeper and `sshd`, and battery over an idle hour with SSH off and on |
