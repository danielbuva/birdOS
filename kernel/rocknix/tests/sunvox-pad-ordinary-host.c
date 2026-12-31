/* Actual adapter's ordinary local queue and button mapping, no SDL session,
 * system input, preload, rendering, audio or external application. */
#include <assert.h>
#include <stdio.h>
#include "../../../apps/sunvox/pad.c"

static Uint32 test_now=1000;
void *SDL_memset(void *dst,int c,size_t n) {return memset(dst,c,n);}
Uint32 SDL_GetTicks(void) {return test_now;}
SDL_Window *SDL_GetKeyboardFocus(void) {return NULL;}
SDL_Window *SDL_GetMouseFocus(void) {return NULL;}
Uint32 SDL_GetWindowID(SDL_Window *window) {(void)window;assert(0);return 0;}
SDL_Scancode SDL_GetScancodeFromKey(SDL_Keycode code) {(void)code;return SDL_SCANCODE_UNKNOWN;}
SDL_GameController *SDL_GameControllerOpen(int index) {(void)index;assert(0);return NULL;}

static void press(Uint8 which,int down)
{
    SDL_Event e={0};
    e.type=down?SDL_CONTROLLERBUTTONDOWN:SDL_CONTROLLERBUTTONUP;
    e.cbutton.button=which;
    assert(pad_event(&e));
}
static void axis_at(Uint8 which,Sint16 value)
{
    SDL_Event e={0};
    e.type=SDL_CONTROLLERAXISMOTION;e.caxis.axis=which;e.caxis.value=value;
    assert(pad_event(&e));
}
static SDL_Event take(Uint32 type)
{
    assert(head!=tail);
    SDL_Event e=queue[head++%QUEUE];
    assert(e.type==type);
    return e;
}
static void expect_key(SDL_Keycode code,int down,Uint16 mod)
{
    SDL_Event e=take(down?SDL_KEYDOWN:SDL_KEYUP);
    assert(e.key.keysym.sym==code && e.key.keysym.mod==mod);
    assert(e.key.state==(down?SDL_PRESSED:SDL_RELEASED) && !e.key.repeat);
    assert(e.key.windowID==1 && e.key.timestamp==test_now);
}
static void expect_click(Uint8 which,Uint8 mouse)
{
    press(which,1);
    SDL_Event move=take(SDL_MOUSEMOTION);
    assert(move.motion.x==360 && move.motion.y==240);
    SDL_Event down=take(SDL_MOUSEBUTTONDOWN);
    assert(down.button.button==mouse && down.button.state==SDL_PRESSED && down.button.clicks==1);
    press(which,0);
    SDL_Event up=take(SDL_MOUSEBUTTONUP);
    assert(up.button.button==mouse && up.button.state==SDL_RELEASED);
    assert(head==tail && !left_down && !right_down);
}

int main(void)
{
    expect_click(SDL_CONTROLLER_BUTTON_A,SDL_BUTTON_LEFT);
    expect_click(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,SDL_BUTTON_RIGHT);
    press(SDL_CONTROLLER_BUTTON_LEFTSHOULDER,1);assert(slow && head==tail);
    press(SDL_CONTROLLER_BUTTON_LEFTSHOULDER,0);assert(!slow && head==tail);
    const struct {Uint8 button;SDL_Keycode code;Uint16 mod;} basic[]={
        {SDL_CONTROLLER_BUTTON_B,SDLK_ESCAPE,0},{SDL_CONTROLLER_BUTTON_X,SDLK_DELETE,0},
        {SDL_CONTROLLER_BUTTON_Y,SDLK_LSHIFT,KMOD_LSHIFT},{SDL_CONTROLLER_BUTTON_START,SDLK_F9,0},
    };
    for(unsigned i=0;i<sizeof(basic)/sizeof(*basic);i++){
        press(basic[i].button,1);expect_key(basic[i].code,1,basic[i].mod);
        press(basic[i].button,0);expect_key(basic[i].code,0,0);
        assert(head==tail && !modifiers);
    }
    const SDL_Keycode dirs[]={SDLK_UP,SDLK_DOWN,SDLK_LEFT,SDLK_RIGHT};
    for(unsigned i=0;i<4;i++){
        Uint8 which=(Uint8)(SDL_CONTROLLER_BUTTON_DPAD_UP+i);
        press(which,1);expect_key(dirs[i],1,0);assert(arrow==dirs[i] && arrow_next==test_now+300);
        press(which,0);expect_key(dirs[i],0,0);assert(!arrow && head==tail);
    }
    axis_at(SDL_CONTROLLER_AXIS_TRIGGERLEFT,16000);assert(head==tail);
    axis_at(SDL_CONTROLLER_AXIS_TRIGGERLEFT,16001);
    expect_key(SDLK_LCTRL,1,KMOD_LCTRL);expect_key(SDLK_z,1,KMOD_LCTRL);
    expect_key(SDLK_z,0,KMOD_LCTRL);expect_key(SDLK_LCTRL,0,0);
    axis_at(SDL_CONTROLLER_AXIS_TRIGGERLEFT,32767);axis_at(SDL_CONTROLLER_AXIS_TRIGGERLEFT,0);
    assert(head==tail && !trigger_held[0]);
    axis_at(SDL_CONTROLLER_AXIS_TRIGGERRIGHT,20000);
    expect_key(SDLK_SPACE,1,0);expect_key(SDLK_SPACE,0,0);
    axis_at(SDL_CONTROLLER_AXIS_TRIGGERRIGHT,32767);axis_at(SDL_CONTROLLER_AXIS_TRIGGERRIGHT,0);
    assert(head==tail && !trigger_held[1]);
    press(SDL_CONTROLLER_BUTTON_BACK,1);press(SDL_CONTROLLER_BUTTON_BACK,0);
    assert(help && head==tail);
    press(SDL_CONTROLLER_BUTTON_LEFTSHOULDER,1);press(SDL_CONTROLLER_BUTTON_LEFTSHOULDER,0);
    assert(!help && !slow && head==tail);
    assert(!screen && !picture && !real_poll && !modifiers);
    puts("PASS ordinary SunVox queue: clicks, keys, directions, trigger edges and help; no SDL session");
    return 0;
}
