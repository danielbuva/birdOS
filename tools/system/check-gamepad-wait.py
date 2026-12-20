"""Exercise SDL's Wayland wait on the ARM64 virtual board only."""
import ctypes as c
import fcntl
import os
from pathlib import Path
import struct
import threading
import time

assert "rootfstype=ramfs" in Path("/proc/cmdline").read_text()
# The guest has no physical input devices. The reader uses udev on C.
Path("/dev/input").mkdir(exist_ok=True)
os.environ.update(SDL_VIDEODRIVER="wayland", SDL_JOYSTICK_DISABLE_UDEV="1",
                  SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS="1", BIRD_WAIT_GAMEPAD="1")
sdl = c.CDLL("libSDL2-2.0.so.0")
sdl.SDL_GetError.restype = c.c_char_p
sdl.SDL_CreateWindow.restype = sdl.SDL_JoystickOpen.restype = c.c_void_p
assert sdl.SDL_Init(0x20 | 0x200 | 0x2000) == 0, sdl.SDL_GetError()
window = c.c_void_p(sdl.SDL_CreateWindow(b"pad", 0, 0, 80, 60, 8))
assert window and sdl.SDL_NumJoysticks() == 0, sdl.SDL_GetError()
event = c.create_string_buffer(64)
BUTTON, ADDED, REMOVED = 0x603, 0x605, 0x606


def wait(kind):
    for _ in range(128):
        assert sdl.SDL_WaitEventTimeout(event, 2500), (kind, sdl.SDL_GetError())
        if struct.unpack_from("I", event)[0] == kind:
            return
    raise AssertionError("unexpected event flood")


def drive(kind, fds, action):
    # Act only once the reader is blocked. Verify ppoll's descriptor count,
    # or SDL's clock_nanosleep fallback, without timing the virtual CPU.
    syscall = Path(f"/proc/self/task/{os.getpid()}/syscall")
    ready = []

    def trigger():
        for _ in range(250):
            fields = syscall.read_text().split()
            if fds:
                blocked = len(fields) > 2 and fields[0] == "73" and int(fields[2], 0) == fds
            else:
                blocked = fields and fields[0] == "115"
            if blocked:
                action()
                ready.append(True)
                return
            time.sleep(.003)

    worker = threading.Thread(target=trigger)
    worker.start()
    wait(kind)
    worker.join()
    assert ready, (kind, fds)


for _ in range(2):
    fd = os.open("/dev/uinput", os.O_RDWR | os.O_NONBLOCK)
    # H700 identity, both sticks and all buttons. No force-feedback device.
    fcntl.ioctl(fd, 0x405c5503, struct.pack("<HHHH80sI", 25, 18507, 5343, 256, b"H700 Gamepad", 0))
    for kind in (1, 3):
        fcntl.ioctl(fd, 0x40045564, kind)
    for key in (304, 305, 307, 308, *range(310, 319), *range(544, 548)):
        fcntl.ioctl(fd, 0x40045565, key)
    for axis in (0, 1, 3, 4):
        fcntl.ioctl(fd, 0x40045567, axis)
        fcntl.ioctl(fd, 0x401c5504, struct.pack("<H2x6i", axis, 0, -32767, 32767, 0, 0, 0))
    drive(ADDED, 2, lambda: fcntl.ioctl(fd, 0x5501))
    pad = c.c_void_p(sdl.SDL_JoystickOpen(0))
    assert pad, sdl.SDL_GetError()
    drive(BUTTON, 3, lambda: os.write(fd, struct.pack("<qqHHi", 0, 0, 1, 311, 1) + bytes(24)))
    assert event.raw[12:14] == bytes([5, 1])
    drive(REMOVED, 3, lambda: os.close(fd))
    sdl.SDL_JoystickClose(pad)
    assert sdl.SDL_NumJoysticks() == 0

# A virtual controller has no evdev descriptor. Its changes need polling.
index = sdl.SDL_JoystickAttachVirtual(1, 0, 1, 0)
assert index == 0
wait(ADDED)
pad = c.c_void_p(sdl.SDL_JoystickOpen(index))
assert pad
drive(BUTTON, 0, lambda: sdl.SDL_JoystickSetVirtualButton(pad, 0, 1))
assert event.raw[12:14] == bytes([0, 1])
sdl.SDL_JoystickClose(pad)
assert sdl.SDL_JoystickDetachVirtual(index) == 0
wait(REMOVED)
sdl.SDL_DestroyWindow(window)

# Without a GPU the SDL software renderer still tries an accelerated
# framebuffer, then recreates the Wayland window on failure.
sdl.SDL_SetHint(b"SDL_RENDER_DRIVER", b"software")
sdl.SDL_CreateRenderer.restype = c.c_void_p
for _ in range(2):
    window = c.c_void_p(sdl.SDL_CreateWindow(b"fallback", 0, 0, 320, 240, 4))
    assert window, sdl.SDL_GetError()
    renderer = c.c_void_p(sdl.SDL_CreateRenderer(window, -1, 0))
    if renderer:
        sdl.SDL_DestroyRenderer(renderer)
    else:
        assert sdl.SDL_GetError()
    sdl.SDL_DestroyWindow(window)
sdl.SDL_Quit()
print("PASS controller wait, reconnect and Wayland renderer fallback")
