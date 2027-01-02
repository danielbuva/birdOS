/* V3: actual native Scraper status painter, fictional progress.
 * No scraper worker, actual library, file writes, picture or transport. */
#include "../../../apps/scraper/scraper-status.h"
#include <assert.h>
#include "first-picture-fixture.h"

static struct kit_event idle(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT, 0};
}

int main(int argc, char **argv)
{
    assert(argc == 2);
#ifndef SCRAPER_REDRAW
    first_picture_begin(argv[1]);
#endif
    kit_open_inside(idle, NULL);
    kit_page("SCRAPER");
    scraper_progress(3,5);
    line(364,3,KIT_TEXT,"%s OF %s GAMES","3","5");
    line_text(398,2,KIT_QUIET,"Checking your games");
    kit_help("B BACK");
#ifdef SCRAPER_REDRAW
    first_picture_begin(argv[1]);
    scraper_progress(4,5);
    line(364,3,KIT_TEXT,"%s OF %s GAMES","4","5");
    line(398,2,KIT_QUIET,"Making video clip %d of %d",2,11);
#endif
    measure_end();
    first_picture_capture();
    return 0;
}
