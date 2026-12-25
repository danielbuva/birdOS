// SPDX-License-Identifier: GPL-2.0-or-later
/* GTK for recomps that link it only to let the player pick a file. gtk_init_check says that there
 * is no GTK, and a window asked for anyway reads as cancelled. build.sh gives the same file every
 * name they ask for. */
#define NONE(name) long name(void); long name(void) { return 0; }
NONE(g_free) NONE(g_signal_connect_data) NONE(g_signal_handler_disconnect) NONE(g_slist_free)
NONE(g_slist_length) NONE(g_slist_nth_data) NONE(g_type_check_instance_cast)
NONE(g_type_check_instance_is_a) NONE(gdk_window_get_events) NONE(gdk_window_set_events)
NONE(gdk_x11_display_get_type) NONE(gdk_x11_get_server_time) NONE(gtk_dialog_add_button)
NONE(gtk_dialog_get_type) NONE(gtk_dialog_run) NONE(gtk_events_pending)
NONE(gtk_file_chooser_add_filter) NONE(gtk_file_chooser_dialog_new)
NONE(gtk_file_chooser_get_current_name) NONE(gtk_file_chooser_get_filename)
NONE(gtk_file_chooser_get_filenames) NONE(gtk_file_chooser_get_filter)
NONE(gtk_file_chooser_get_type) NONE(gtk_file_chooser_set_current_folder)
NONE(gtk_file_chooser_set_current_name) NONE(gtk_file_chooser_set_do_overwrite_confirmation)
NONE(gtk_file_chooser_set_select_multiple) NONE(gtk_file_filter_add_pattern)
NONE(gtk_file_filter_new) NONE(gtk_file_filter_set_name) NONE(gtk_init_check)
NONE(gtk_main_iteration) NONE(gtk_widget_destroy) NONE(gtk_widget_get_display)
NONE(gtk_widget_get_type) NONE(gtk_widget_get_window) NONE(gtk_widget_show_all)
NONE(gtk_window_get_type) NONE(gtk_window_present_with_time)
