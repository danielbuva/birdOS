# RG34XX-SP passive cooling maps

**Installed since build 12, CPU only (dani, 2026-12-22). Its effect under load is
not checked yet ([B4](HANDHELD_CHECKS.md#3-on-b-speed-and-power)).**
[cpu-cooling.dtso](../tools/system/cpu-cooling.dtso) is the last overlay
[kernel.sh](../tools/system/kernel.sh) applies. It is the CPU half of the
change below, as one overlay: the warm map and the hot map without the GPU
tuple, and no `#cooling-cells` on the GPU. The shipping DTB moves from
`31359745…` to `cd9d2648…` (49,204 to 49,444 B), HDMI-off from `19b4392f…`
to `b75d0b5f…`; both SD-only pins move with them. Host only: the pinned
7.0.11 tree and ROCKNIX patches rebuilt `f3a42739…` and `31359745…` byte for
byte with the tree's own dtc and fdtoverlay before the overlay was added, and
`test-thermal-cooling-dtb.py` passes on the new DTB and applies the overlay
to a copy of the board's CPU zone. Nothing below has been measured on a device.
Add the GPU tuple only if B's CPU-only trial shows the GPU zone still climbs.

**Proposed (board task 26).** The CPU part is now in the build, as above.
Keep the pinned Linux 7.0.11 H700 tree and governor. The existing
CPU passive trips at 60 and 70 °C had no cooling map. Keep those
temperatures, the existing hysteresis/poll intervals and every critical
trip unchanged for the first comparison. The passive thresholds are
**provisional**, not established RG34XX-SP comfort or safety limits.
Holding them constant isolates the effect of connecting the cooling
devices. We can choose hysteresis and thresholds after B's settled traces.

## Source basis

- The board DTS inherits the H616 CPU zone (THS channel 2). Its
  `cpu_threshold` and `cpu_target` trips are passive;
  `cpu_critical` remains 110 °C. The separate GPU zone stays unchanged.
  The patched base DTB shows no maps under either zone.
- The pinned source's [thermal-zones binding](https://github.com/gregkh/linux/blob/v7.0.11/Documentation/devicetree/bindings/thermal/thermal-zones.yaml)
  defines `trip` and a list of `cooling-device` phandles with lower/upper
  state bounds. The [H616 CPU OPP table](https://github.com/gregkh/linux/blob/v7.0.11/arch/arm64/boot/dts/allwinner/sun50i-h616-cpu-opp.dtsi)
  has `opp-shared`. The cooling driver takes the node of the policy's
  representative CPU ([cpufreq_cooling.c:648–670](https://github.com/gregkh/linux/blob/v7.0.11/drivers/thermal/cpufreq_cooling.c#L648-L670)).
  Listing all four valid CPU phandles covers the shared policy whichever
  CPU represents it; it does not create four frequency domains.
- **Panfrost does attempt to register a cooling device on this pin.**
  After OPP/devfreq initialization,
  [panfrost_devfreq.c:208–221](https://github.com/gregkh/linux/blob/v7.0.11/drivers/gpu/drm/panfrost/panfrost_devfreq.c#L208-L221)
  calls `devfreq_cooling_em_register`; it logs a failure and proceeds
  without cooling if registration fails. That API binds the GPU's OF
  node ([devfreq_cooling.c:523–547](https://github.com/gregkh/linux/blob/v7.0.11/drivers/thermal/devfreq_cooling.c#L523-L547)).
  The resolved host config has `CPU_FREQ_THERMAL`, `DEVFREQ_THERMAL`,
  `DRM_PANFROST` and step-wise thermal control. The inherited H700 GPU
  has an OPP table and the [binding](https://github.com/gregkh/linux/blob/v7.0.11/Documentation/devicetree/bindings/gpu/arm,mali-bifrost.yaml#L95-L96)
  permits two cooling cells. Actual registration/binding is a device
  check, not established by a DTB.
- State 0 is unthrottled. The warm CPU trip allows the first frequency
  cap, not full throttling. The hot trip allows stronger CPU cooling
  and at most the first GPU cap as heat from both blocks shares the
  enclosure. Test CPU-only first (omit the final GPU tuple) to tell
  whether GPU intervention buys anything. Check the GPU's own zone
  separately; this patch does not attach a passive trip to it.

## Exact change for a disposable build

Append to the patched board DTS
`arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg34xx-sp.dts`.
The H616 include already supplies the thermal constants.

```dts
&{/thermal-zones/cpu-thermal} {
	cooling-maps {
		map-cpu-warm {
			trip = <&cpu_threshold>;
			cooling-device = <&cpu0 0 1>, <&cpu1 0 1>,
					 <&cpu2 0 1>, <&cpu3 0 1>;
		};

		map-cpu-hot {
			trip = <&cpu_target>;
			cooling-device = <&cpu0 0 THERMAL_NO_LIMIT>,
					 <&cpu1 0 THERMAL_NO_LIMIT>,
					 <&cpu2 0 THERMAL_NO_LIMIT>,
					 <&cpu3 0 THERMAL_NO_LIMIT>,
					 <&gpu 0 1>;
		};
	};
};

&gpu {
	#cooling-cells = <2>;
};
```

**Verified (host only, Debian AArch64 GCC 14.2.0-19 / binutils 2.44):**
Follow the existing kernel recipe through the target DTB, copy the
patched DTS directory, append the change above and run the same
preprocessor and DTC (outputs are before the crash-log overlay):

```sh
# LINUX points to the recipe's patched kernel tree; DTS to the copied directory.
name=sun50i-h700-anbernic-rg34xx-sp
cc -E -nostdinc -I "$LINUX/scripts/dtc/include-prefixes" -undef -D__DTS__ \
  -x assembler-with-cpp "$DTS/$name.dts" -o candidate.pp
"$LINUX/scripts/dtc/dtc" -@ -b 0 -i "$DTS" -i "$LINUX/scripts/dtc/include-prefixes" \
  -o candidate.dtb candidate.pp
"$LINUX/scripts/dtc/dtc" -q -I dtb -O dts candidate.dtb >candidate.dts
python3 kernel/rocknix/tests/test-thermal-cooling-dtb.py candidate.dtb
```

Control: 49,010 B, with the recipe's expected SHA-256 `f3a42739…`.
Proposal: 49,278 B (+268 B), SHA-256
`0b4be0ef94dc34112b67fa408e89ae4fb1f79b9235c81c4f75daffa1610b1713`.
Decompilation resolved trip phandles `0x48`/60 °C and `0x49`/70 °C,
CPU phandles `0x08–0x0b`, and GPU phandle `0x4a`. The warm map has four
`0 1` bounds; the hot map has four `0 0xffffffff` bounds and `0 1` for
the GPU. Both DTBs retain the same 110 °C CPU critical temperature.
The existing board checker and the new passive-map host check passed on
the proposal; the latter reported both missing mappings on the control.
Its synthetic fixture catches a missing device and a map pointing to
the wrong trip. This is not a schema-wide check or evidence of cooling.

**Needs owner review / B (G6):** On a known-recoverable build, confirm
cooling device registration, trip bindings, and observed CPU/GPU
frequency and cooling-state changes under sustained matched loads.
Compare control, CPU-only and CPU+GPU, holding game, scene, power, ambient
temperature and governor fixed. Record settled and peak CPU/GPU/skin
temperatures, frame-time tails, missed vblanks and audio underruns; check
cooling releases its caps after the load and does not oscillate at the
existing zero-hysteresis thresholds. Reject unexpected throttling in
normal play, lost frames/sound, missing bindings or any hotter steady
state. Don't deliberately approach the critical trip.
