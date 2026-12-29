#!/usr/bin/env python3
"""Ordinary independent button choices and exact legacy presentation/mapping."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[3]
CODE=r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "bird-layout.h"
static const int code[4]={305,304,308,307};
int main(void) {
    unsigned old=0, new=0;
    for(unsigned i=0;i<PAD_COUNT;i++)for(unsigned j=0;j<STYLE_COUNT;j++){
        unsigned legacy=layout_row(i,j);
        const struct bird_layout *l=&bird_layouts[legacy];
        struct bird_controls axes=layout_axes(legacy);
        unsigned modern=layout_compose(axes);
        char record[LAYOUT_RECORD_BYTES];
        layout_record(record, axes);
        assert(layout_controls(record,strlen(record))==modern);
        for(int at=0;at<AT_COUNT;at++){
            assert(layout_code(modern,code[at])==layout_code(legacy,code[at]));
            assert(layout_mark(modern,at)==l->mark[at]);
            assert(layout_colour(modern,at)==l->colour[at]);
        }
        assert(!strcmp(layout_menu(modern),l->menu));
        old++;
    }
    for(unsigned type=0;type<TYPE_COUNT;type++)
      for(unsigned style=0;style<APPEAR_COUNT;style++)
        for(unsigned color=0;color<COLOR_COUNT;color++){
            struct bird_controls c={type,style,color};
            char record[LAYOUT_RECORD_BYTES];
            unsigned id=layout_compose(c);
            layout_record(record,c);
            assert(layout_controls(record,strlen(record))==id && id<256);
            struct bird_controls a=layout_axes(id);
            assert(a.type==type && a.appearance==style && a.color==color);
            unsigned base=layout_compose((struct bird_controls){type,APPEAR_NINTENDO,COLOR_PLAIN});
            unsigned alternate=layout_compose((struct bird_controls){TYPE_NORMAL,style,color});
            for(int at=0;at<AT_COUNT;at++){
                assert(layout_code(id,code[at])==layout_code(base,code[at]));
                assert(layout_mark(id,at)==layout_mark(alternate,at));
                assert(layout_colour(id,at)==layout_colour(alternate,at));
                int job=type==TYPE_LEGACY_CUBE?bird_layouts[layout_row(PAD_GAMECUBE,STYLE_PLAIN)].does[at]:
                     (at ^ ((at<2 && (type&1)) || (at>=2 && (type&2))));
                assert(layout_code(id,code[at])==code[job] && layout_at(id,job)==at);
            }
            assert(layout_code(id,316)==316 && !strcmp(layout_menu(id),layout_menu(alternate)));
            new++;
        }
    printf("%u legacy cases, %u independent combinations\n",old,new);
}
"""
with tempfile.TemporaryDirectory(prefix="bird-button-axes-") as tmp:
    exe=Path(tmp)/"model"
    subprocess.run([os.environ.get("CC","clang"),"-std=gnu11","-Wall","-Wextra","-Werror",
                    "-I",ROOT/"launcher","-x","c","-","-o",exe],input=CODE,text=True,check=True)
    subprocess.run([exe],check=True)
