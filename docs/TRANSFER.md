# File transfer and the file browser

Two apps and one shared piece. **State: tested on a computer, on no handheld.** The apps are in no build. `bird-phone` is in
build 17 (on A since 2026-12-24) and has not run there. Nothing here runs, listens or
takes memory until a person opens it. Without the apps, birdOS is unchanged.

| | Where | What |
| --- | --- | --- |
| **File sharing** | [`apps/file-transfer`](../apps/file-transfer/transfer.c), Settings > Network | Drop files on a page in the phone's or computer's browser. 247 KB program, 132 KB package |
| **Files** | [`apps/files`](../apps/files/files.c), Tools | Copy, move, rename, delete, sort downloads, with the buttons. 100 KB program, 99 KB package |
| `bird-phone` | [`tools/phone`](../tools/phone/bird-phone.c), in the base system from build 17 | [Wi-Fi for a job](#wi-fi-for-a-job), and a form on the phone, for every app |

All our own code (GPL-2.0-or-later). The kit's QR code is Project Nayuki's (MIT).

## What there was

Looked at on 2026-12-23, from pages and source, not tried on a handheld.

| | Good | What we do instead |
| --- | --- | --- |
| dufs, filebrowser, SFTPGo | Complete, proven | Plain file lists of several MB. None sorts, none asks about saves |
| DinguxCommander and OD Commander | Two panes, on many handhelds | Two panes are narrow on 720 x 480, and delete and replace know nothing of saves. No license file where we looked, so no code from it |

PaperPlane (GPL-3) was read for ideas only; no code comes from it.

So the hard part isn't moving bytes. It is **where a file goes and what may be replaced**, and that is what we wrote.

## File sharing

**For the person.** Open it, scan the QR code, type nothing, or type the address and the 8-character code. Drop anything. The page says where each
file goes before it sends. B ends it, the radio goes off, and the new games are in the menu.

The phone or computer does the work: it opens ZIPs, sorts and compares. The handheld receives finished files and only
writes them. It still checks every path itself. Small files travel many to a request, big ones in pieces that go on
after a break. The page also lists, downloads, renames and deletes, and gives a copy of all saves as one ZIP.
Saves go by a game's folder and name. Renaming or moving a game that has some, here or in Files, asks first: they stay under the old name, and the old name
brings them back. It also asks when the new name has saves already. Taking the saves along is not built.

- **Where a file goes** is one set of rules, from the tables the menu's index uses: [sort.js](../apps/file-transfer/page/sort.js) on
  the page and [place.py](../apps/files/place.py) on the handheld. The same 46 cases test both. Change them together.
- **A save** needs its game, on the card or in the same drop. If another save is there, both dates are shown and it is asked for
  that game alone. The old one always stays, as `NAME.bird-N`: a
  copy, so a game started after a power cut always finds a save. While the last game's save is still being written, no save is replaced.
  The same goes for saves under `ROMS`: DS, Dreamcast and those of ports. A file of a PSP save is never replaced alone: the page asks for the old save to be deleted in Files first.
- **Refused, with the reason:** save states (they only fit the emulator build that wrote them), DS saves so far, 7z and RAR, ZIPs with a password.
- **Never touched:** save states, `Bird/` and anything outside `ROMS`, `MEDIA`, `Saves` and `Downloads`.

### Who may write

- The code is new each time and **never crosses the network**. Both sides stretch it into a key (SHA-256, 20,000 rounds), and each
  request carries a proof made with that key and a number used once. A recording of an open network can't be played back.
- Five wrong tries end it until someone presses a button on the handheld.
- It answers on the Wi-Fi address only, only to that address as its name, and not to requests other web pages send.
- **Its limits.** Files are not encrypted, because browsers warn about a handheld's own certificate. Someone on the
  same open network can see them. Someone who can change traffic, not only read it, could change a file on its way or the
  page itself. Someone who records a session can try codes at home: 40 bits, each guess 20,000 hashes. The code is worthless
  once the screen is left. The screen says so when the network has no password. What a form calls `secret` is encrypted.

### Writing a file

[bird-files.h](../tools/phone/bird-files.h) is the only way either app changes the card.

1. The bytes go into `Bird/incoming` and are synced, once for the whole batch.
2. A note names every old file that will move aside, and is synced.
3. The old file moves aside, the new one gets its name, and that is synced.
4. The old one is removed, or stays if it is a save.

A cut before 3 leaves the old file. A cut during 3 is put right the next time either app opens: if nothing took
the name, the old file goes back. If the card can't say whether something did, nothing is removed and the note stays for the next time.
If a damaged note still lists a move that needs another try, the entire note stays in place.
If the program runs out of memory while keeping track of an unfinished move, it leaves
the original note alone and refuses further batches until it can reopen the drive.
Once the moves are complete, the first damaged note stays beside it as `journal.damaged`.
While saves are replaced no other program places one. The test stops the program at every step and checks. One program at a time holds the lock.
16 MB always stay free for saves.

## The file browser

| Button | Does |
| --- | --- |
| A | Opens a folder. On a file, what can be done with it |
| X | What can be done with it, or here |
| Y | Marks, for several at once |
| START, SELECT | Puts what was picked up here, or forgets it |
| B | Up, and out at the top. Stops a job that runs, also in the middle of a big file |

- A copy or move **never replaces**. A taken name becomes `Name (2)`.
- **Put in its place**, in Downloads: the same rules as the page. A ZIP is read piece by piece and goes once everything from
  it has its name. A game file only gets a new name, so it takes no time. One damaged file and nothing of that lot is used
  (above 64 MB the part before it may already be there), and the download stays.
- **Under Saves** there is only copy and delete, since a moved save is a lost one. On `NAME.bird-N` there is **Use this save again**, which keeps
  the current one as another old save.
- A job runs as a second program, so the screen answers at once. A quick one shows nothing.
- `files PATH` opens with that file highlighted.
- The menu reads its lists again only when something changed (`BIRD_CHANGED`).

Not yet: a second card, looking into text files and pictures (photos have [their own app](APPS.md)).

## Wi-Fi for a job

```
bird-phone online      joins the saved network, prints "ready ADDRESS open|locked", and "lost" if it goes
bird-phone ask FORM    a QR code here, a form there, the answers on its output
bird-phone form FORM   the same, for a caller that draws the screen: the code comes out as a line
bird-phone off         after an app was ended by force
```

`online` keeps Wi-Fi on until its input closes or its parent dies. Exit 69: no Wi-Fi on this card. 75: couldn't connect.
78: no saved network. Several jobs share one connection. Each holds a file lock, and one small keeper waits for the lock alone and then
turns Wi-Fi off. The kernel frees a lock however a program ends, so the radio can't stay on by mistake. After the connection it runs
`bird-scope hook wifi` and then `bird-scope hook online` for apps [that asked for it](APPS.md#hooks). It waits for the online ones only.
Before the network goes down, on every path, it runs `bird-scope hook stop wifi`.
C programs use [bird-online.h](../tools/phone/bird-online.h).

`form` is for a program that already owns the panel, such as [game notes](../apps/notes/README.md) over a paused game. It prints
`page HOST CODE open|locked` for each new code, `phone` when a phone has opened the form, and `answers` followed by a line for each
field. Closing its input ends it. A form with an `again` line stays on the same code and takes one answer after
another, and the page offers the next.

A form is one line for each field, tabs between:

```
title	Sign in to your server
note	Text above the fields
error	Why it is asked again
link	https://example.org/help	Where to find it
text	name	Label	what stands in it already
secret	password	Label
choice	kind	Label	one|two
```

Up to 16 fields. The answers come back as `name TAB value`. Wi-Fi stays 5 seconds longer for what they are for.

## Checked so far, on a computer

| Test | |
| --- | --- |
| `test-file-transfer.py` | 237 checks: who gets in, what may be written, a cut at every step |
| `test-file-transfer-page.py` | 46 dropped files, on the page (needs node) and on the handheld's side. ZIPs with deflate, stored and 64-bit |
| `test-files.py` | 76 checks: each job, stopping, downloads, a damaged ZIP, the screen |
| `test-bird-phone.py` | 40 checks: Wi-Fi on once for any number of jobs, and off however they end |

By hand: the whole path in a real browser over loopback, and the AArch64 programs under qemu. No speed was measured that says anything
about a handheld.

## On a handheld

T1 to T8, when a unit is free. None is installed.

1. **T1 Speed**, in one room: 700 MB, and a port of 2,000 small files, from a phone and a computer.
2. **T2 Wi-Fi**: time from the row to the QR code. After B the radio is off and `/run/bird/network-request` is gone.
3. **T3 A real power cut** while a game, a port and a save are replaced. The old or the new file is there, whole, never half, and a save always has its old one.
4. **T4 exFAT**: a rename to another spelling of the same name, and a 5 GB file.
5. **T5** The QR code scans from an iPhone and an Android phone. The page works in Safari, Chrome and Firefox.
6. **T6** The lid closed and the network lost during a transfer: it goes on or says so, and nothing half is left.
7. **T7** The new games are in the menu after B. Nothing is read again if nothing changed.
8. **T8 Files**: B stops a 2 GB copy at once, and holding down in a folder of 2,000 files feels smooth.
