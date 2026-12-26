// SPDX-License-Identifier: MIT
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pan_minmax_cache.h"

struct pipe_draw_info {
   unsigned index_size;
   bool primitive_restart;
   unsigned restart_index;
};
#define unreachable(x) abort()
#include "mesa-scan.h"

static unsigned hits, falls;
static void compare(const struct pan_bird_upload_range *record,
                    const unsigned char *data, uint64_t offset,
                    unsigned count, unsigned width, bool restart,
                    unsigned token, bool expected_hit)
{
   struct pipe_draw_info info = {width,restart,token};
   unsigned a,b,c=0,d=0;
   u_vbuf_get_minmax_index_mapped(&info,count,data,&a,&b);
   bool hit=pan_bird_upload_lookup(record,offset,count,width,restart,token,&c,&d);
   assert(hit==expected_hit);
   if (!hit) {
      ++falls;
      u_vbuf_get_minmax_index_mapped(&info,count,data,&c,&d);
   } else ++hits;
   assert(a==c && b==d);
}
static void put(unsigned char *dst,unsigned width,uint32_t v)
{
   if(width==1) { uint8_t a=v; memcpy(dst,&a,1); }
   else if(width==2) { uint16_t a=v; memcpy(dst,&a,2); }
   else memcpy(dst,&v,4);
}
int main(void)
{
   _Alignas(4) unsigned char data[1024];
   struct pan_bird_upload_range r={0};
   for(unsigned w=1;w<=4;w*=2) {
      unsigned max=w==1?255:w==2?65535:UINT32_MAX;
      for(unsigned n=1;n<=64;n++) {
         /* Ordinary triangle/index-list values, repeated vertices,
          * valid fixed/custom restart tokens and restart-only lists. */
         for(unsigned pattern=0;pattern<8;pattern++) {
            for(unsigned i=0;i<n;i++) {
               unsigned v=pattern==0?max:pattern==1?0:pattern==2?7:
                  pattern==3?(i%2?max:1):pattern==4?(i%2?0:7):
                  pattern==5?i%7:pattern==6?(i%3?i%11:max):n-i;
               put(data+i*w,w,v);
            }
            pan_bird_upload_record(&r,16,n*w,data);
            compare(&r,data,16,n,w,false,0,true);
            compare(&r,data,16,n,w,true,max,true);
            compare(&r,data,16,n,w,true,0,true);
            compare(&r,data,16,n,w,true,7,true);
            compare(&r,data,16,n,w,true,1,true);
            compare(&r,data,16,0,w,false,0,false);
            if(n>1) {
               compare(&r,data+w,16+w,n-1,w,true,max,false);
               compare(&r,data,16,n-1,w,false,0,false);
            }
            /* Same bytes at a different index width: lookup only if
             * the exact byte interval is divisible and aligned. */
            for(unsigned j=1;j<=4;j*=2)
               if((n*w)%j==0)
                  compare(&r,data,16,n*w/j,j,true,j==1?255:j==2?65535:UINT32_MAX,true);
            // A changed buffer cannot reuse the old range, even with same size.
            pan_bird_upload_forget(&r);
            put(data,w,3);
            compare(&r,data,16,n,w,false,0,false);
            pan_bird_upload_record(&r,16,n*w,data);
            compare(&r,data,16,n,w,false,0,true);
            // Partial upload admits precisely the modified interval only.
            if(n>1) {
               put(data+w,w,5);
               pan_bird_upload_record(&r,16+w,(n-1)*w,data+w);
               compare(&r,data+w,16+w,n-1,w,true,7,true);
               compare(&r,data,16,n,w,true,7,false);
            }
            /* Unknown mapping/copy/GPU or shared ownership: owner must
             * forget before the write transition, never infer freshness. */
            pan_bird_upload_forget(&r);
            compare(&r,data,16,n,w,true,7,false);
         }
      }
   }
   /* Exercise the actual cache API's conservative transfer invalidation.
    * The stub models only existing pipe_transfer fields; no device access. */
   struct panfrost_minmax_cache cache = {0};
   panfrost_minmax_cache_note_upload(&cache,16,64,data);
   unsigned lo,hi,a,b;
   struct pipe_draw_info info={2,true,65535};
   u_vbuf_get_minmax_index_mapped(&info,32,data,&a,&b);
   assert(panfrost_minmax_cache_uploaded(&cache,8,32,2,true,65535,&lo,&hi));
   assert(a==lo && b==hi);
   struct pipe_transfer read_transfer = {0};
   panfrost_minmax_cache_invalidate(&cache,&read_transfer);
   assert(panfrost_minmax_cache_uploaded(&cache,8,32,2,true,65535,&lo,&hi));
   struct pipe_transfer write_transfer = { .usage = PIPE_MAP_WRITE,
                                            .box = { .x=80, .width=2 } };
   panfrost_minmax_cache_invalidate(&cache,&write_transfer);
   assert(!panfrost_minmax_cache_uploaded(&cache,8,32,2,true,65535,&lo,&hi));
   panfrost_minmax_cache_note_upload(&cache,16,64,data);
   panfrost_minmax_cache_forget_upload(&cache);
   assert(!panfrost_minmax_cache_uploaded(&cache,8,32,2,true,65535,&lo,&hi));
   // Unconfirmed upload and no-data storage remain misses.
   pan_bird_upload_record(&r,0,16,NULL);
   compare(&r,data,0,4,4,false,0,false);
   printf("exact %u noted ranges, %u scanned fallbacks; record %zu bytes\n",hits,falls,sizeof(r));
   return 0;
}
