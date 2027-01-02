# H700 silicon and handheld reference

**Source analysis — BE1/BE2, checked 2027-01-02.** This is a public-specification
reference, not a hardware measurement, benchmark, compatibility promise or
guide to changing board configuration. Silicon capabilities, software that
describes a device, and the physical retail product are distinct evidence.
Supplier pages describe a named product at a point in time; they do not
establish the bill of materials of every unit.

## BE1. CPU, graphics and SoC

| Topic | Public evidence | Limits of that evidence |
| --- | --- | --- |
| CPU architecture | [Arm Cortex-A53 product page](https://www.arm.com/products/silicon-ip-cpu/cortex-a/cortex-a53) and [technical reference manual DDI0500](https://support.arm.com/documentation/ddi0500/d/introduction/about-the-cortex-a53-processor): Armv8-A, AArch32/AArch64, floating-point and Advanced SIMD (NEON); a cluster may have one to four cores. The [Allwinner H700 brief, p. 1](https://www.allwinnertech.com/uploads/pdf/2021070513595227.pdf#page=1) specifies four A53 cores. | Arm IP options and CPU architectural compatibility do not establish which optional extensions are available to a particular process or ABI. |
| Execution | [Arm's Cortex-A53 architectural overview](https://developer.arm.com/community/arm-community-blogs/b/architectures-and-processors-blog/posts/the-top-5-things-to-know-about-cortex-a53) describes an eight-stage in-order pipeline, dual-issue capability and a 512-entry main TLB. | Not an instruction-timing table or a claim that arbitrary instructions issue in pairs. |
| CPU caches | [Arm IP configuration comparison](https://developer.arm.com/additional-resources/compare-ip-for-cortex-a-premium-cpus) specifies configurable L1 instruction/data caches (8–64 KB each) and L2 (128 KB–2 MB). The [Linux H616 common DTSI](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/allwinner/sun50i-h616.dtsi) describes 32 KiB instruction cache and 32 KiB data cache per core, 64-byte lines, and a unified shared 256 KiB L2. The [RG35XX 2024 DTS](https://linux.googlesource.com/linux/kernel/git/torvalds/linux/+/refs/heads/master/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-2024.dts) includes that description. | Linux source declaration for this family, not a fresh CPU-register observation, memory bandwidth, or a latency measurement. |
| Clock | Anbernic's published product specifications for all 12 models below list 1.5 GHz. The [June 2024 Linux CPU-frequency patch discussion](https://lists.infradead.org/pipermail/linux-arm-kernel/2024-June/933097.html) distinguishes H700 speed bins and supported CPU operating points. | No claim that every frequency is sustained under gameplay, every bin supports identical settings, or the CPU can always run at the maximum. |
| GPU | [Arm Mali-G31 product page](https://www.arm.com/products/silicon-ip-multimedia/gpu/mali-g31) identifies G31 as Bifrost graphics IP; [Allwinner H700 brief, p. 1](https://www.allwinnertech.com/uploads/pdf/2021070513595227.pdf#page=1) specifies its MP2 configuration and advertises GLES 3.2 and Vulkan 1.1. [Arm Bifrost shader-core overview](https://developer.arm.com/community/arm-community-blogs/b/mobile-graphics-and-gaming-blog/posts/the-mali-gpu-an-abstract-machine-part-4---the-bifrost-shader-core) describes the GPU execution architecture. [Arm's tile rendering explanation](https://developer.arm.com/community/arm-community-blogs/b/mobile-graphics-and-gaming-blog/posts/the-mali-gpu-an-abstract-machine-part-2---tile-based-rendering) explains why tile-local color/depth/stencil storage reduces external framebuffer traffic. | Do not assign an H700 GPU clock, texture throughput, cache capacity, sustainable memory rate or rendering time without a source specific to the integrated chip. |
| Graphics software support | [Mesa Panfrost documentation](https://docs.mesa3d.org/drivers/panfrost.html) checked 2027-01-02 groups G31 with Bifrost v7; its current table lists GLES 3.1, GL 3.1, Vulkan 1.3 and OpenCL 3.0 for that group. The GLES conformance footnote links a G52 submission, not G31; the Vulkan conformance footnote links a G610 submission. Mesa expressly distinguishes experimental PanVK support and warns it is not guaranteed. | Arm/Allwinner advertised API versions and a Mesa family table do not establish exposed features, correctness or Khronos conformance for G31 on a specific handheld, Mesa version or kernel. |
| Memory and storage interfaces | [Allwinner brief, p. 1](https://www.allwinnertech.com/uploads/pdf/2021070513595227.pdf#page=1): external DRAM interface is 32-bit, with DDR3/DDR3L/DDR4, LPDDR3/LPDDR4 support and a stated maximum 4 GB; SD 3.0 and eMMC 5.0 interfaces are supported. | A maximum or interface capability is not fitted capacity, actual DRAM technology or card performance. All 12 named Anbernic product specs describe two TF/microSD slots; this is distinct from eMMC support in the silicon. |
| Display engine versus GPU | [Allwinner brief, pp. 1–2](https://www.allwinnertech.com/uploads/pdf/2021070513595227.pdf#page=2) describes independent display hardware with compositing/scaling, AFBC, color conversion and RGB/LVDS/HDMI/CVBS outputs. [Linux display maintainer's June 2024 RFC](https://lists.infradead.org/pipermail/linux-arm-kernel/2024-June/933133.html) identifies the DE3.3 engine and [February 2025 LCD patch series](https://lists.infradead.org/pipermail/linux-arm-kernel/2025-February/1001400.html) describes H700 RGB/LVDS pins and timing-controller integration. [Mesa](https://docs.mesa3d.org/drivers/panfrost.html) distinguishes Mali rendering from the display controller. | A scene rendered correctly offscreen does not validate scanning, physical refresh rate, panel orientation, display timing, or external display connection. Patch proposals are evidence of what their author describes, not necessarily merged support. |
| Video engine | [Allwinner brief, pp. 1–2](https://www.allwinnertech.com/uploads/pdf/2021070513595227.pdf#page=2): advertised maximum decode for H.265 Main10 is 4K/60 or 6K/30; VP9 Profile 2 up to 4K/60; H.264 up to 4K/30. The H.264 encoder is listed at 4K/25 or 1080p/60. | Codec profile, buffers, kernel driver and application integration determine what is actually available. Does not imply games run at these rates. |
| Audio and I/O | [Allwinner brief, p. 2](https://www.allwinnertech.com/uploads/pdf/2021070513595227.pdf#page=2) describes two DAC channels, an internal mixer, I2S/PCM/TDM interfaces, PWM and ADCs, USB 2.0 host/OTG, SDIO, and Ethernet MAC capability. | Board wiring, the audio path and drivers determine actual PCM channels/rates, speaker/headphone routing, radio availability and peripheral access; these are not universally exposed just because the chip supports them. |

## BE2. Physical product differences

All screens below are advertised as IPS; the aspect ratio column describes the
published landscape pixel geometry, not framebuffer scan orientation. Radio
**dual-band** means the manufacturer lists 2.4/5 GHz Wi-Fi (802.11 a/b/g/n/ac)
and Bluetooth 4.2. **HD** means a manufacturer-advertised TV output, not a
confirmed specific HDMI mode. Stick counts and control placement come from
official product images, descriptions, or Linux source. Each row links the
underlying manufacturer page and additional source where it supplies more
detail.

| Model | Screen and shape | Advertised RAM | Stick / button differences | Radio | Video out | Source |
| --- | --- | --- | --- | --- | --- | --- |
| RG34XX SP | 3.4 in, 720×480, 3:2; clamshell | 2 GB LPDDR4 at launch; later listing 1 GB with type unspecified (conflict) | Two sticks; front Menu and Start/Select; L1/L2/R1/R2 on hinge edge; Hall lid switch | Dual-band | HDMI | [Launch (2025-05-07)](https://anbernic.com/a/shop/content/articles/news/rg34xxsp-debuts), [later product](https://win.anbernic.com/product/589.html), [controls photo](https://win.anbernic.com/uploads/ueditor/20250519/2-2505191JRA11.jpg) |
| RG34XX | 3.4 in, 720×480, 3:2; horizontal | 1 GB LPDDR4 | No sticks; Start/Select left of screen; face buttons right; shoulder controls | Dual-band | HD | [Product](https://win.anbernic.com/product/517.html), [controls photo](https://win.anbernic.com/uploads/ueditor/20241220/2-2412201R341X1.jpg) |
| RG SP | 3.4 in, 720×480, 3:2; clamshell | 1 GB, type unspecified | No sticks; front Menu and Start/Select; four shoulder buttons; Hall lid switch | Dual-band | HD | [Product](https://anbernic.com/a/shop/products/rg-sp), [maker announcement](https://anbernic.com/a/shop/content/articles/news/anbernic-rg-sp-first-look), [controls photo](https://win.anbernic.com/uploads/ueditor/20260811/2-260Q1112503647.jpg) |
| RG35XX 2024 | 3.5 in, 640×480, 4:3; vertical | 1 GB LPDDR4 | No sticks; front Menu and Start/Select; rear L1/L2/R1/R2 | No Wi-Fi/Bluetooth (maker explicitly says so) | HDMI | [Product](https://win.anbernic.com/product/332.html), [family guide of April 2024](https://anbernic.com/en-ca/blogs/news/differences-and-similarities-about-rg35xx-series), [controls photo](https://win.anbernic.com/uploads/ueditor/20240418/2-24041QHK5563.jpg) |
| RG35XX Plus | 3.5 in, 640×480, 4:3; vertical | 1 GB LPDDR4 | No sticks; shares base digital gamepad definition with 2024 in the published Linux tree | Dual-band | HD | [Product listing (archived search snapshot)](https://anbernic.com/en-gb/products/rg35xx-plus?variant=44209583227137), [family guide](https://anbernic.com/en-ca/blogs/news/differences-and-similarities-about-rg35xx-series), [Linux Plus DTS](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-plus.dts), [display maintainer's account](https://lists.infradead.org/pipermail/linux-arm-kernel/2024-June/933133.html) |
| RG35XX H | 3.5 in, 640×480, 4:3; horizontal | 1 GB LPDDR4 (family guide) | Two sticks, Select/Start above D-pad/face buttons, shoulder controls | Dual-band | HDMI | [Product](https://win.anbernic.com/product/364.html), [family guide](https://anbernic.com/en-ca/blogs/news/differences-and-similarities-about-rg35xx-series), [controls photo](https://win.anbernic.com/uploads/ueditor/20240106/2-2401061433094L.jpg) |
| RG35XX SP | 3.5 in, 640×480, 4:3; clamshell | 1 GB, type unspecified | No sticks; front Menu and Start/Select, four shoulder buttons; Hall lid switch | Dual-band | HDMI | [Product](https://win.anbernic.com/product/409.html), [controls photo](https://win.anbernic.com/uploads/ueditor/20240518/2-24051Q13I93L.jpg) |
| RG35XX Pro | 3.5 in, 640×480, 4:3; vertical | 1 GB LPDDR4 (maker technical page) | Two sticks under D-pad and ABXY; rear shoulder controls | Dual-band | HD | [Product](https://win.anbernic.com/product/605.html), [controls photo](https://win.anbernic.com/uploads/ueditor/20250612/2-250612111U3411.jpg) |
| RG40XX H | 4.0 in, 640×480, 4:3; horizontal | 1 GB LPDDR4 (maker announcement) | Two RGB-lit sticks, Menu below left stick, Start/Select below right, shoulder controls | Dual-band | HDMI | [Product](https://win.anbernic.com/product/439.html), [announcement](https://anbernic.com/en-de/blogs/news/rg40xx-h), [controls photo](https://win.anbernic.com/uploads/ueditor/20240719/2-240G9135Gc28.jpg) |
| RG40XX V | 4.0 in, 640×480, 4:3; vertical | 1 GB LPDDR4 | One RGB-lit left stick; digital face controls; four rear shoulder buttons | Dual-band | HDMI | [Product](https://win.anbernic.com/product/451.html), [controls photo](https://win.anbernic.com/uploads/ueditor/20240901/2-240Z115051R49.jpg) |
| RG CubeXX | 3.95 in, 720×720, 1:1; horizontal | 1 GB LPDDR4 | Two RGB-lit sticks, circular D-pad, front Menu and Start/Select, shoulder controls | Dual-band | HDMI | [Product](https://win.anbernic.com/product/486.html), [launch announcement](https://anbernic.com/en-fr/blogs/news/rg-cubexx), [controls photo](https://win.anbernic.com/uploads/ueditor/20241022/2-2410221K5294S.jpg) |
| RG28XX | 2.83 in, 640×480, 4:3; compact horizontal | 1 GB, type unspecified | No sticks; front Start/Select, top Menu, four shoulder buttons | No built-in radio advertised; product sheet omits Wi-Fi/Bluetooth, maker excludes Wi-Fi hotspot use | HDMI | [Product](https://win.anbernic.com/product/395.html), [maker notice](https://anbernic.com/blogs/news/system-update-notification), [controls photo](https://win.anbernic.com/uploads/ueditor/20240426/2-240426100325133.jpg) |

The April 2024 [Anbernic guide](https://anbernic.com/en-ca/blogs/news/differences-and-similarities-about-rg35xx-series)
identifies the original 2023 RG35XX as Cortex-A9/PowerVR with 256 MB DDR3.
It is not the H700 RG35XX 2024. The [manufacturer's current catalogue](https://anbernic.com/en-ca)
identifies the newer RG 35 as RK3326, also not H700. RG SP is a separate name
from RG35XX SP and RG34XX SP. A similarly named device does not establish
hardware identity.

## What the public device sources add

- **Panel controller:** the Linux display maintainer's
  [June 2024 RFC](https://lists.infradead.org/pipermail/linux-arm-kernel/2024-June/933133.html)
  describes RG35XX 2024/Plus/H/SP then known to the author as 3.5-inch
  WL-355608-A8 LCD variants, controlled using RGB/SPI and NV3052 (or compatible
  clone); a [February 2025 submission](https://lists.infradead.org/pipermail/linux-arm-kernel/2025-February/1001437.html)
  identifies NV3052C for RG35XX. This does not establish the panel controller
  for later revisions of those devices or any of the other eight designs.
  The product-level table therefore does not equate its advertised pixels
  with a panel part number or transport.
- **Digital and analog controls:** the mainline
  [2024 DTS](https://linux.googlesource.com/linux/kernel/git/torvalds/linux/+/refs/heads/master/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-2024.dts)
  (blob 1a750c5f6faca7ff0f2217ea1bb9b20b93147395 at retrieval) describes GPIO
  gamepad keys for all four directions, ABXY, L1/L2/R1/R2, Menu, Select and
  Start, plus separate volume keys.
  [H DTS](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-h.dts)
  adds four ADC joystick axes. [SP DTS](https://linux.googlesource.com/linux/kernel/git/torvalds/linux/+/refs/heads/master/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-sp.dts)
  (blob 0cf16dc903cd6a2288aaa4a2a5d541fef3cd6ecf at retrieval) declares a lid-switch
  input and external PCF8563 RTC. The presence of a Hall **lid sensor** cannot
  be used to infer Hall-effect **sticks**, electrical travel, dead zone or
  input sampling latency.
- **Radio:** [Plus DTS](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-plus.dts)
  describes RTL8821CS Wi-Fi over SDIO and Bluetooth over UART. H and 35XX SP
  include the Plus tree. Do not infer the radio chip of the other models
  (or the radio module in every manufactured batch) from this inheritance.
  A 2.4 GHz external controller dongle is not evidence of an internal radio.
- **RAM:** the RG34XX SP launch announcement explicitly listed 2 GB LPDDR4;
  its later English technical sheet explicitly lists 1 GB. This is a
  documented conflict, not proof of how much memory a particular serial
  number has or which kind is fitted. Even where a product page says LPDDR4,
  memory vendor, physical density, bus wiring and later changes are not
  established. Neither model name nor color alone is a sufficient memory
  identifier.
- **Video:** published RG35XX display work describes the DesignWare HDMI 2.0
  path in that family; Allwinner advertises an HDMI 2.0a transmitter for
  H700. Neither citation proves a given adapter cable, EDID/mode, amount of
  audio support or concurrent panel/TV operation on all boards.

## Unknown until checked for a particular hardware revision

The available public manufacturer pages establish the advertised geometry,
capacity and external controls. They do **not** establish a reliable panel
revision list, native scan timing/physical refresh or transfer orientation,
backlight curve, display behavior after resume, all individual stick sensor
types/calibration/click capabilities, radio module revisions, real antenna
behavior, DRAM part number/type for each batch, exact usable RAM, boot
medium latency, effective frequency under temperature/load, GPU features as
exposed by the selected driver, power draw or audio/output latency.

Those are separate verification tasks on named units and approved software
builds. Host/guest conformance can establish the results of public API tests
on the tested execution stack; it does not answer these physical questions.
No project figures, measurements, model output or firmware comparison were
used here.
