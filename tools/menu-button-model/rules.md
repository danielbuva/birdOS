# Rules and examples

Each row has one [Blood example](model_tests.blood) with the same number.

## At the launcher

| Example | What happens | Where |
| --- | --- | --- |
| M01 | Press Menu to prepare the quick panel off screen. Release it alone within 500 ms to show it. | [bird-launcher.c][launcher] `handle_batched_input_event`<br>[bird-quick.h][quick] `quick_open`, `quick_present` |
| M02 | Hold past 500 ms and release without opening a panel or asking for a game menu. | [bird-launcher.c][launcher] `handle_batched_input_event`<br>[bird-fixed-controls.c][controls] `handle_menu` |
| M03 | Pressing another button while holding Menu cancels the tap. The other button still goes to its handler. | [bird-launcher.c][launcher] `handle_batched_input_event`<br>[bird-quick.h][quick] `menu_cancel`<br>[bird-fixed-controls.c][controls] `handle_gamepad`, `handle_with_menu` |
| M04 | With the screensaver picture up, the press dismisses it. Releasing Menu opens nothing. | [bird-launcher.c][launcher] `handle_batched_input_event`, `dispatch_input_event` |
| M05 | Normally a second tap or B closes the panel. | [bird-quick.h][quick] `quick_press` |
| M06 | With the trial on, a second tap can open Recent. Its press must fall within 400 ms of preparing the panel. The release can come later. | [bird-quick.h][quick] `quick_open`, `quick_twice`<br>[bird-launcher.c][launcher] `handle_batched_input_event` |
| M07 | Recent can open before the card is ready. Kids, an already open Recent or a loaded list with no visible entries leave the second tap to close the panel. | [bird-quick.h][quick] `quick_twice`, `quick_press`<br>[bird-launcher.c][launcher] `recent_shown` |

## In games and apps

| Example | What happens | Where |
| --- | --- | --- |
| M08 | A short tap asks RetroArch or the kiosk to open the menu on release. The host opens it separately. | [bird-fixed-controls.c][controls] `handle_menu`, `open_menu`<br>[bird-menu.h][ra] `bird_menu_open`<br>[bird-kiosk.c][kiosk] `game_menu_open` |
| M09 | If Start or Select was already down, Menu does not start an isolated game tap. | [bird-fixed-controls.c][controls] `handle_menu` |
| M10 | The kit reports press and release together on a tap of at most 500 ms. Another held or newly pressed pad button, or a volume press during the tap, cancels it. | [bird-kit.c][kit] `menu_button`, `set_button`, `volume_pressed` |
| M11 | Menu or B returns to play from the in-game menu unless Menu selects the switcher. | [game-menu.c][menu] `main`<br>[bird-kit.c][kit] `pad_event`, `menu_button` |
| M12 | With the trial on, a second Menu press less than 350 ms after the first release writes a timestamp if fixed controls still hear it. The opening menu consumes it and shows cards when available. | [bird-fixed-controls.c][controls] `handle_menu`, `say_twice`<br>[switcher.h][cards] `told_twice`, `read_cards`<br>[game-menu.c][menu] `main` |
| M13 | If no word arrived at opening, the ordinary game menu checks again after 300 ms. Reading removes the word. It counts for up to two seconds. | [game-menu.c][menu] `main`<br>[switcher.h][cards] `told_twice` |
| M14 | Once the menu hears the tap itself, it uses the press time. Less than 300 ms after opening and an available list give cards. Otherwise the tap closes the menu. | [bird-kit.c][kit] `kit_menu_at`<br>[game-menu.c][menu] `main`<br>[switcher.h][cards] `read_cards`<br>[bird-switch.h][sw] `switch_list`, `switch_ready` |
| M15 | Left and Right choose a card. A asks to switch. B or Menu stays in the current game. | [switcher.h][cards] `switcher`, `go_to` |
| M26 | In RetroArch the menu is drawn, unseen, while Menu is down alone. Released within 500 ms it is shown at once. Another button, a volume press or a longer hold makes RetroArch forget it, before the button does what it does. | [bird-fixed-controls.c][controls] `menu_ready`, `menu_not_alone`, `menu_now`<br>[bird-menu.h][ra] `bird_menu_prepare`, `bird_menu_waits`, `bird_menu_drop` |
| M27 | Nothing is drawn ahead in a kiosk game, or when Start, Select or the switcher has the press. | [bird-fixed-controls.c][controls] `handle_menu`, `menu_ready` |

