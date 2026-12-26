# When birdOS lets the battery charge

The power service, `launcher/bird-powerstate.c`, reads the cable, the gauge
and the charger's switch. From them it sets the switch and how much the
cable may give. [model.blood](model.blood) is one look of the service: a
reading, an event and the time in seconds go in, `write` is what it asks the
driver to change. Input is in mA and voltage in mV. The examples use a saved
70% limit. A missing record means 80%.

[loop.blood](loop.blood) puts the service and the charger together, so that
what it asked for is what it reads next. It walks every order of a charger,
a computer, a quick replug, a gauge that wavers, a fault, a restart of the
service and deep sleep stopping the charger behind its back.

[Rules and source functions](rules.md) · [Examples](model_tests.blood)

## Result, 2026-12-26 (host, on no handheld)

- Today's code holds in every order (7,073 states, 4,412 without a limit). It
  does not charge at the limit. Below it, it charges again within ten
  seconds of another program stopping the charger. No good cable is left at
  100 mA.
- Two rules taken out are found: reading the switch each time, and
  remembering what the cable gave while the input is lowered.
- 900 of 900 random runs of the real service agree with the model:
  `python3 -B replay.py --runs 300 --seed 1`, and seeds 2 and 3.

[Sleep and power](../power-model/README.md) uses the short form of this, one
step that applies the limit. It also has the start caused by the cable.

## Left out

The driver and the power chip, how much current really flows, the low
battery shutdown, clearing a fault, and other charge services. The gauge is
taken as readable, and every write succeeds apart from a refused start of
charging.

## Run it

With Blood 0.0.21, in a copy of this folder: `blood test --show-output`.
