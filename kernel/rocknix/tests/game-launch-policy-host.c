/* Shallow actual runloop policy extraction with ordinary fictional settings.
 * Does not start RetroArch, read a provider, access a GPU or enter a service.
 */
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static bool bird_n64_game,bird_software_game,bird_launch_session,bird_game_start,bird_main_session,bird_wait_for_gl;
static int begin_graphics,begin_sound,end_graphics,end_sound,drivers;
static void bird_begin_graphics(void){begin_graphics++;}
static void bird_begin_sound(void){begin_sound++;}
static void bird_end_graphics(void){end_graphics++;}
static void bird_end_sound(void){end_sound++;}
static bool string_is_equal(const char *a,const char *b){return !strcmp(a,b);}
static int bird_prepare_session(char **args){(void)args;return 1;}
struct config {
    struct { const char *video_driver,*video_context_driver,*audio_driver; } arrays;
    struct { bool audio_enable; } bools;
};
struct fake_driver {const char *ident;};
typedef struct {
    struct { bool callback; } callback;
    bool context_audio_data;
    struct fake_driver *current_audio;
} audio_driver_state_t;
static audio_driver_state_t audio_state;
static audio_driver_state_t *audio_state_get_ptr(void){return &audio_state;}
enum driver_lifetime_flags { DRIVERS_CMD_ALL=1 };
static void drivers_init(struct config *settings,int cmd,enum driver_lifetime_flags flags,bool verbose)
{assert(settings && cmd==DRIVERS_CMD_ALL && flags==0 && !verbose);drivers++;}
#include "gles.inc"

static void scenario(const char *provider,const char *core,const char *video,const char *context,
                     bool audio,const char *driver,bool callback,bool audio_context,
                     bool request,int want_graphics,int want_sound)
{
    begin_graphics=begin_sound=end_graphics=end_sound=drivers=0;
    bird_n64_game=bird_software_game=bird_launch_session=bird_game_start=bird_main_session=bird_wait_for_gl=false;
    assert(!setenv("BIRD_PROVIDER_DIR",provider,1));
    char *argv[7]={"original","--bird-session","original",(char *)core,"original","original",NULL};
    int argc=7;
    bool verbosity_enabled=false;
    struct config config={.arrays={video,context,driver},.bools={audio}};
    struct config *settings=&config;
    struct fake_driver sound_driver={.ident=driver};
    audio_state=(audio_driver_state_t){.callback={callback},.context_audio_data=audio_context,.current_audio=&sound_driver};
#include "selection.inc"
    assert(bird_launch_session&&bird_game_start);
#include "video.inc"
    if (request) {
        bird_gles_requested();
        bird_gles_requested(); /* ordinary duplicate request must not begin again */
    }
    assert(begin_graphics==want_graphics);
#include "audio.inc"
    assert(begin_sound==want_sound && end_graphics==1 && end_sound==1 && drivers==1 && !bird_main_session);
    printf("PASS %s %s %s/%s graphics=%d sound=%d\n",dir,core,video,context,begin_graphics,begin_sound);
}

int main(void)
{
    const char *builtin="/usr/lib/libretro";
    for(size_t i=0;i<3;i++){
        static const char *const software[]={"gambatte","snes9x","pcsx_rearmed"};
        scenario(builtin,software[i],"glcore","kms",true,"pipewire",false,false,false,1,1);
    }
    scenario(builtin,"gambatte","glcore","",true,"pipewire",false,false,false,1,1);
    scenario(builtin,"mupen64plus_next","glcore","kms",true,"pipewire",false,false,true,1,1);
    scenario(builtin,"mupen64plus_next","glcore","kms",true,"pipewire",false,false,false,0,1);
    scenario(builtin,"mgba","glcore","kms",true,"pipewire",false,false,false,0,1);
    scenario("/fixture/pack/usr/lib/libretro","gambatte","glcore","kms",true,"pipewire",false,false,false,0,1);
    scenario("/fixture/pack/usr/lib/libretro","mupen64plus_next","glcore","kms",true,"pipewire",false,false,true,0,1);
    scenario(builtin,"gambatte","glcore","wayland",true,"pipewire",false,false,false,0,1);
    scenario(builtin,"gambatte","sdl2","kms",true,"pipewire",false,false,false,0,1);
    scenario(builtin,"gambatte","glcore","kms",false,"pipewire",false,false,false,1,0);
    scenario(builtin,"gambatte","glcore","kms",true,"pipewire",true,false,false,1,0);
    scenario(builtin,"gambatte","glcore","kms",true,"pipewire",false,true,false,1,0);
    scenario(builtin,"gambatte","glcore","kms",true,"alsa",false,false,false,1,0);
}
