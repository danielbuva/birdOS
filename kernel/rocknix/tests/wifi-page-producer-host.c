/* E11b: compose the actual menu page from fictional ordinary display rows.
 * The only returning syscall stand-in is the read-only off-mark query.
 * No page publication, scan, connection, service, credential or real network. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-input-tester.c"
#undef pollfd
#undef timespec
long bird_test_syscall6(long n,long a,long b,long c,long d,long e,long f)
{
    (void)a;(void)c;(void)d;(void)e;(void)f;
    if(n==56 && !strcmp((const char *)b,WIFI_OFF_MARK))return -2;
    abort();
}
static char lang[256*1024];
static struct wifi_network original(const char *name)
{
    struct wifi_network n={0};
    n.ssid_length=strlen(name);assert(n.ssid_length<=WIFI_SSID_MAX);
    memcpy(n.ssid,name,n.ssid_length);
    n.signal=80;n.security=WIFI_OPEN;
    for(int i=0;i<n.ssid_length;i++)snprintf(n.hex+2*i,3,"%02X",n.ssid[i]);
    return n;
}
int main(int argc,char **argv)
{
    assert(argc==4);
    if(strcmp(argv[1],"-")){
        FILE *f=fopen(argv[1],"rb");assert(f);
        size_t n=fread(lang,1,sizeof lang-1,f);assert(!fclose(f));
        assert(words_file(lang,(long)n));
    }
    struct wifi_screen s={0};
    wifi_saved[0]=original("Original known");
    wifi_networks[0]=wifi_saved[0];wifi_networks[1]=original("Original nearby");
    s.saved_count=1;s.count=2;s.radio.scanning=1;
    int current=!strcmp(argv[2],"current");
    wifi_networks[0].in_use=current;
    if(!strcmp(argv[2],"saved")){
        wifi_networks[0]=wifi_networks[1];
        s.count=1; /* known, but not heard here */
    }
    wifi_page_left=1; /* actual composition stays in RAM; no publication */
    wifi_page_list(&s);
    assert(wifi_page.rows==(current?5:6));
    FILE *out=fopen(argv[3],"wb");assert(out);
    assert(fwrite(wifi_page.text,1,wifi_page.length,out)==wifi_page.length);
    assert(!fclose(out));
    return 0;
}
