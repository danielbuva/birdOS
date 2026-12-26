#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tiny original libretro callback fixture. It does not emulate a system."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

C = r'''#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
struct info { const char *name,*version,*ext; bool fullpath,block; };
struct var { const char *key,*value; };
static bool(*env)(unsigned,void*);
static void(*video)(const void*,unsigned,unsigned,size_t);
static void(*sample)(int16_t,int16_t);
static size_t(*batch)(const int16_t*,size_t);
static int16_t(*input)(unsigned,unsigned,unsigned,unsigned);
static int changed;
void retro_set_environment(bool(*f)(unsigned,void*)){env=f;struct var v[]={{"test_a","Map A; default|space"},{0,0}};env(16,v);}
void retro_set_video_refresh(void(*f)(const void*,unsigned,unsigned,size_t)){video=f;}
void retro_set_audio_sample(void(*f)(int16_t,int16_t)){sample=f;}
void retro_set_audio_sample_batch(size_t(*f)(const int16_t*,size_t)){batch=f;}
void retro_set_input_poll(void(*f)(void)){(void)f;}
void retro_set_input_state(int16_t(*f)(unsigned,unsigned,unsigned,unsigned)){input=f;}
void retro_set_controller_port_device(unsigned p,unsigned d){(void)p;(void)d;}
void retro_get_system_info(struct info *i){*i=(struct info){"fixture","1","bin",false,false};}
static void key(bool down,unsigned code,uint32_t ch,uint16_t mods){(void)down;(void)code;(void)ch;(void)mods;}
void retro_init(void){int fmt=2;env(10,&fmt);void(*k)(bool,unsigned,uint32_t,uint16_t)=key;env(12,&k);void(*logger)(int,const char*,...)=0;if(env(27,&logger)&&logger)logger(1,"fixture %d",42);}
void retro_deinit(void){}
bool retro_load_game(const void *g){(void)g;struct var v={"test_a",0};return env(15,&v)&&!strcmp(v.value,"space");}
void retro_unload_game(void){}
void retro_run(void){if(input(0,1,0,8))changed=1;uint16_t p[4]={0x001f,0x07e0,0x001f,0x07e0};if(changed)p[0]=0xf800;
video(p,2,2,4);sample(123,-123);int16_t b[]={456,-456,0,0};batch(b,2);}
'''

class Probe(unittest.TestCase):
    def test_input_and_audio(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); (d/'mock.c').write_text(C); (d/'data.bin').write_bytes(b'own')
            subprocess.run(['cc','-shared','-fPIC','-o',str(d/'mock.so'),str(d/'mock.c')],check=True)
            base=[sys.executable,str(Path(__file__).with_name('probe.py')),str(d/'mock.so'),str(d/'data.bin'),
                  '--frames','20','--press-frame','10','--f9-frame','1','--var','test_a=space']
            a=json.loads(subprocess.check_output(base+['--last-frame',str(d/'a.ppm')])); b=json.loads(subprocess.check_output(base+['--no-press','--report-before-unload','--last-frame',str(d/'b.ppm')]))
            self.assertTrue(a['loaded'] and b['loaded'])
            self.assertEqual(a['before'],b['before']); self.assertNotEqual(a['last'],b['last'])
            self.assertEqual(a['a_reads'],8); self.assertEqual(b['a_reads'],0)
            self.assertEqual(a['boot_key_events'],2); self.assertEqual(b['boot_key_events'],2)
            self.assertEqual(a['callbacks'],{'batch':20,'sample':20})
            self.assertEqual(a['audio']['post'],{'frames':30,'nonzero':20,'peak':456})
            self.assertEqual(a['read_options'],['test_a'])
            self.assertEqual(a['teardown'],'returned')
            self.assertIn('not verified',b['teardown'])
            self.assertEqual((d/'a.ppm').read_bytes()[:14], b'P6\n2 2\n255\n\xff\x00\x00')
            self.assertNotEqual((d/'a.ppm').read_bytes(),(d/'b.ppm').read_bytes())

if __name__=='__main__': unittest.main()
