#!/usr/bin/env python3
"""RetroArch asks only about pads and hotkeys that can answer.

Compiles tools/system/bird-input.h and the test for idle hotkeys that bird-input.patch
adds, exactly as the build applies it, with stubs for RetroArch's state. Whether a whole
RetroArch reads the same as before is tools/system/check-input.py, which needs both builds.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"
patch = (SYSTEM/"bird-input.patch").read_text()
apps = (SYSTEM/"apps.sh").read_text()
assert apps.index("bird-pace.patch") < apps.index('recipe_git_apply "$recipe/bird-input.patch"')
assert '"$recipe/bird-input.h"' in apps
assert {l for l in patch.splitlines() if l.startswith("+++ ")} == {
    "+++ b/input/input_driver.c", "+++ b/input/input_driver.h",
    "+++ b/input/drivers/udev_input.c", "+++ b/input/drivers_joypad/udev_joypad.c"}
# Commands are read before the early return for a held hotkey button, and only there.
poll = patch[patch.index("+   /* birdOS: before the return below"):]
assert poll.index("+         input_st->command[i]->poll(") < poll.index("    if (input_st->flags & INP_FLAG_BLOCK_LIBRETRO_INPUT)")
assert patch.count("+         input_st->command[i]->poll(") == patch.count("-         input_st->command[i]->poll(") == 1
added = [l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++")]
start = added.index("static bool bird_hotkeys_idle(const input_driver_state_t *input_st, bool is_menu,")
idle = "\n".join(added[start:start + added[start:].index("}") + 1]) + "\n"
# A hotkey's button that was down before the modifier: what was down then, and that both ways of finding out are used.
start = added.index("static bool bird_was_down(const input_device_driver_t *joypad, unsigned joy_idx,")
was_down = "\n".join(added[start:start + added[start:].index("}") + 1]) + "\n"
assert "            if ((block_hotkey[i] || (*bird_held && enable_hotkey_pressed)) && !other_pressed)" in added
assert "         if (block_hotkey[i])" in added and "         else if (bird_order.idle && enable_hotkey_pressed)" in added
assert patch.index("joypad->get_buttons(joy_idx, &bird_order.before);") < patch.index("*bird_held = bird_was_down(")

HARNESS = r"""
#include <assert.h>
#include <string.h>
#include "bird-input.h"
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define NO_BTN 0xffff
#define AXIS_NONE 0xffffffffu
#define HAVE_OVERLAY
#define HAVE_NETWORKGAMEPAD
#define HAVE_COMMAND
enum { RARCH_ENABLE_HOTKEY, RARCH_MENU_TOGGLE, RARCH_GAME_FOCUS_TOGGLE, BINDS };
enum { INP_FLAG_KB_MAPPING_BLOCKED = 1, INP_FLAG_WAIT_INPUT_RELEASE = 2, INP_FLAG_MENU_PRESS_PENDING = 4, OTHER = 8 };
struct retro_keybind { unsigned joyaxis; unsigned short joykey; bool valid; };
typedef struct { bool state[90]; } command_t;
typedef struct { unsigned flags; void *overlay_ptr, *remote; command_t *command[2]; } input_driver_state_t;
static unsigned long long lifecycle_state;
struct bird_inputs bird_inputs = BIRD_INPUTS_ALL;
typedef struct { uint32_t data[8]; } input_bits_t;
#define BIT256_GET(a, bit) (((a).data[(bit) >> 5] >> ((bit) & 31)) & 1)
typedef struct { int32_t (*button)(unsigned, uint16_t); } input_device_driver_t;
static struct { input_bits_t before; } bird_order;
static uint64_t now;
static int32_t button(unsigned pad, uint16_t key) { assert(!pad); return now >> key & 1; }
""" + idle + was_down + r"""
static struct retro_keybind own[BINDS], paired[BINDS];
static input_driver_state_t st;
static command_t orders;

static void reset(void)
{
   memset(&st, 0, sizeof(st));
   memset(&orders, 0, sizeof(orders));
   lifecycle_state = 0;
   for (int i = 0; i < BINDS; i++)
      own[i] = paired[i] = (struct retro_keybind){AXIS_NONE, NO_BTN, true};
   paired[RARCH_ENABLE_HOTKEY].joykey = 10;      /* the pad's own profile */
   paired[RARCH_MENU_TOGGLE].joykey   = 3;
   bird_inputs = (struct bird_inputs){1, false, false};
}
/* Idle as shipped, and not once anything can act without the modifier. */
#define BUSY(change) do { reset(); assert(bird_hotkeys_idle(&st, false, own, paired)); \
   change; assert(!bird_hotkeys_idle(&st, false, own, paired)); } while (0)

