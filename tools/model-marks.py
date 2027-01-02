#!/usr/bin/env python3
"""Which Blood models describe code that has changed since?

usage: model-marks.py               list the changed pieces of each model
       model-marks.py --mark MODEL  the model now follows the code: note it

The models are written by hand. Each names the code it describes, below, and
its marks.txt holds a hash of every piece. A change there means: read it, put
it into the model, run the model and its replay, then --mark it. A side check
like the models: nothing in birdOS builds with it.
"""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/start-model"))
import gen  # noqa: E402

SYSTEM, PROVISION = "tools/system/", "kernel/rocknix/provision/"
CONTROLS = "kernel/rocknix/stock-root/bird-fixed-controls.c"
# file: kind of piece, names. f C function, s shell function, p Python function, g Go function, h heading of a page, a the whole file.
MODELS = {
    "tools/save-model": {
        SYSTEM + "bird-pair.patch": ("a", ""),
        SYSTEM + "bird-kept.h": ("a", ""),
        SYSTEM + "bird-pair.h": ("f", """bird_ram_read bird_ram_write bird_ram_held bird_ram_retry bird_autosave_restart
            bird_record_capture bird_record_publish bird_state_slot
            bird_keep_slot bird_record_commit bird_pair_check bird_pair_loaded bird_slot_begin bird_slot_end bird_held_take
            bird_place_name bird_place_write bird_pause_room bird_keep_save bird_keep_replaced bird_game_saves bird_game_save_apply bird_replaces bird_keeper_copy bird_slot_restored bird_slot_was_held"""),
        SYSTEM + "bird-close.h": ("f", "bird_save_start bird_claim_supersede bird_save_finish bird_rescue"),
        SYSTEM + "bird-handover.h": ("f", """bird_claim_find bird_state_settle bird_state_open bird_record_handover bird_state_refused
            bird_job_run bird_write_save"""),
        SYSTEM + "bird-resume.h": ("f", "bird_resume_keep bird_resume_apply"),
        SYSTEM + "bird-adopt.h": ("f", "saves_quiet"),
        SYSTEM + "bird-owner.h": ("f", "gone game_facts note_at note_read owner_tag copy_saves copy_place own_place others_hold keep_was settle_saves owned_saves settled last_here"),
        SYSTEM + "bird-carry.c": ("f", """main settle has_some who_had_it on_its_way resume_knows_more look_cd half_synced convert carry
            unfinished keep resume_aside"""),
        SYSTEM + "bird-carry.h": ("f", "carried carry_command"),
        "tools/apps/sync/sync_spare.py": ("p", "older know"),
        "tools/apps/sync/sync_engine.py": ("p", """decide earlier older agree playing replace place settle finish unfinished begun
            set_aside alike note_newer cd_memory fetch send answer"""),
        "apps/player/play-saves.h": ("f", "battery_copy battery_write battery_join battery_start battery_step battery_menu command_event resume_begin state_load saves_close"),
        SYSTEM + "bird-save-queue.h": ("f", "next_save write_save claim_part claim_target newest_claim requeue requeue_failed any_refused nobody_plays drain_saves"),
        SYSTEM + "bird-save.h": ("f", "bird_ram_repeats bird_save_room bird_save_begin bird_save_chunk bird_save_finish_stream bird_save_publish"),
        SYSTEM + "bird-room.h": ("a", ""),
        SYSTEM + "exfat-deleted-name.patch": ("a", ""),
        SYSTEM + "bird-handover.patch": ("a", ""),
        SYSTEM + "ext4-closed-list.patch": ("a", ""),
        SYSTEM + "ext4-late-super.patch": ("a", ""),
        SYSTEM + "bird-run.h": ("f", "drop_claim recover"),
        "kernel/rocknix/stock-root/supervisor.sh": ("s", """claim_running card_work claim_settled game_refused_once
            select_shutdown_mode finish_saves use_start_look close_game request_reboot request_poweroff player_enter player_may_start
            run_players"""),
        SYSTEM + "bird-players.c": ("f", """uncover nobody in_place after_the_writer cover put_in_place chosen enter only_for_rescue saves_waiting saves_finished
            change_to"""),
        "tools/system/check-claims-psp.cpp": ("a", ""),
    },
    "tools/power-model": {
        SYSTEM + "bird-standby.c": ("f", """hdmi hear waking held play_on stay_awake stay_on protected saves_complete poweroff standby sound_away pause_app resume_app
            restore resume main charging forget_asked unsaid keep_saves"""),
        SYSTEM + "bird-deep.h": ("f", "deep_allowed deep_unwatched deep_sleep"),
        SYSTEM + "bird-dev.c": ("f", "picture_moved"),
        CONTROLS: ("f", """run_suspend queue_power_suspend queue_lid_suspend handle_power process_power_hold handle_lid
            process_resume_transition process_boot_lid"""),
        "launcher/bird-powerstate.c": ("f", """charger_control update_charger lower_charge_voltage restore_charge_voltage
            charge_stop charge_tick mark_empty say_empty look_for_empty"""),
        "launcher/bird-battery-empty.h": ("a", ""),
        "launcher/bird-launcher.c": ("f", """light_menu notice_menu_light open_menu_dim plan_menu_sleep menu_sleep_due
            menu_dim_allowed dim_menu menu_dim_poll_timeout service_menu_dim note_menu_input"""),
    },
    "tools/converter-model": {
        "converter/convert.go": ("g", "recoveryMark inspect whose cutShort mark finish writeBird putBack runOn runUnsaved goBackOn saveNow"),
        "converter/backup.go": ("g", "makeBackup verify"),
        "converter/flash.go": ("g", "snapshot clearHeaders writeImage"),
        "converter/carry.go": ("g", "carryOn checkTransfer restoreData"),
        "converter/recovery.go": ("g", "recordBackup recorded suggestions otherRecords"),
        "converter/move.go": ("g", "moveOff moveChecked moveOn from moveTo sameCard sameNumbers"),
    },
    "tools/update-model": {
        PROVISION + "offline.py": ("p", """half_deleted sync_volume erase drop put_over exchange tidy tidy_themes ready clear
            publish retire installed_build publish_description select_build install_build accept_build revert_build
            repair_build start_file fits_screen"""),
        PROVISION + "handheld.py": ("p", "settle offer clear_strays apply run"),
        "bird-update.py": ("p", "receive device"),
        "launcher/bird-rescue.c": ("a", ""),
    },
    "tools/sound-model": {
        SYSTEM + "early-onward.c": ("f", "click"),
        "kernel/rocknix/stock-root/bird-hand-over.c": ("f", "hand_over"),
        "kernel/rocknix/stock-root/bird-click.c": ("f", "sound_open codec claim_codec listen play run_clicks click_main"),
        SYSTEM + "bird-chime.c": ("f", "keep_level note_level apply heard on_datagram on_run_changed on_second_look take_socket"),
        SYSTEM + "bird-audio.c": ("f", "choose_profile level_routes codec_done wait_for_codec find_cards tv_check hdmi_event hdmi_watch place_stream node_available"),
        SYSTEM + "h700-tv.patch": ("a", ""),
        SYSTEM + "bird-gain.c": ("f", "current allowed apply main"),
        SYSTEM + "bird-standby.c": ("f", "mute unmute restore sound_away pause_app"),
        "apps/player/play-sound.h": ("f", "sound_hold sound_let_go"),
        "apps/player/bird-play.c": ("f", "menu_input commands"),
        SYSTEM + "bird-amp.h": ("f", "amp_off amp_back"),
    },
    "tools/game-model": {
        "apps/kit/bird-kit.c": ("f", "try_grab fill_queue in_standby"),
        SYSTEM + "bird-run.h": ("f", "wait_empty clip_start clip_gone clip_stop run_game"),
        SYSTEM + "bird-switch.h": ("f", "switch_limit confirm_switch"),
        SYSTEM + "bird-behind.h": ("f", "menu_first_ask menu_first closing_publish computes behind_look behind_end take_over closed closes_behind"),
        SYSTEM + "bird-scope.c": ("f", "see_out"),
        "launcher/bird-closing.h": ("f", "closing_there closing_holds closing_moved closing_service"),
        SYSTEM + "bird-save-queue.h": ("f", "write_films start_saves"),
        SYSTEM + "bird-clip-save.c": ("f", "leave_game list_clip main"),
        SYSTEM + "bird-players.c": ("f", "stop_films change_to"),
        SYSTEM + "bird-menu.h": ("f", """bird_pip_sound bird_pip_reap bird_pip_open_now bird_pip_start bird_pip_focus bird_menu_run bird_menu_asked bird_menu_open
            command_bird_menu bird_menu_waits bird_menu_early_end bird_menu_early_forget bird_menu_drop bird_menu_early_can bird_menu_prepare bird_menu_early_take"""),
        "tools/pip/bird-pip.c": ("f", "device_read forget_sticks stick_move main"),
        "kernel/rocknix/stock-root/bird-kiosk.c": ("f", "game_menu_open"),
        "kernel/rocknix/stock-root/supervisor.sh": ("s", "run_games take_switch run_players run_together tidy_link closing_wait closing_watch close_game"),
        SYSTEM + "bird-linkd.c": ("f", "carry host knock find visible"),
        SYSTEM + "bird-link.sh": ("s", "saves_written resume_back session stop relay bt_wait"),
        "kernel/rocknix/stock-root/run-content.sh": ("s", "retroarch_netplay"),
    },
    "tools/loader-model": {
        "kernel/uboot-fast/jump/patches/card-session.patch": ("a", ""),
        "kernel/uboot-fast/jump/patches/safe.patch": ("a", ""),
        "kernel/bird-boot/boot.c": ("f", "load start_linux form_take archive_only kernel_part card_ahead rest_read"),
        "kernel/bird-boot/lock.c": ("a", ""),
        "kernel/bird-boot/choice.c": ("a", ""),
        "kernel/bird-boot/agreement.h": ("a", ""),
        "kernel/bird-boot/step.c": ("a", ""),
        "kernel/bird-boot/card.c": ("f", "card_leave card_read_slowly"),
        "kernel/bird-boot/pair.c": ("a", ""),
        "kernel/bird-boot/frames.c": ("a", ""),
        "tools/system/bird-unfinished.h": ("a", ""),
        "kernel/bird-boot/unpack.c": ("f", "unpack_begin unpack"),
        "kernel/bird-boot/halves.h": ("a", ""),
        "kernel/bird-boot/start.S": ("a", ""),
        "tools/system/late-archive.patch": ("a", ""),
        "firmware/bird-uboot-flash.sh": ("a", ""),
        "docs/LOADER_LOCK.md": ("h", ["The agreement"]),
        PROVISION + "offline.py": ("p", "stay_on form_name try_whole"),
        PROVISION + "handheld.py": ("p", "settle_trial failed_tries arming"),
    },
    "tools/parts-model": {
        SYSTEM + "bird-part.h": ("f", "mount_archive part_mount part_ready"),
        SYSTEM + "bird-run.h": ("f", "show_parts attach_last"),
        SYSTEM + "bird-init.c": ("f", "unmount_packages detach_free_loops"),
        PROVISION + "offline.py": ("p", """closure wanted_packs note_choices only_build may_add delete_part add_parts erase publish install_build add_packs accept_build
            revert_build"""),
        PROVISION + "handheld.py": ("p", "settle missing_parts apply part detached let_go"),
        "launcher/bird-rescue.c": ("f", "packs_to_keep"),
    },
    "tools/backup-model": {
        "tools/apps/sync/sync_spare.py": ("p", "states stale back_up_states write_on_card missing_states bring_states"),
        "tools/apps/sync/sync_engine.py": ("p", "write_new sync_dir"),
    },
    "tools/grow-model": {
        "launcher/bird-grow.c": ("a", ""),
        "kernel/rocknix/stock-root/bird-card-mode.sh": ("s", "grow ask_screen consume"),
    },
    "tools/menu-button-model": {
        CONTROLS: ("f", """menu_ready menu_not_alone menu_now open_menu say_twice run_switch run_clip run_emergency clear_gamepad_state update_exit_combo handle_menu send_zoom change_dpad move_video
            handle_with_menu handle_gamepad menu_down handle_volume"""),
        "launcher/bird-quick.h": ("f", "quick_open quick_present quick_twice quick_press menu_cancel"),
        "launcher/bird-launcher.c": ("f", "handle_batched_input_event"),
        "launcher/bird-dpad-mode.h": ("f", "pad_choose pad_update pad_choice pad_unlocked"),
        "tools/pip/bird-pip.c": ("f", "pressed device_read"),
        "apps/kit/bird-kit.c": ("f", "menu_button set_button volume_pressed pad_event"),
        "apps/game-menu/switcher.h": ("f", "told_twice read_games read_cards switcher close_music go_to"),
        "apps/game-menu/game-menu.c": ("f", "main wait_for_now host_ready dpad_chord"),
        SYSTEM + "bird-switch.h": ("f", "switch_ready switch_wait switch_game"),
        SYSTEM + "bird-session.h": ("f", "bird_pad_choices"),
    },
    "tools/music-model": {
        SYSTEM + "bird-chime.c": ("f", """own_music stop_player close_stream on_song_room open_stream play_click on_presses pause_presses open_presses may_play on_idle rest_later apply heard on_datagram
            on_run_changed on_child on_context menu_runs chosen on_second_look take_socket main"""),
        "tools/music/bird-music.c": ("f", """settle load hold content message event watch_over keep keep_awake"""),
        SYSTEM + "bird-standby.c": ("f", "play_on standby restore"),
    },
    "tools/jobs-model": {
        SYSTEM + "bird-jobs.h": ("f", "job_read job_write job_drop jobs_scan job_run jobs_work jobs_rest jobs_menu jobs_again jobs_command"),
        "kernel/rocknix/stock-root/supervisor.sh": ("s", "jobs_stop jobs_allow jobs_start"),
        "launcher/bird-wifi-screen.h": ("f", "wifi_page_jobs"),
        SYSTEM + "bird-together.c": ("f", "jobs"),
        PROVISION + "wireless.py": ("p", "__init__ read_note take keep again download leave_job fetch_update"),
    },
    "tools/wifi-model": {
        "kernel/rocknix/stock-root/bird-network.sh": ("s", """wifi_start mark_held job_runs wifi_kept link_alone rest_radio network_turn network_turn_over wifi_want
            wifi_unwant wifi_release_kept wifi_start_over wifi_connect wifi_join"""),
        "kernel/rocknix/stock-root/supervisor.sh": ("s", "radio_free wifi_page_stop run_wifi"),
        SYSTEM + "bird-link.sh": ("s", "radio_up lan stop"),
        SYSTEM + "bird-wifi-rest.h": ("f", "wifi_radio_wanted"),
        "tools/phone/bird-phone.c": ("f", "network network_stop keep start_keeper online"),
        "launcher/bird-wifi-screen.h": ("f", "wifi_page_stop wifi_application"),
        "launcher/bird-wifi-page.h": ("f", "wifi_page_turn"),
        SYSTEM + "bird-together.c": ("f", "page radio_turn"),
    },
    "tools/home-model": {
        "launcher/bird-home.h": ("f", "home_place_of item_can_be_home write_home add_rows add_item_on_row add_row_is_member add_home_rows change_home"),
        "launcher/bird-home-style.h": ("f", "home_style_add menu_home_style"),
        "launcher/bird-move.h": ("f", "move_index move_count move_shift move_pick move_save move_put_back move_end move_start move_still move_input"),
        "launcher/bird-menu-tree.h": ("f", "root_has_no_tile menu_parent tiles_are_valid menu_node_leads_somewhere menu_page_rows read_home_tiles"),
        "launcher/bird-launcher.c": ("f", "item_can_be_favorite selected_can_be_favorite selected_can_go_home item_on_row open_add close_add choose_home"),
    },
    "tools/charging-model": {
        "launcher/bird-battery-policy.h": ("a", ""),
        "launcher/bird-powerstate.c": ("f", """refresh_power_state reload_settings healthy_supplies data_link healthy_input charger_detected disconnected
            cable_changed apply_input charger_control update_charger settings_changed lower_charge_voltage restore_charge_voltage
            charge_stop charge_tick power_event gauge_changed run"""),
        SYSTEM + "axp717-charge.h": ("f", "axp717_charge"),
    },
    "tools/playtime-model": {
        "apps/playtime/playtime.c": ("f", "read_now add_boot awake account date_of still_needed fold late_lines save_totals add_finished collect"),
        "launcher/bird-playlog.h": ("a", ""),
        "kernel/rocknix/stock-root/supervisor.sh": ("s", "play_note play_enabled"),
    },
    "tools/driver-model": {
        SYSTEM + "boot-order.patch": ("a", ""),
        SYSTEM + "uart-number.patch": ("a", ""),
        SYSTEM + "retry-early.patch": ("a", ""),
        SYSTEM + "driver-bits.patch": ("a", ""),
        SYSTEM + "quiet-retry.patch": ("a", ""),
    },
    "tools/kernel-split/model": {
        "docs/KERNEL_SPLIT.md": ("h", ["The changed design"]),
        "tools/system/kernel-split.patch": ("a", ""),
        "tools/system/card-find.patch": ("a", ""),
        "tools/system/card-kept.patch": ("a", ""),
        "tools/system/split-card-guard.patch": ("a", ""),
        "tools/system/split-card-count.patch": ("a", ""),
        "tools/system/split-card-close.patch": ("a", ""),
        "tools/system/card-1v8-split.patch": ("a", ""),
        "tools/system/middle-part.patch": ("a", ""),
        "tools/system/first-blocks-ready.patch": ("a", ""),
        "tools/system/files-ahead.patch": ("a", ""),
        "kernel/bird-boot/middle.h": ("a", ""),
        "kernel/bird-boot/boot.c": ("f", "tell_linux"),
    },
}


