# H700 public facts and limits

Historical links to revision `42b42f23` are evidence only; the files
were removed from current main and are not current commands or inputs.

**Analysis / source-verified, not a new device measurement.** Review baseline
`bf32a6b2`; external sources checked 2027-01-02 UTC. Scope: RG34XX SP
first, H700 family where the evidence establishes a shared SoC property.
The vendor's ceiling, a driver's advertised capability, a workload's actual
requirement, and a measurement of a particular handheld are different facts.

## CPU and memory

- **Vendor:** Allwinner's H700 brief (document ID H700 brief-200304,
  [manufacturer PDF](https://www.allwinnertech.com/uploads/pdf/2021070513595227.pdf))
  describes four Cortex-A53 CPU cores, a Mali-G31 MP2 GPU, a 32-bit DRAM
  interface supporting DDR3/DDR3L/DDR4/LPDDR3/LPDDR4, and a maximum capacity
  of 4 GB. These describe silicon capabilities, not the board's populated RAM
  or sustained bandwidth.
- **Vendor, board:** Anbernic's [RG34XX SP launch announcement](https://anbernic.com/en-gb/blogs/news/rg34xxsp-debuts)
  advertised 2 GB LPDDR4; its [current Chinese product page](https://win.anbernic.com/chanpin/588.html)
  specifies 1 GB instead. Both advertise a 1.5 GHz four-core CPU and
  720 × 480 screen. The published specifications are inconsistent on RAM
  capacity, and do not establish the population of a particular unit.
  Build-time specialization must not assume every 34XX SP has 2 GB.
- **Upstream source:** Linux v7.3's
  [H700 RG35XX-2024 device tree](https://github.com/torvalds/linux/blob/v7.3/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-2024.dts)
  includes the [H616 SoC description](https://github.com/torvalds/linux/blob/v7.3/arch/arm64/boot/dts/allwinner/sun50i-h616.dtsi).
  The latter describes per-core 32 KiB instruction and 32 KiB data L1,
  64-byte cache lines, and 256 KiB shared L2. Dividing capacity by the
  declared line size and sets gives 2-way I-L1, 4-way D-L1, and 16-way L2
  associativity. This is an inference from that description, not a cache
  probe on the target board.
- **Architecture:** Arm's [CPU architecture overview](https://developer.arm.com/-/media/Files/pdf/graphics-and-multimedia/ARM_CPU_Architecture.pdf#page=13)
  and [Cortex-A53 description](https://developer.arm.com/community/arm-community-blogs/b/architectures-and-processors-blog/posts/the-top-5-things-to-know-about-cortex-a53)
  establish an in-order, limited dual-issue Armv8-A CPU, supporting AArch32
  and AArch64. The A53 is not a wide out-of-order desktop core. Removing
  unnecessary operations and avoiding working-set growth are plausible
  optimizations, but neither ISA instruction count nor a QEMU dispatch count
  determines physical elapsed time.
- **Inferred ceiling, not a benchmark:** at the advertised 1.5 GHz, one
  core has 25 million nominal cycles in a 60 Hz frame interval; that is
  neither an instruction count nor a promise of sustained frequency,
  bandwidth, or four-core scaling. Actual memory capacity available after
  reserves, effective bandwidth, cache contention and sustained CPU/GPU
  throughput require matched measurements.

## Display and graphics

- **Vendor:** the screen's 720 × 480 active resolution is common to the two
  Anbernic descriptions above (3:2); neither states the physical refresh
  rate. The Allwinner brief lists a separate display compositor, scaling
  and multiple output interfaces; its RGB/LVDS/HDMI maxima are not limits
  demonstrated on this built-in panel.
- **Upstream source:** Linux v7.3's
  [sun8i mixer](https://github.com/torvalds/linux/blob/v7.3/drivers/gpu/drm/sun4i/sun8i_mixer.c)
  and [display binding](https://github.com/torvalds/linux/blob/v7.3/Documentation/devicetree/bindings/display/allwinner,sun8i-a83t-de2-mixer.yaml)
  define H616 DE33 with three UI and one video logical layer and the
  driver's format mapping includes XRGB8888 and RGB565. This is not a
  guarantee of every plane/format/scaler combination on this handheld.
  The public SoC description and mixer support alone do not establish
  the exact RG34XX SP board's enabled pipeline. GPU rendering and the
  display controller's scanout/composition are separate work.
- **Vendor/API:** Arm's [G31 announcement](https://developer.arm.com/community/arm-community-blogs/b/mobile-graphics-and-gaming-blog/posts/mainstream-mobile-bringing-premium-experiences-to-millions-more-consumers)
  establishes the Bifrost architecture; the H700 brief advertises GLES 3.2
  and Vulkan 1.1. [Mesa's Panfrost feature matrix](https://docs.mesa3d.org/drivers/panfrost.html)
  (live page, not the pinned birdOS driver) lists the G31 family as
  supporting GL/GLES 3.1, Vulkan 1.3 and OpenCL 3.0. Its conformance
  footnotes are for specific tested GPUs, not blanket G31 certification.
  None of these claims proves our driver build presents a working Vulkan
  device, a particular extension, or good frame pacing.
- **Inferred active-pixel payload:** 720 × 480 × 4 = 1,382,400 B for one
  XRGB8888 picture; RGB565 is 691,200 B. At a *hypothetical* 60 Hz, single
  tight packed scans alone would carry 82.944 or 41.472 MB/s respectively;
  at 120 Hz double those values. Frame intervals are 16.67 and 8.33 ms.
  These omit pitch, blanking, compression, extra buffers, rendering, reads
  and writes. They are not DRAM bandwidth estimates or recommendations to
  change the display mode.
- **Earlier project record:** [display refresh research](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/docs/DISPLAY_REFRESH_PROPOSAL.md)
  distinguishes B's advertised 120 Hz mode from a measured physical refresh.
  [Plane display research](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/docs/PLANE_DISPLAY.md) documents the project-specific
  direct-plane experiments. An advertised mode or API flag cannot establish
  visible timing, input-to-photon latency, or support on all panel revisions.

## Video

- **Vendor:** H700's dedicated video engine is advertised for HEVC Main10
  and VP9 Profile 2 at up to 4K60, H.264 up to 4K30, and H.264 encoding up
  to 4K25 or 1080p60. The brief does not claim AV1 decode. These limits
  are not blanket guarantees for every profile, pixel format, container,
  application or board.
- **Upstream source:** the [v7.3 Cedrus driver](https://github.com/torvalds/linux/blob/v7.3/drivers/staging/media/sunxi/cedrus/cedrus.c)
  lacks an H616 match; the
  [v7.4 driver](https://github.com/torvalds/linux/blob/v7.4/drivers/staging/media/sunxi/cedrus/cedrus.c)
  matches H616 with H6-variant capabilities, and the
  [v7.4 device tree](https://github.com/torvalds/linux/blob/v7.4/arch/arm64/boot/dts/allwinner/sun50i-h616.dtsi)
  describes its decoder. That driver's capabilities include MPEG-2,
  H.264, HEVC (including 10-bit), and VP8. The control checks constrain
  supported chroma and bit depth. VP9 and H.264 encode are not listed in
  that decoder capability set. The vendor VE list cannot be substituted
  for the driver's actual codecs or assumed to be present in an earlier
  pinned kernel.
- **Inferred:** a tight 1920 × 1080 8-bit NV12 frame occupies 3,110,400 B;
  24 such frames/s carry 74.65 MB/s before reference surfaces, stride,
  copies and display conversion. Hardware decode does not make these
  costs disappear. The [existing video decode work](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/docs/VIDEO_DECODE.md)
  separates guest negotiation from real decoded pictures. An app's
  userspace decode path, picture equivalence, memory peak, frame deadlines
  and actual energy still need evidence.

## Audio

- **Vendor:** the H700 brief describes serial audio interfaces, analog
  codec output and mixing. Board routing, speaker/headphone support,
  recording capability and effective latency must be established separately.
- **Upstream source:** the Linux v7.3
  [sun4i codec driver](https://github.com/torvalds/linux/blob/v7.3/sound/soc/sunxi/sun4i-codec.c)
  declares an H616 playback-only DAI, one or two channels, discrete sample
  rates including 8–48, 96 and 192 kHz, 16/32-bit little-endian containers
  and 24 significant bits. These describe the driver interface, not
  verified hardware capabilities of every product output. A serial audio
  interface's chip-level feature list likewise says nothing about an actual
  microphone or accessory.
- **Inferred:** at 48 kHz, 128, 256, and 1024 frames span 2.67, 5.33,
  and 21.33 ms. A single PCM period's duration is not end-to-end audio
  latency; it excludes other queues, emulator scheduling, mixing, and
  analog response. Compare [audio session tests](../AUDIO_SESSION.md) at
  matched sound and behavior before accepting a faster path.

## Power and storage

- **Vendor:** Anbernic lists a 3300 mAh battery, roughly six hours of play,
  and lid detection. These are marketing specifications, not a matched
  energy test. The Allwinner brief specifies SD 3.0/eMMC 5.0 interfaces,
  not card read latency, write endurance, or installed throughput.
- **Upstream source:** the v7.3 H700 sibling DTS above identifies an
  AXP717 power controller; [X-Powers' product description](https://www.x-powers.com/index.php/Info/product_detail/article_id/96)
  establishes a single-cell PMIC with measurement/protection facilities.
  Linux v7.3's
  [battery driver](https://github.com/torvalds/linux/blob/v7.3/drivers/power/supply/axp20x_battery.c)
  maps the AXP717 battery current channel to charging, not a separate
  discharge measurement. The [earlier birdOS idle power record](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/docs/IDLE_POWER.md)
  independently reports B's nearly unchanged current reading (447–450 mA)
  between menu and game. That prior recorder's physical observation is
  not a new trial and does not establish consumption. Do not derive load
  watts from that channel.
- **Upstream framework:** Linux
  [CPU idle documentation](https://docs.kernel.org/admin-guide/pm/cpuidle.html)
  distinguishes idle state latency, residency and selection;
  [runtime PM documentation](https://docs.kernel.org/7.2/power/runtime_pm.html)
  describes per-device runtime power management separately from system
  suspend. The v7.3 H616 description includes distinct thermal domains
  and a GPU power domain. These describe mechanisms, not measured
  residency, current draw or suspend support of the target board.
  The [H700 RG35XX SP DTS](https://github.com/torvalds/linux/blob/v7.3/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-sp.dts)
  also describes a lid switch; it does not establish all RG34XX SP
  wake behavior. Lower wake counts and eliminated work are useful
  evidence, not battery-life measurements.

## Decisions supported by these sources

| Hypothesis | What the evidence settles | What remains open |
|---|---|---|
| Fixed RAM capacity for every 34XX SP | Vendor pages conflict, so no. | Capacity, reservations, pressure and workload on each revision. |
| Instruction counts predict gaming performance | A53 architecture supports reducing needless work, not equating counts to time. | Matched target frame deadlines, output equivalence and frequency behavior. |
| Smaller working sets and zero unnecessary optional payload | Small described caches and variable capacity make this worthwhile to investigate. | Measured installed/active memory, initialization and latency, including shared consumers. |
| GPU must render every displayed picture | Separate display composition exists; direct planes are a candidate. | Actual formats, scaling, visual equivalence and presentation timing. |
| Every unit can present 120 distinct pictures/s | Not established by the panel resolution or advertised mode. | Physical refresh and frame pacing of each panel. |
| Vulkan support automatically implies fast games | No; silicon API claims, driver features and conformance differ. | Exact pinned build, selected API tests and matched games. |
| Every codec in the SoC brief can be offloaded | No; the observed upstream Cedrus capability set differs and support is revision-dependent. | Actual driver/userspace pipeline and legally redistributable reference media. |
| Small audio buffers guarantee responsiveness | Only the mathematical duration of one buffer is known. | Sound equivalence, underruns and request-to-sound time. |
| Current gauge is a power meter | No for the documented AXP717 charging channel. | Valid independent discharge measurement and matched workloads. |
| SD interface maxima predict real latency | No; media/controller/software behavior matters. | Device reads and representative card measurements. |

**Evidence boundary:** no external instrumented RG34XX SP measurements
were independently verified in this pass. The earlier birdOS recordings
are explicitly attributed to their recorders; vendor maxima and Linux
declarations are not physical observations. No new device, electrical,
startup, firmware timing or storage experiments were performed.
