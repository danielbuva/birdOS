/* Actual Guide download progress with a wholly local original child. */
#include "../../../apps/guide/guide.c"
#include <assert.h>

int main(void)
{
    assert(kit_open(0));
    assert(get("original", "guide", "fixture", "Original guide", "Reading..."));
    kit_close();
    return 0;
}