def piece(path, kind, name):
    if kind in "fa":
        return gen.piece(f"{path}:{name}", kind)
    body = gen.text(path)
    if kind == "s":
        found = re.search(rf"^{name}\(\) \{{.*?^\}}", body, re.M | re.S)
    elif kind == "g":
        found = re.search(rf"^func (?:\([^)]*\) )?{name}\(.*?^\}}", body, re.M | re.S)
    elif kind == "p":
        found = re.search(rf"^def {name}\(.*?(?=^[^\s#)]|\Z)", body, re.M | re.S) or \
            re.search(rf"^    def {name}\(.*?(?=^ {{0,4}}[^\s#)]|\Z)", body, re.M | re.S)    # of a class
    else:
        found = re.search(rf"^(#+) {re.escape(name)}\n.*?(?=^#{{1,2}} |\Z)", body, re.M | re.S)
    if not found:
        raise SystemExit(f"{path}: {name}")
    return found[0]


def marks(model):
    """Hash of every piece. None: it is no longer there."""
    out = {}
    for path, (kind, names) in MODELS[model].items():
        for name in (names.split() or [""]) if isinstance(names, str) else names:
            try:
                out[f"{path}:{name}".rstrip(":")] = hashlib.sha256(piece(path, kind, name).encode()).hexdigest()[:16]
            except (SystemExit, FileNotFoundError):
                out[f"{path}:{name}".rstrip(":")] = "gone"
    return out


def main():
    if sys.argv[1:2] == ["--mark"] and len(sys.argv) == 3:
        model = sys.argv[2].rstrip("/")
        if model == "tools/start-model":
            sys.exit("use gen.py, then gen.py --marks")
        now = marks(model)
        if gone := [k for k, v in now.items() if v == "gone"]:
            sys.exit("not found: " + ", ".join(gone))
        (ROOT / model / "marks.txt").write_text("".join(f"{v}  {k}\n" for k, v in now.items()))
        return 0
    if sys.argv[1:]:
        sys.exit(__doc__)
    stale = 0
    for model in MODELS:
        old = dict(reversed(line.split("  ", 1)) for line in (ROOT / model / "marks.txt").read_text().splitlines())
        current = marks(model)
        for k in sorted(old.keys() - current.keys()):
            print(f"{model}: unregistered recorded source: {k}")
            stale = 1
        for k, v in current.items():
            if old.get(k) != v or v == "gone":
                print(f"{model}: changed: {k}{' (gone)' if v == 'gone' else ''}")
                stale = 1
    sys.argv[1:] = ["--check"]
    print("tools/start-model:", "changed" if (start := gen.main()) else "current")
    return stale or start


if __name__ == "__main__":
    sys.exit(main())
