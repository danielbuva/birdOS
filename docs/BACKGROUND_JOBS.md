# Background jobs

Long work goes on behind the menu: an update's download, an app's own job. One at a time.

State: tested on a computer with real control groups. On no handheld, in no build.

## A job

One small file in `/storage/.config/bird-jobs/`: `update`, or `app-ID` for an app with an `on ID job - PROGRAM`
[hook](APPS.md#hooks). Whoever starts it writes one line, the program's argument, under a temporary name with a dot and
renames it. Removing the file cancels it.

The program prints `progress DONE TOTAL` as it goes. Exit 0: done. 75: try later, as with no connection. Anything else:
failed, and after three in a row it isn't tried again. A program that says nothing for 60 seconds is ended and tried later.
It may be killed at any moment, so it goes on from what is safely on the card.

## Who runs it

`bird-scope jobs run` ([bird-jobs.h](../tools/system/bird-jobs.h)), in a control group of its own at idle priority. It is
there only while a job can run. The supervisor starts it behind a menu that has drawn, five seconds later, when the folder
isn't empty. It goes on beside an app, unless that app wants Wi-Fi for itself or is the one whose job it is. A game, a port
and the Wi-Fi, Updates and Multiplayer screens end it and nothing waits: `/run/bird/jobs-may` is emptied and the group is killed. A runner that is only just starting has no group
yet, and looks at that file once it is in it. The [Wi-Fi and Multiplayer pages of the menu](MENU.md#pages-with-a-program-behind-them) do the same with
`bird-scope jobs rest`, and `bird-scope jobs again` as they are left: the menu stays, so no supervisor starts the runner after them.
`rest` keeps the release in `/run/bird/jobs-rest` for `again`. A stop before a game empties that file too, so a page's program
that is still ending then puts nothing back, and `again` does nothing without a menu. The supervisor writes `jobs-may` before it starts a menu, so a page that comes back
with that menu finds something to rest.

It holds Wi-Fi through `bird-phone online`, whose keeper leaves the group first, and a closed lid's screen lock in
`/run/bird/stay-awake-jobs`. That lock is held from the runner's first moment, so a lid shut right after a download was
started doesn't leave it to run asleep. It keeps only the download going: music that isn't allowed behind the lid rests,
and headphones pulled out silence what sounds, also an open app, without ending the download. The kernel lets go of both when it is killed. Under 15% and not charging it starts nothing.
`/run/bird/jobs` has a line for each job (name, state, percent), and a `change` event on the battery tells the menu to look.

## In the menu

- **Settings > Applications > Downloads** is there only while that file lists a job. It opens the list, with pause and
  cancel. The list is read when a page with the row is entered, so a row can come or go at the next visit.
- **In the top bar** an arrow shows while something is downloading, over a bar that fills by quarters. The menu looks
  when the runner's event comes. Looks whose bar is text, and looks without a status, show none.
- **"Download finished"** is said when an update has arrived ([the toast](MENU.md#the-toast)), and not at all with
  Settings > System > Notifications off.
- **Cost:** nothing before the first picture. With the battery reading, one more open of a file in memory, which
  isn't there until a job has run.
