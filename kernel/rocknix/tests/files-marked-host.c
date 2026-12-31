/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual selection paths and labels, no filesystem operations. */
#define main files_program_main
#include "../../../apps/files/files.c"
#undef main
#include <assert.h>

enum { COUNT = 4096 };
static struct entry many[COUNT];
static char names[COUNT][40];

static void check(const char *const *expected, int size)
{
    int n = -1, selected = list.selected;
    char **paths = chosen(&n);
    assert(paths && n == size && paths[n] == NULL && list.selected == selected);
    for (int i = 0; i < size; ++i) assert(paths[i] && !strcmp(paths[i],expected[i]));
    let_go(paths,n);
}

int main(void)
{
    struct entry original[] = {{.name="Original folder",.folder=true},
        {.name="Original note.txt"},{.name="An Original picture.png"},
        {.name="Original selected.txt"},{.name="First"},{.name="Second"},{.name="Last"}};
    entries=original; entry_count=7; list.selected=3;
    strcpy(here,"MEDIA/READ/Original");
    const char *one[]={"MEDIA/READ/Original/Original selected.txt"};
    assert(marked()==0);
    check(one,1);
    original[0].marked=original[2].marked=original[6].marked=true;
    assert(marked()==3);
    const char *three[]={"MEDIA/READ/Original/Original folder", "MEDIA/READ/Original/An Original picture.png", "MEDIA/READ/Original/Last"};
    check(three,3);
    assert(!strcmp(row_label(NULL,0),"* Original folder/"));
    assert(!strcmp(row_label(NULL,2),"* An Original picture.png"));
    assert(!strcmp(row_label(NULL,3),"Original selected.txt"));
    struct entry swap=original[0]; original[0]=original[6]; original[6]=swap;
    const char *reordered[]={three[2],three[1],three[0]};
    check(reordered,3);
    original[0].marked=original[2].marked=original[6].marked=false;
    here[0]=0;
    const char *top_name[]={"Original selected.txt"};
    check(top_name,1);

    entries=many; entry_count=COUNT; list.selected=COUNT-1;
    strcpy(here,"MEDIA/Original archive/Notes");
    int wanted=0;
    for (int i=0;i<COUNT;++i) {
        snprintf(names[i],sizeof(names[i]),"Original Entry %04d.txt",i);
        many[i].name=names[i];
        many[i].marked=i%17==0;
        wanted+=many[i].marked;
    }
    assert(marked()==wanted);
    int n=0,row=0;
    char **paths=chosen(&n);
    assert(paths && n==wanted && paths[n]==NULL && list.selected==COUNT-1);
    for(int i=0;i<COUNT;i+=17) {
        char expected[FILES_PATH];
        snprintf(expected,sizeof(expected),"MEDIA/Original archive/Notes/%s",names[i]);
        assert(row<n && !strcmp(paths[row++],expected));
    }
    assert(row==n);
    let_go(paths,n);
    printf("Files marked paths: four ordinary selections and %d exact paths in a %d-entry listing\n",n,COUNT);
    return 0;
}
