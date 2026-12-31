# Battery history

What is left, the last day as a graph, and how long a full charge lasts in each game.
**Settings > Battery > History** once the app is added.

State: the [app recipe](build.sh) builds the Battery history UI. It needs
the base change that writes the battery journal, which landed on main after
build 19. [Native display tests](../../kernel/rocknix/tests/test-battery-screen-size.py)
and [isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-battery-first-picture-budgets.py)
cover 720 x 480, 640 x 480 and 720 x 720; the
[ordinary estimate test](../../kernel/rocknix/tests/test-battery-estimates-ordinary.py)
uses fictional gauge samples. None establishes device battery life or an installed-image result.

| Page (L1, R1) | Shows |
| --- | --- |
| Battery | The charge now, what is left if you play and in the menu, and what was lost asleep |
| The last day | The percent over 24 hours: on battery, on the cable, asleep |
| A full charge lasts | Each game with enough measured, the thirstiest first |

## How honest it can be

The power chip can't measure the current drawn from the battery ([idle power](../../docs/IDLE_POWER.md)). All there is are
the gauge's whole percents and the clock. So:

- What is left is a **range**: the last six hours of that kind of use, give or take two percent of gauge steps.
- Nothing is estimated from less than 5 percent and 20 minutes.
- A game's figure is a full charge at the rate it showed, rounded to half hours. A short history of a game is rough.
- Sleep is shown as measured, percent lost in hours, not turned into a rate.
- The gauge itself can be off, above all on a young history. Nothing here corrects it.

## The journal

`Bird/state/battery-log`, written only while this app is installed (`use battery-log`):

```text
<a|s|w> <boot> <seconds since boot> <clock> <percent> <d on battery|c on a cable>
```

`bird-powerstate` writes `a` when the percent moves or the cable comes or goes, and `bird-standby` writes `s` and `w`
around sleep. No wakeup, timer or process is added. Games come from the [playtime journal](../../docs/PLAYTIME.md)
(`use play-log`). The app keeps the newer half once the file passes 256 KB.

## Cost

Without the app: one failed open at sleep, wake and each percent, as before. With it: the installed list is read and one
short line appended at those moments.

The line in the menu and in a game ([MENU](../../docs/MENU.md#time-left)) is birdOS's own and needs no app. It follows
a longer memory than this app's estimate, so the two can differ a little.

After adding up the history, the app drops the individual game sessions and the older part of the graph.
Only the battery page checks the gauge once a minute. The other two pages wait for a button.

## On a handheld

- **H1** Play ten minutes unplugged, sleep five, plug in: the journal has `a` lines as the percent falls, an `s` and a `w`,
  and a `c` line at the cable.
- **H2** After an hour of play the estimate appears. Compare it with what the battery then really lasts.
- **H3** The graph matches what was done, and each page reads well on the panel.