int main(void)
{
   const unsigned order[5] = {0, 1, 2, 3, 4}, swapped[5] = {1, 0, 2, 3, 4}, far[5] = {0, 40, 2, 3, 4};
   int block[3] = {0};

   /* A driver that reports nothing keeps every player. */
   assert(bird_players(order, 5) == 5);
   bird_inputs = (struct bird_inputs){1, false, false};
   assert(bird_players(order, 5) == 1 && bird_players(order, 1) == 1);
   assert(bird_players(swapped, 5) == 2 && bird_players(far, 5) == 1);
   bird_inputs.pads = 0;                          /* player one always counts */
   assert(bird_players(order, 5) == 1);
   for (unsigned n = 2; n <= 5; n++)
   {
      bird_inputs.pads = 1u | 1u << (n - 1);      /* the ones between may be empty */
      assert(bird_players(order, 5) == n && bird_players(order, 2) == (n == 2 ? 2 : 1));
   }
   bird_inputs = (struct bird_inputs){1, true, false};
   assert(bird_players(order, 5) == 5 && !bird_pads_only());
   bird_inputs = (struct bird_inputs){1, false, true};
   assert(bird_players(order, 5) == 5 && !bird_pads_only());

   assert(!bird_any_set(block, sizeof(block)));
   block[2] = 1 << 30;
   assert(bird_any_set(block, sizeof(block)));

   reset();
   assert(!bird_hotkeys_idle(&st, true, own, paired));
   st.flags = OTHER; st.command[1] = &orders;
   assert(bird_hotkeys_idle(&st, false, own, paired));
   own[RARCH_ENABLE_HOTKEY].joykey = 8; paired[RARCH_ENABLE_HOTKEY].joykey = NO_BTN;
   assert(bird_hotkeys_idle(&st, false, own, paired));
   BUSY(bird_inputs.keys = true);
   BUSY(bird_inputs.pointers = true);
   BUSY(st.flags = INP_FLAG_KB_MAPPING_BLOCKED);
   BUSY(st.flags = INP_FLAG_WAIT_INPUT_RELEASE);
   BUSY(st.flags = INP_FLAG_MENU_PRESS_PENDING);
   BUSY(paired[RARCH_ENABLE_HOTKEY].joykey = NO_BTN);
   BUSY(own[RARCH_ENABLE_HOTKEY].valid = paired[RARCH_ENABLE_HOTKEY].valid = false);
   BUSY(own[RARCH_MENU_TOGGLE].joykey = 10);
   BUSY(own[RARCH_GAME_FOCUS_TOGGLE].joykey = 12);
   BUSY(paired[RARCH_GAME_FOCUS_TOGGLE].joyaxis = 1);
   BUSY(lifecycle_state = 1);
   BUSY(st.overlay_ptr = &st);
   BUSY(st.remote = &st);
   BUSY(st.command[1] = &orders; orders.state[89] = true);

   const input_device_driver_t joypad = {button};
   #define DOWN(key, axis) bird_was_down(&joypad, 0, &own[1], &(struct retro_keybind){axis, key, true})
   reset();
   bird_order.before.data[0] = 1u << 4;           /* L1, and Menu since */
   now = 1u << 4 | 1u << 5 | 1u << 10;
   assert(DOWN(4, AXIS_NONE) && !DOWN(5, AXIS_NONE) && !DOWN(10, AXIS_NONE));
   now = 1u << 10;                                /* let go meanwhile, so a key is what's down */
   assert(!DOWN(4, AXIS_NONE) && !DOWN(NO_BTN, AXIS_NONE));
   assert(DOWN(NO_BTN, 2) && DOWN(1u << 12, AXIS_NONE));   /* a trigger, a D-pad: not watched */
   own[1].joykey = 4;                             /* one's own button before the pad's */
   now = 1u << 4;
   assert(DOWN(5, AXIS_NONE));
   return 0;
}
"""
with tempfile.TemporaryDirectory() as folder:
    source = Path(folder)/"check.c"
    source.write_text(HARNESS)
    cc = shutil.which("clang") or shutil.which("cc")
    subprocess.run([cc, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
                    f"-I{SYSTEM}", source, "-o", Path(folder)/"check"], check=True)
    subprocess.run([Path(folder)/"check"], check=True)
print("PASS: only the pads that exist, and hotkeys only with their modifier")
