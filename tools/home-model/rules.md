# Rules and examples

Each row has one [Blood example](model_tests.blood) with the same number.

## Which tiles appear

| Example | What happens | Where |
| --- | --- | --- |
| H01 | With no saved list the launcher uses Play, Listen, Read, Watch, Create, Tools, Recent, Manage and Quit, in that order. | [bird-menu-tree.h][tree] `read_home_tiles` |
| H02 | A usable list on the card supplies the whole order. It holds 2 to 18 distinct tiles including Manage and Quit. A system or game carries its own address and name. | [bird-menu-tree.h][tree] `read_menu_from_card`, `read_home_tiles`, `tiles_are_valid`<br>[bird-home.h][home] `write_home` |
| H03 | If Create or Tools has nothing to open, Home skips that tile when it draws the rows. Its place in the list is kept. | [bird-menu-tree.h][tree] `menu_page_rows`, `menu_node_leads_somewhere` |
| H04 | A root with a tile belongs to Home. Without a tile, Favorites and Collections belong to Play. The other roots go under Manage. Empty pages can still be hidden. | [bird-menu-tree.h][tree] `root_has_no_tile`, `menu_parent`, `menu_page_rows` |

## Y and the Home row

| Example | What happens | Where |
| --- | --- | --- |
| H05 | A menu lock keeps Y from opening Add to. | [bird-launcher.c][launcher] `handle_event`, `selected_can_go_home`, `selected_can_be_favorite` |
| H06 | Y needs both storage and Favorites ready. Until then the launcher shows a waiting message and stays where it is. | [bird-launcher.c][launcher] `press_add`, `open_add` |
| H07 | When there is room, Home accepts roots and anything eligible for Favorites, including games, systems, media, albums, apps and places. A setting has no Home choice. | [bird-home.h][home] `item_can_be_home`, `add_home_rows`<br>[bird-launcher.c][launcher] `item_can_be_favorite` |
| H08 | On an ordinary Home tile, Y puts Move first and the checked Home row next. Away from Home the Home choice comes last. | [bird-launcher.c][launcher] `open_add`<br>[bird-home.h][home] `add_home_rows`, `add_item_on_row`, `add_row_is_member` |
| H09 | Manage and Quit have Move but no row for taking them off Home. | [bird-home.h][home] `add_home_rows` |
| H10 | B or another Y closes Add to and restores the row beneath it. | [bird-launcher.c][launcher] `handle_back`, `handle_event`, `close_add` |
| H11 | A on an unchecked Home row inserts the tile immediately before Manage, wherever Manage is now. The launcher writes the list and reads it back. | [bird-launcher.c][launcher] `choose_home`<br>[bird-home.h][home] `change_home`, `write_home`<br>[bird-menu-tree.h][tree] `read_home_tiles` |
| H12 | An item already on Home is recognized by its address, even in a different list. Choosing the checked Home row removes that tile and closes the gap. | [bird-launcher.c][launcher] `item_line`<br>[bird-home.h][home] `home_place_of`, `add_row_is_member`, `change_home` |
| H13 | After removal from Home, selection stays on the same visible row if that row still exists. | [bird-launcher.c][launcher] `choose_home`<br>[bird-menu-tree.h][tree] `menu_page_rows` |
| H14 | If the removed tile was last, the new last tile is selected. | [bird-launcher.c][launcher] `choose_home` |
| H15 | If the new list cannot be saved, the launcher returns to the old list and says it was not saved. | [bird-home.h][home] `write_home`, `change_home`<br>[bird-launcher.c][launcher] `choose_home` |

## Moving tiles

| Example | What happens | Where |
| --- | --- | --- |
| H16 | Y followed by Move picks up the selected tile immediately and keeps a copy of the old order. | [bird-launcher.c][launcher] `choose_home`<br>[bird-move.h][move] `move_start`, `move_pick` |
| H17 | While a tile is held it follows the selection. The tiles in between slide along to fill the gap. The card still has the earlier order. | [bird-move.h][move] `move_input`, `move_shift`, `move_light` |
| H18 | The destination counts visible rows across pages. The launcher finds those rows in the full list before sliding the tiles, including hidden ones. | [bird-move.h][move] `move_index`, `move_shift`<br>[bird-menu-tree.h][tree] `menu_page_rows` |
| H19 | A on a different row writes the new order. A move begun with Y ends there. | [bird-move.h][move] `move_input`, `move_save`<br>[bird-home.h][home] `write_home` |
| H20 | If the tile is put down on its starting row, the launcher skips the write. | [bird-move.h][move] `move_input` |
| H21 | B while holding restores the old order and selects the starting row. A move begun with Y ends there too. | [bird-move.h][move] `move_input`, `move_put_back`, `move_light` |
| H22 | Manage → Appearance → Home tiles starts with nothing picked up. Move the selection, then press A to pick up that tile. | [bird-launcher.c][launcher] `select_current`<br>[bird-move.h][move] `move_start`, `move_input`, `move_pick` |
| H23 | In this mode A or B while holding returns to arranging. Each pickup remembers the latest order. B with empty hands goes back to Appearance. | [bird-move.h][move] `move_input`, `move_pick`, `move_put_back` |
| H24 | If a changed order cannot be written, the previous order returns and the launcher says it was not saved. | [bird-move.h][move] `move_input`, `move_save`, `move_put_back` |
| H25 | Leaving the view while carrying a tile puts it back and ends arranging. Changing catalogs also ends the move before the item numbers change. | [bird-move.h][move] `move_still`, `move_end`, `move_put_back`<br>[bird-launcher.c][launcher] `adopt_card_catalog_after_storage`, `refresh_card_catalog` |
| H26 | A tile whose game or system has gone keeps its name. Y offers Move and Home, so it can be taken off. | [bird-launcher.c][launcher] `selected_can_go_home`, `item_on_row`, `open_add` |
| H27 | A Home made from the card's games or systems is an order like any other. Adding, removing or moving a tile saves what was on the screen, and that is Home from then on. If that can't be saved, Home stays the made one. | [bird-home-style.h][style] `menu_home_style`<br>[bird-home.h][home] `write_home` |

[tree]: ../../launcher/bird-menu-tree.h
[home]: ../../launcher/bird-home.h
[style]: ../../launcher/bird-home-style.h
[launcher]: ../../launcher/bird-launcher.c
[move]: ../../launcher/bird-move.h
