/* Disposable measure-only fixture, includes existing production-source harness. */
#define main existing_launcher_fixture_main
#include "launcher-runtime-host.c"
#undef main

/* Trace PCs from nm. Separate process per action avoids cross-action state. */
__attribute__((noinline,used)) void measure_begin(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline,used)) void measure_end(void) { __asm__ volatile("" ::: "memory"); }

/* Enumerate the actual generated pages in this ordinary fixture, not text
 * parsed from the generator. A hidden page may resolve to its parent. */
static const char *page_key(u32 page) {
    return page == MENU_NODE_HOME ? "home" : menu_node[page].key;
}

/* Additional pages exist only with an app row. Use original fictional app
 * rows through the real parser; the fixture never opens any of them. */
static void optional_rows(void) {
    static const char app_list[]="bird-apps 1\n"
        "row\toriginal-art-a\tcreate.art\tORIGINAL ART A\n"
        "row\toriginal-art-b\tcreate.art\tORIGINAL ART B\n"
        "row\toriginal-music-a\tcreate.music\tORIGINAL MUSIC A\n"
        "row\toriginal-music-b\tcreate.music\tORIGINAL MUSIC B\n"
        "row\toriginal-writing-a\tcreate.writing\tORIGINAL WRITING A\n"
        "row\toriginal-writing-b\tcreate.writing\tORIGINAL WRITING B\n"
        "row\toriginal-ports-a\tplay.ports\tORIGINAL PORT A\n"
        "row\toriginal-ports-b\tplay.ports\tORIGINAL PORT B\n"
        "row\toriginal-layout-a\tmanage.appearance.themes\tORIGINAL LAYOUT A\n"
        "row\toriginal-layout-b\tmanage.appearance.themes\tORIGINAL LAYOUT B\n"
        "end\t10\n";
    app_rows_read=0;
    reset_fake_file(FAKE_FD,app_list,0);
    read_app_rows();
}

static int list_pages(void) {
    struct navigation_batch batch;
    unsigned char hidden[MENU_NODE_COUNT]={0};
    for (u32 page=0; page<MENU_NODE_COUNT; ++page) {
        if (menu_node[page].kind != MENU_KIND_PAGE || !page_key(page)) continue;
        setup_navigation_test(&batch,TEST_PAGE(page));
        if (view != VIEW_MENU || menu_page != page || !menu_row_count)
            hidden[page]=1;
        else
            printf("page:%s %u\n",page_key(page),menu_row_count);
    }
    optional_rows();
    for (u32 page=0;page<MENU_NODE_COUNT;page++) if(hidden[page]) {
        setup_navigation_test(&batch,TEST_PAGE(page));
        if (view!=VIEW_MENU || menu_page!=page || !menu_row_count)
            printf("held page:%s\n",page_key(page));
        else
            printf("app-page:%s %u\n",page_key(page),menu_row_count);
    }
    return 0;
}

#ifdef BIRD_Q8_LIBRARY
/* The catalog header was generated from made-up-library.py, not a card. */
struct library_move {const char *name;u32 view,section;};
static const struct library_move library_moves[]={
    {"systems",VIEW_SYSTEMS,0},{"games",VIEW_GAMES,0},
    {"favorites",VIEW_FAVORITES,0},{"recent",VIEW_RECENT,0},
    {"collections",VIEW_COLLECTIONS,0},{"collection",VIEW_COLLECTION,0},
    {"listen",VIEW_MEDIA_CATEGORIES,CATALOG_MEDIA_SECTION_LISTEN},
    {"read",VIEW_MEDIA_CATEGORIES,CATALOG_MEDIA_SECTION_READ},
    {"watch",VIEW_MEDIA_CATEGORIES,CATALOG_MEDIA_SECTION_WATCH},
    {"listen-list",VIEW_MEDIA_ENTRIES,CATALOG_MEDIA_SECTION_LISTEN},
    {"read-list",VIEW_MEDIA_ENTRIES,CATALOG_MEDIA_SECTION_READ},
    {"watch-list",VIEW_MEDIA_ENTRIES,CATALOG_MEDIA_SECTION_WATCH},
    {"search",VIEW_SEARCH,0},{"add-to",VIEW_ADD,0},{"choices",VIEW_CHOICES,0},
};

