# Rules and examples

Each row has one [Blood example](model_tests.blood) with the same number.

## Starting

| Example | What happens | Where |
| --- | --- | --- |
| P01 | Writers add lines only when an installed app requests `play-log`. That request also leaves the first game to the supervisor so it can record the start. | [supervisor.sh][supervisor] `read_apps`, `play_enabled`, `play_note`<br>[bird-playlog.h][plog] `pl_wanted`, `bird_playlog`<br>[bird-first.h][first] `first_plain` |
| P02 | Screen time begins at uptime zero. Time spent awake in the menu before the first game counts too. | [playtime.c][play] `read_now`, `add_boot`, `awake`, `account` |
| P03 | If the screen limit refuses a launch, the supervisor returns before writing a start. | [supervisor.sh][supervisor] `run_content`, `play_limit_begin`<br>[bird-playlimit.c][limit] `gate` |
| P04 | The supervisor writes `g` with the address before handing the request to the runner. Play begins at that timestamp, including the wait for the first picture. | [supervisor.sh][supervisor] `run_content`, `play_note`<br>[playtime.c][play] `add_boot` |
| P05 | A start counts as play when its address begins with `/storage/roms/`. This includes a port there. The PortMaster tool itself has the address `app:portmaster`. | [supervisor.sh][supervisor] `run_content`<br>[playtime.c][play] `add_boot` |
| P06 | Media outside that path can have a `g` without any play time. An ordinary app contributes only screen time. Moonlight also goes through the screen limit check. | [supervisor.sh][supervisor] `run_content`, `run_app`<br>[playtime.c][play] `add_boot` |
| P07 | A `u` names the player for just the next `g`. Without it the first player gets that start. Game records use the person and address together. The handheld's screen time is shared. | [supervisor.sh][supervisor] `play_note`<br>[playtime.c][play] `add_boot`, `read_now`, `report`<br>[past.h][past] `mine` |

## While something is open

| Example | What happens | Where |
| --- | --- | --- |
| P08 | The in-game menu can pause the game itself. It leaves the same journal session open, so its awake seconds count as play. | [game-menu.c][menu] `listen_to_host`, `go_on`<br>[supervisor.sh][supervisor] `run_content`<br>[playtime.c][play] `add_boot`, `awake` |
| P09 | Standby writes `s` after turning off the screen. Both counts pause. If there is no wake yet, the entire interval since `s` is excluded. | [bird-standby.c][standby] `standby`<br>[playtime.c][play] `add_boot`, `awake` |
| P10 | After restoration `w` ends the sleep interval. An open game carries on counting without another start. | [bird-standby.c][standby] `main`, `resume`<br>[playtime.c][play] `add_boot`, `awake` |
| P11 | The screen-off interval also starts with `s` when music keeps playing. It contributes neither play nor screen time. | [bird-standby.c][standby] `standby`, `play_on`<br>[playtime.c][play] `add_boot`, `awake` |
| P12 | An exit during sleep closes the game. Waking adds screen time again and leaves that session closed. | [playtime.c][play] `add_boot`, `awake` |
| P13 | The time-up notice itself leaves the session running. If the watcher later requests sleep, counting pauses when standby records it. | [bird-playlimit.c][limit] `watch`, `sleep_now`<br>[bird-standby.c][standby] `standby`<br>[playtime.c][play] `add_boot` |

## Stopping

| Example | What happens | Where |
| --- | --- | --- |
| P14 | After the runner returns, the supervisor waits for content cleanup and writes `e` with the exit status. The game stops counting there. Screen time continues. | [supervisor.sh][supervisor] `run_content`, `wait_content_cleanup`, `play_note`<br>[playtime.c][play] `add_boot` |
| P15 | If a new `g` arrives with the previous session still open, the earlier session ends at that new start. | [playtime.c][play] `add_boot` |
| P16 | A change in the battery percentage or discharge status can add an `a` timestamp. It leaves the open game alone. | [bird-powerstate.c][power] `refresh_power_state`<br>[bird-playlog.h][plog] `bird_playlog`<br>[playtime.c][play] `add_boot` |
| P17 | Power off and restart write `q`. When it is the boot's last entry it includes the time back in the menu after `e`. | [supervisor.sh][supervisor] `request_poweroff`, `request_reboot`, `play_note`<br>[playtime.c][play] `add_boot` |
| P18 | The running boot counts up to the current uptime. A finished boot reaches only its last recorded second, even if a game has no exit line. | [playtime.c][play] `read_now`, `collect`, `add_boot` |

## Which session, boot and day

| Example | What happens | Where |
| --- | --- | --- |
| P19 | Each counted start adds one session for that title. A known first or last time refers to the start, even if the game ended much later. | [playtime.c][play] `add_boot`, `title_of` |
| P20 | The reader groups lines by boot ID. Sleep intervals, open games and player marks belong only to their own boot. | [playtime.c][play] `add_boot`, `load_journal` |
| P21 | A boot without a clock reading of at least January 1, 2026 UTC still adds to totals. Its seconds have no calendar date. | [playtime.c][play] `add_boot`, `account` |
| P22 | The last believable time on a finished boot dates even the earlier records. Durations still come from uptime. | [playtime.c][play] `add_boot`, `awake`, `account` |
| P23 | For the current boot a believable clock reading taken now sets the dates for the whole boot. | [playtime.c][play] `read_now`, `add_boot` |
| P24 | The calendar splits awake seconds at local midnight. A game that spans two dates still has one start. | [playtime.c][play] `date_of`, `account`, `awake`, `add_boot` |
| P25 | Playtime adds the running boot in memory. It remembers the IDs of finished boots added to saved totals and skips those IDs on the next read. | [playtime.c][play] `collect`, `add_finished`, `folded`, `fold` |
| P26 | A clock of exactly January 1, 2026 UTC is the first one believed. An event that writes no line adds no time. | [playtime.c][play] `add_boot`, `read_now` |
| P27 | A line written while Playtime shortens the journal is kept once, also when its writer opened the old journal before the swap and writes after it. | [playtime.c][play] `fold`, `late_lines`<br>[supervisor.sh][supervisor] `play_note` |

[supervisor]: ../../kernel/rocknix/stock-root/supervisor.sh
[plog]: ../../launcher/bird-playlog.h
[first]: ../../tools/system/bird-first.h
[play]: ../../apps/playtime/playtime.c
[limit]: ../../tools/system/bird-playlimit.c
[past]: ../../apps/playtime/past.h
[menu]: ../../apps/game-menu/game-menu.c
[standby]: ../../tools/system/bird-standby.c
[power]: ../../launcher/bird-powerstate.c
