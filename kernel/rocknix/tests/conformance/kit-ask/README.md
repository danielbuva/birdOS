# CN: ordinary controller and keyboard text dialog equivalence

**Host.** The actual standalone `bird-ask` utility accepts an `ask`
invocation, constructs its real text-entry screen with the shared kit,
and prints its answer and process exit status. The documented
[`kit_open_inside` window seam](../../../../../apps/kit/README.md#inside-a-program-that-has-its-own-window)
supplies fictional public kit events instead of a keyboard or panel. The
adapter intercepts only the initial `kit_open` and verifies that
`bird-ask` requests keyboard support. It records the full rendered
canvas immediately before the final accept or back; its ordinary layout
settings are two original fixture files and remain byte-identical.
No device, physical panel, real settings, data file, game or network
is accessed.

Run:

```sh
python3 -B kernel/rocknix/tests/test-conformance-kit-ask-input.py
```

Both routes must reach the independently prescribed process output and
exit status:

| Case | Starting text | Visible edit | Stdout | Status |
| --- | --- | --- | --- | --- |
| Edit | b | Insert 1, move left, insert 2, space and W | b2 W1 | 0 |
| Unicode | Café | Backspace the complete é, insert 1 | Caf1 | 0 |
| Back | Bird | Insert 1, explicitly go back | back | 1 |

The controller route returns the on-screen keyboard highlight and page
to their initial positions before the final accept, without changing
the answer, so the entire final raster can be compared, not just the
text field. Six matched raster pairs passed on the Linux native compiler:
three at 720×480 and three at 640×480, **1,958,400 exact paired pixels**.
All 12 actual command invocations returned the expected answer and status.
This utility has no persisted user preference; no user file is written.

The [input mapping fixture](../kit-input/README.md) separately tests raw
input-event reinterpretation; this is the subsequent app-facing dialog
comparison, not physical transport or a claim about keyboard support in
every app. Radio, TV and Files presently open the kit without its
keyboard flag. Physical discovery, mouse, hotplug, other applications,
script-loop protocol and time-dependent repeat behavior remain untested.