static int setup_library_move(struct navigation_batch *batch,const struct library_move *which) {
    u32 start=which->view;
    if (start==VIEW_SEARCH || start==VIEW_ADD) start=VIEW_GAMES;
    if (start==VIEW_CHOICES) start=VIEW_SYSTEMS;
    setup_navigation_test(batch,start);
    if (which->section) {
        media_section=which->section;
        active_media_category=section_first(&catalog,media_section);
    }
    if (which->view==VIEW_FAVORITES) {
        set_favorite(0U,1);set_favorite(1U,1);
    } else if (which->view==VIEW_RECENT) {
        recent_loaded=1;recent_limit=RECENT_DEFAULT;recent_count=2U;
        recent_items[0]=1U;recent_items[1]=0U;
    } else if (which->view==VIEW_COLLECTIONS || which->view==VIEW_ADD) {
        collections_read=1;collection_count=0U;
        add_collection_name("Original Alpha.txt");add_collection_name("Original Beta.txt");
    } else if (which->view==VIEW_COLLECTION) {
        strcpy(open_name,"ORIGINAL TRIP");open_count=2U;open_section=0U;
        open_items[0]=0U;open_items[1]=1U;
    }
    if (which->view==VIEW_SEARCH) {view=VIEW_SEARCH;search_open();}
    else if (which->view==VIEW_ADD) {storage_ready=1;open_add();}
    else if (which->view==VIEW_CHOICES) {
        storage_ready=1;
        for (selection=0;selection<current_count();selection++) {
            const struct play_system *system=choices_name(item_on_row(selection));
            if (system && !system->arcade) break;
        }
        if (selection>=current_count()) return 0;
        choices_step(BTN_START,"");
    }
    reset_navigation_batch(batch);
    return view==which->view && (view==VIEW_SEARCH || current_count()>=1U);
}
#endif

