# NachOS Probe: what to take from it

**Investigation, 2026-12-22. Nothing here is built, and the probe was not run.**
It was read as an untrusted file on the Mac: the readme, the image layout and
the text inside its two programs. No code was disassembled, so what it does is
taken from its own messages and report names.

Source: `nachos-probe-01.zip` given to dani, SHA-256 `f7057f1f…d0145517`,
files dated 13 December 2026. A search of the web and of GitHub found no
project, author or source. It states **no license**.

**So nothing from it may be copied into birdOS**, code or binary. Hardware
facts and methods are ours to write again from datasheets and our own tests.

## What it is

A 96 MiB card image with no Linux in it: its own first-stage loader and a
196 KB bare-metal program, both written in Rust. The loader trains LPDDR4 only.
The program looks at the handheld, asks for every button to be pressed, writes
text reports into a `PROBE` folder on the card and blinks the LED. The user
sends the folder back to the author.

It is built around two boards, the RG35XX SP and RG35XX H. It tells them apart
by whether pins PE8 or PE9 (the stick buttons) hold high against a pull-down,
and calls everything else an SP. **It would call an RG34XX SP an RG35XX SP**
and send that model's 640×480 panel setup to our 720×480 screen.

| Report | What it reads |
| --- | --- |
| board, gpio | Each pin's registers and its level with a pull-down, then a pull-up. RTC at I2C 0x51 |
| panel | ID and status over the 3-wire SPI, each read with the data line pulled down and then up, before and after the known init |
| dram, memcheck | Geometry, clocks, controller registers, training time, a sampled memory check |
| soc | Die variant, speed bin, CPU voltage, a salted hash of the chip ID |
| pmic, battery | Every AXP717 register once, rails, charger state |
| radio, wifi, bt | SDIO card information and ID, Bluetooth chip revision over UART |
| sd1, sd2, display, buttons | Card details, display clock and timing, each button's pin and level |

What it changes, by its own account: the `PROBE` folder; the display, LED and
pins it needs; the panel's init sequence; and radio power switches, which it
says it puts back. It leaves the card serial number and the raw chip ID out of
its reports. It remembers a step that hung and skips it on the next run.

Do not run it on an LPDDR3 unit: its loader only knows LPDDR4 supply and
settings. Ours are all LPDDR4.

## For the RG34XX SP now

**Nothing to take into the build, and no reason to run it.** Linux on our units
already reads what birdOS acts on.

| Topic | birdOS today | From the probe |
| --- | --- | --- |
| Panel | [bird-panel.h](../launcher/bird-panel.h) reads the ID once in setup, then PE6 | Its pull-down then pull-up read separates "the panel answered" from "nobody drove the line". Worth it only if a revised panel turns out to read as noise |
| RAM | Detected at every start by the loader | Nothing |
| CPU speed bin | [bird-perf.h](../tools/system/bird-perf.h) infers it from the offered steps | Reads it from the chip. If setup stores the bin, read it directly instead of inferring it |
| Card moved to another handheld | [L2+R2 way out](UNIT_SETUP.md#the-start-file-is-the-answer) | A salted chip-ID hash stored at setup would let repair and L2+R2 know the handheld changed. No normal start reads it |
| Setup step that hangs | Not handled | Note each step before trying it, and skip it next time. Useful in `bird-rescue screen` on a first start |
| RTC at 0x51 | Both trees have a `pcf8563` node, its driver is [off](KERNEL_DRIVER_INVENTORY.md) | The probe expects that clock on the boards it knows. Worth one read-only I2C check on a unit |

## For a later port to all H700 devices

The method is worth more than the program.

- **A probe card that needs no working device tree.** Someone with a model we
  don't own runs it and sends back text. That is the cheapest way to support a
  board we can't hold. Ours could be a small signed Linux image instead of bare
  metal, but an unknown board is where bare metal helps: it assumes less.
- **Ask for the model, probe only what the model leaves open.** Pins cannot
  tell an RG34XX SP from an RG35XX SP, and this probe doesn't try. The
  configurator should ask which handheld it is, which picks the fixed facts at
  build time. Setup then finds only what varies within a model (panel, RAM),
  which keeps [the rule](PROVISIONING.md#per-unit-initialization).
- **Record pin pull tests from every model** before writing any detection rule,
  so a rule rests on samples of all boards rather than two.
- **Expect the radio module and panel to vary across models.** Its list of
  reads above is a good checklist for what a new board's report must contain.

Before shipping anything like it: our own code, no memory or supply setting
chosen by guess, no radio power touched unless the board is known, and the
report free of serial numbers and addresses.