## Hold Menu and press another button

| Example | What happens | Where |
| --- | --- | --- |
| M16 | Volume up or down steps the screen brightness once and cancels the tap. Fixed controls check the actual Menu key even when an app has the pad. | [bird-fixed-controls.c][controls] `handle_volume`, `menu_down`, `run_brightness`<br>[bird-level.h][level] `level_show` |
| M17 | Y asks the host for the game guide. Releasing Menu sends no second request. | [bird-fixed-controls.c][controls] `handle_with_menu`, `open_menu` |
| M18 | B asks to keep the last 30 seconds if the recording ring existed when Menu went down. | [bird-fixed-controls.c][controls] `handle_menu`, `handle_with_menu`, `run_clip` |
| M19 | R3 and L3 ask RetroArch to zoom in and out. The D-pad sends a direction. These commands go only to RetroArch. | [bird-fixed-controls.c][controls] `handle_with_menu`, `send_zoom` |
| M20 | RetroArch's usual L1 and R1 load and save a state. L2 rewinds and R2 toggles fast forward. | [bird-session.h][hot] `bird_pad_choices` |
| M21 | The H700 profile binds A to pause, or with a [video window](../../docs/PIP.md) open A gives it the buttons. Start requests quit. X makes the D-pad the left stick and back, in every game, and is no longer RetroArch's menu. | [h700-pad.py][pad] `generate`<br>[bird-session.h][hot] `bird_pad_choices`<br>[bird-fixed-controls.c][controls] `handle_with_menu`, `change_dpad`, `move_video` |
| M22 | With the trial on, Select starts one chooser per Menu hold if Start is up and another game is available. Further Select presses advance it. Release Menu to request the choice. | [bird-fixed-controls.c][controls] `handle_gamepad`, `run_switch`<br>[bird-switch.h][sw] `switch_ready`, `switch_game`, `switch_wait` |
| M23 | B, Start, waiting ten seconds or releasing on the current game keeps the game. The separate Start hotkey can still fire. | [bird-switch.h][sw] `switch_wait`, `switch_game`<br>[bird-session.h][hot] `bird_pad_choices` |
| M24 | Select and Start request exit. With Menu held they request recovery once. Releasing Menu while the pair stays down sends no extra exit. A screen of our own leaves by itself with the two, but not the in-game menu, where they are Quit. | [bird-fixed-controls.c][controls] `update_exit_combo`, `run_emergency`<br>[bird-kit.c][kit] `pad_event`, `kit_keep_pair` |
| M25 | In mpv, press L1 or R1 for video brightness, Left or Right for contrast, Down or Up for saturation. The first of each pair lowers it. | [bird-mpv-controls.c][mpv] `handle_gamepad`, `handle_shoulder`, `handle_picture_dpad` |
| M28 | On the RG35XX SP, **M + X** sets a [global choice](../../docs/DPAD_STICK.md) and consumes the tap. The launcher, kit and video controls keep their arrows. The game, game menu and focused video window use the live mode. A tap of M alone leaves the focused window. | [launcher][launcher] `handle_batched_input_event`, [kit][kit] `pad_event`, [game menu][menu] `dpad_chord`, [controls][controls] `change_dpad`, [video window](../../tools/pip/bird-pip.c) `pressed`, `device_read`, [choice](../../launcher/bird-dpad-mode.h) `pad_update` |

[launcher]: ../../launcher/bird-launcher.c
[quick]: ../../launcher/bird-quick.h
[controls]: ../../kernel/rocknix/stock-root/bird-fixed-controls.c
[ra]: ../../tools/system/bird-menu.h
[kiosk]: ../../kernel/rocknix/stock-root/bird-kiosk.c
[kit]: ../../apps/kit/bird-kit.c
[menu]: ../../apps/game-menu/game-menu.c
[cards]: ../../apps/game-menu/switcher.h
[sw]: ../../tools/system/bird-switch.h
[level]: ../../launcher/bird-level.h
[hot]: ../../tools/system/bird-session.h
[pad]: ../../tools/system/h700-pad.py
[mpv]: ../../kernel/rocknix/stock-root/bird-mpv-controls.c
