/* Actual Guide reader, original ordinary UTF-8 prose and fixed-width table.
 * No guide files, decoders, network, saved positions or device. */
#include "../../../apps/guide/guide.c"
#include <assert.h>
#include <stdio.h>

static char original[]="== North ==\n"
    "Caf\xC3\xA9 ember one\n"
    "01234567890123456789012345678901234567890123456789012345678901234567890123456789\n"
    "== South ==\n"
    "caf\xC3\xA9 EMBER two\n"
    "Exit path";

static void lines(const struct text *t,const int *at,const int *length,int count)
{
    assert(t->lines==count);
    for(int i=0;i<count;i++){
        assert(t->line[i].at==at[i] && t->line[i].length==length[i]);
        assert(line_at(t,at[i])==i);
        assert(line_at(t,at[i]+length[i]-1)==i);
    }
}

int main(void)
{
    struct text t={.data=original,.size=sizeof(original)-1};
    char saved[sizeof(original)];memcpy(saved,original,sizeof(original));
    struct text prose={.data=original,.size=27};
    assert(t.size==146 && columns_in(original+12,15)==14);
    assert(fitting_size(&t)==0 && fitting_size(&prose)==1);
    assert(wrap(&t,0));
    int small_at[]={0,12,28,109,121,137},small_length[]={11,15,80,11,15,9};
    lines(&t,small_at,small_length,6);
    assert(t.columns==(KIT_W==640?80:88) && t.rows==(KIT_H==720?43:28));
    assert(t.heads==2 && t.head[0]==0 && t.head[1]==3);
    assert(!strcmp(section_name(&t,0),"North"));
    assert(!strcmp(section_name(&t,1),"South"));
    assert(find_line(&t,"EMBER",0)==1 && find_line(&t,"ember",2)==4);
    assert(find_line(&t,"EmBeR",5)==1 && find_line(&t,"forest",0)==-1);
    assert(wrap(&t,1));
    int cols=KIT_W==640?52:58;
    int big_at[]={0,12,28,28+cols,109,121,137},big_length[]={11,15,cols,80-cols,11,15,9};
    lines(&t,big_at,big_length,7);
    assert(t.columns==cols && t.rows==(KIT_H==720?28:18));
    assert(t.heads==2 && t.head[0]==0 && t.head[1]==4);
    assert(!strcmp(section_name(&t,0),"North"));
    assert(!strcmp(section_name(&t,1),"South"));
    assert(find_line(&t,"EMBER",0)==1 && find_line(&t,"ember",2)==5);
    assert(find_line(&t,"EmBeR",6)==1 && find_line(&t,"forest",0)==-1);
    assert(!memcmp(saved,original,sizeof(original)));
    free(t.line);free(t.head);
    printf("PASS Guide %dx%d: 13 exact wrapped rows, offsets, UTF-8 columns, sections and ordinary search\n",KIT_W,KIT_H);
    return 0;
}
