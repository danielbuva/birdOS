/* Ordinary About handoff on the existing fictional card. */
#define main recent_games_main
#include "recent-games-host.c"
#undef main
static void at_about(void)
{
    (void)go_to_menu_page(MENU_NODE_MANAGE_SYSTEM,MENU_NODE_MANAGE_SYSTEM_ABOUT);
    draw_interactive_screen();
    expect(selected_node()==MENU_NODE_MANAGE_SYSTEM_ABOUT,"About row");
}
static void old_about_page(void)
{
    (void)go_to_menu_page(MENU_NODE_MANAGE_SYSTEM_ABOUT,MENU_NODE_MANAGE_SYSTEM_ABOUT_VERSION);
    draw_interactive_screen();
    shot("previous-about-page");
}
int main(void)
{
    card=shared_memory(sizeof(*card));
    if (!card) return 1;
    new_card();
    scenario="About handoff";
    RUN(ACTION_ABOUT,{6000,at_about},{6001,press_a});
    restart();
    scenario="preserved direct license route and legacy page";
    RUN(ACTION_LICENSES,{6000,old_about_page},{6001,at_licenses},{6002,press_a});
    printf("PASS current About and preserved licenses routes\n");
    return 0;
}
