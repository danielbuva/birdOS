# Zoom in a game

In the game menu, select **Zoom** and press Left or Right to change levels
(Off, 150%, 200%). This works on the RG35XX SP, which has no stick buttons.
On the RG34XX-SP, holding Menu and pressing R3 zooms in and L3 zooms out. While zoomed,
Menu and the D-pad move the picture, four presses from the middle to an edge.
The [menu in a game](GAME_MENU.md) has a ZOOM row too: left and right go round
the sizes, and the still game around the menu changes with each press. Each game starts
unzoomed. For people who need larger text, and for small writing in handheld
games on this screen. State: the patch applies and compiles against the pinned
RetroArch (x86, KMS and GLES). In no build, on no unit. It needs the next
RetroArch and controls build, and the in-game menu.

## How it works

The game's picture is one rectangle the GPU already draws every frame.
[bird-zoom.patch](../tools/system/bird-zoom.patch) draws it larger and lets the
screen's edge cut it ([bird-zoom.h](../tools/system/bird-zoom.h)), so there is no
extra pass and no frame waits. Off is one comparison. The cost zoomed is
unmeasured.

The display hardware could not do it here: no display plane scales in the
build's kernel, and RetroArch's picture changes with a plain page flip that
takes no source rectangle ([PLANE_DISPLAY](PLANE_DISPLAY.md)).

A frame or screen effect is hidden while zoomed. RetroArch's own menu keeps its
usual size.

## Where there is none

PSP, DS and ports draw their own picture. A card's own bezel with a viewport,
and a shader, keep the usual size.

## On a handheld

- RetroArch up to build 21 reads no command while Menu is held, so there each step would come only when Menu is let go. Repaired on `main` ([why](GAME_SWITCH.md#on-c)).
- **Z1** A Game Boy Advance and a SNES game: each level, every edge. Menu with R3 or L3
  doesn't reach the game. In the menu, the picture changes at once.
- **Z2** Frame times on a Nintendo 64 game at 200% and off are the same.
- **Z3** With a frame chosen, it goes while zoomed and comes back.
- **Z4** At 200%: save a state and look at its picture, open RetroArch's menu,
  and let the in-game menu open and close.
