/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Native text canvas, used by the Vulkan window and ordinary display tests. */
static void draw_page(void)
{
    kit_open_inside_page(NULL, NULL, "VULKAN");
    kit_text_cut(24, 80, 400, 2, KIT_TEXT, chip_name);
    kit_text(24, 106, 2, KIT_QUIET, driver);
    kit_text_wrap(24, 180, 390, 2, KIT_TEXT, "For ports that need Vulkan. They find it from build 22 on.");
    kit_text_wrap(24, 250, 390, 2, KIT_QUIET, "This is an experiment. Some games will not start, or draw wrong pictures.");
    kit_help("A RUN THE CHECKS   B BACK");
}
