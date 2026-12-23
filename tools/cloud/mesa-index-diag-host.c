/* Host arithmetic fixture for the unselected Mesa diagnostic. */
#define BIRD_INDEX_DIAG_HOST
#include "u_bird_index_diag.h"
#include <assert.h>
#include <string.h>

int main(void)
{
   bool seen[BIRD_INDEX_DIAG_BUCKETS] = {0};
   for (unsigned user = 0; user <= 1; ++user)
      for (unsigned width = 1; width <= 4; width *= 2)
         for (unsigned restart = 0; restart <= 1; ++restart) {
            unsigned b = bird_index_diag_scan_bucket(width, user, restart);
            assert(b < BIRD_INDEX_DIAG_BUCKETS && !seen[b]);
            seen[b] = true;
         }
   struct bird_index_diag_state s = {0}, t = {0};
   unsigned samples = 0, reports = 0;
   for (unsigned i = 0; i < 8192; ++i) {
      bool selected = bird_index_diag_sample(&s);
      assert(selected == bird_index_diag_sample(&t));
      if (i == 0) assert(selected);
      unsigned bucket = i % BIRD_INDEX_DIAG_BUCKETS;
      reports += bird_index_diag_add(&s, bucket, 16, 32, selected, 10, 20, 30);
      (void)bird_index_diag_add(&t, bucket, 16, 32, selected, 10, 20, 30);
      samples += selected;
   }
   assert(reports == 4 && samples > 64 && samples < 256);
   assert(!memcmp(&s, &t, sizeof(s)));
   uint64_t calls = 0, observed = 0;
   for (unsigned b = 0; b < BIRD_INDEX_DIAG_BUCKETS; ++b) {
      const struct bird_index_diag_bucket *v = &s.bucket[b];
      calls += v->calls;
      observed += v->samples;
      assert(v->indices == 16*v->calls && v->bytes == 32*v->calls);
      assert(v->map_ns == 10*v->samples && v->scan_ns == 20*v->samples &&
             v->unmap_ns == 30*v->samples);
   }
   assert(calls == 8192 && observed == samples);
   printf("12 buckets, %u sampled events of 8192, %u reports, exact arithmetic\n",
          samples, reports);
   return 0;
}