int main(int argc, char **argv) {
    struct navigation_batch batch;
    struct input_event event = {.type=EV_KEY,.value=1};
    u32 initial_view, initial_selection=0, final_view, final_selection;
    int action, page_move=0;
#ifdef BIRD_Q8_LIBRARY
    const struct library_move *library=NULL;
    if(argc==2 && !strcmp(argv[1],"--list-library-moves")) {
        for (u32 i=0;i<sizeof(library_moves)/sizeof(library_moves[0]);i++)
            printf("library:%s\n",library_moves[i].name);
        return 0;
    }
#endif
    if (argc == 2 && !strcmp(argv[1],"--list-pages")) return list_pages();
    if (argc != 3) return 2;
    if (!strcmp(argv[1],"move")) {
        initial_view=final_view=VIEW_MENU; final_selection=1;
        event.code=BTN_DPAD_DOWN;
    } else if (!strcmp(argv[1],"wrap")) {
        initial_view=final_view=VIEW_MENU; final_selection=MENU_TILES-1U;
        event.code=BTN_DPAD_UP;
    } else if (!strcmp(argv[1],"page")) {
        initial_view=final_view=VIEW_SYSTEMS; final_selection=SYSTEM_ROWS;
        event.code=H700_BTN_TR;
    } else if (!strcmp(argv[1],"select")) {
        initial_view=VIEW_MENU; final_view=TEST_PAGE(MENU_NODE_PLAY); final_selection=0;
        event.code=BTN_EAST;
    } else if (!strcmp(argv[1],"back")) {
        initial_view=TEST_PAGE(MENU_NODE_PLAY); final_view=VIEW_MENU; final_selection=0;
        event.code=BTN_SOUTH;
    } else if (!strncmp(argv[1],"page:",5) || !strncmp(argv[1],"app-page:",9)) {
        int optional=!strncmp(argv[1],"app-page:",9);
        const char *key=argv[1]+(optional?9:5);
        u32 page;
        for (page=0;page<MENU_NODE_COUNT;page++)
            if (menu_node[page].kind==MENU_KIND_PAGE && page_key(page) &&
                    !strcmp(key,page_key(page))) break;
        if (page==MENU_NODE_COUNT) return 2;
        if(optional) {runtime_dir_fd=FAKE_FD;storage_dir_fd=FAKE_FD;config_dir_fd=FAKE_FD;optional_rows();}
        initial_view=final_view=TEST_PAGE(page);
        page_move=1;final_selection=1;
        event.code=BTN_DPAD_DOWN;
    }
#ifdef BIRD_Q8_LIBRARY
    else if(!strncmp(argv[1],"library:",8)) {
        for(u32 i=0;i<sizeof(library_moves)/sizeof(library_moves[0]);i++)
            if(!strcmp(argv[1]+8,library_moves[i].name)) library=&library_moves[i];
        if(!library) return 2;
        initial_view=final_view=library->view;
        final_selection=1U;event.code=BTN_DPAD_DOWN;
    }
#endif
    else return 2;
#ifdef BIRD_Q8_LIBRARY
    if(library) {
        if(!setup_library_move(&batch,library)) {fprintf(stderr,"library fixture unavailable: %s\n",argv[1]);return 2;}
        if(view==VIEW_SEARCH) initial_selection=final_selection=SEARCH_KEYS;
        else final_selection=current_count()>1?1U:0U;
    } else
#endif
        setup_navigation_test(&batch,initial_view);
    if (page_move) {
        if (view!=VIEW_MENU || menu_page!=(initial_view>>8) || !menu_row_count) return 2;
        final_selection=menu_row_count>1?1U:0U;
    }
    selection=initial_selection; reset_selected_text_scroll(); draw_screen();
#ifdef BIRD_PROFILE
    bird_profile_reset();
#ifdef BIRD_Q8_LIBRARY
    /* Search and Choices paint and call the barrier directly, rather than
     * starting a batched render. Mark that existing paint only in the
     * profile fixture; the dispatch count uses the unprofiled executable. */
    if(library && (view==VIEW_SEARCH || view==VIEW_CHOICES))
        BIRD_PROFILE_RENDER(PROFILE_RENDER_SELECTION_MOVEMENT);
#endif
#endif
    fake_syscall_trace_count=0;
    measure_begin();
    action=handle_batched_input_event(&batch,&event);
    finish_navigation_batch(&batch);
    measure_end();
    if (action != ACTION_NONE || (view | (view == VIEW_MENU ? menu_page << 8 : 0U)) != final_view || selection != final_selection) {
        fprintf(stderr,"unexpected state: action=%d view=%u selection=%u\n", action,view,selection); return 1;
    }
#ifdef BIRD_Q8_LIBRARY
    if(library && view==VIEW_SEARCH && search_key!=10U) return 1;
#endif
#ifdef BIRD_PROFILE
    {
        u64 bytes=0,visible=0,commits=0,pre=0;
        for (unsigned i=0;i<PROFILE_RENDER_REASON_COUNT;i++) {
            bytes+=bird_profile.render[i].physical_bytes;
            visible+=bird_profile.render[i].visible_bytes;
            commits+=bird_profile.render[i].commits;
        }
        for(unsigned i=0;i<PROFILE_SYSCALL_KIND_COUNT;i++) pre+=bird_profile.event_pre_barrier_syscall_kind[i];
        printf("%s bytes=%lu visible=%lu commits=%lu wrappers=%lu prebarrier_wrappers=%lu\n",argv[1],(unsigned long)bytes,(unsigned long)visible,(unsigned long)commits,(unsigned long)bird_profile.syscalls,(unsigned long)pre);
        if(commits!=1 || bird_profile.input_to_barrier_samples!=1) return 1;
    }
#endif
    if (!dirty_framebuffer_matches_full(1U,"measured pixels differ from full render")) return 1;
    FILE *fp=fopen(argv[2],"wb");
    if(!fp) return 1;
    int written=fwrite(fake_framebuffer,1,RG34XX_FB_BYTES,fp)==RG34XX_FB_BYTES;
    return fclose(fp)||!written;
}
