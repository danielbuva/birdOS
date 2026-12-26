# Boot audit dependency disposition (analysis, 2026-12-23)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Board [expanded audit](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7986910066):
37 review-cut, 74 review-behind-menu (including repeated names), one
device-tree population. The build-15 instruction counts are not time.
This inventory uses the actual Linux 7.0.11 recipe-resolved config and
linked System.map of the clock-search trial (base `052f0c0b`, review
`4c84ee22`) and both final DTBs. It classifies the named starts, not
every software package. No active configuration is changed by this page.

**Keep** means a concrete consumer or important compatibility/protection
gate; **hold** means evidence is insufficient for removal/relocation;
**candidate** means existing source evidence supports an isolated
experiment, NOT that complete guest or board acceptance has passed.
Do not trade a shorter boot for later first app, power/safety, accessibility,
network/security, recovery or a changed device number.

## 37 review-cut starts

| Exact starts | Kernel config / source owner | Disposition |
| --- | --- | --- |
| `em_netlink_init` | ENERGY_MODEL + NET; kernel/power/em_netlink.c | Keep energy domain event API and scheduler/thermal/devfreq consumers. |
| `spmi_init` | SPMI; drivers/spmi/spmi.c | Hold generic bus; board PMIC is I2C, not proof no external consumer. |
| `qrtr_proto_init`, `qrtr_tun_init` | QRTR, QRTR_TUN; net/qrtr/af_qrtr.c, tun.c | Hold: Qualcomm transport not on either DT; tunnel registers MISC_DYNAMIC_MINOR, hence can shift others. |
| `mdio_bus_init`, `fixed_mdio_bus_init` | MDIO_BUS, FIXED_PHY; drivers/net/phy/mdio_bus.c, fixed_phy.c | Keep shared PHY/virtual fixed-link and external USB/Ethernet routes. |
| `pktsched_init`, `blackhole_init` | NET_SCHED; net/sched/sch_api.c, sch_blackhole.c | Keep normal queueing incl. selected fq_codel. |
| `nexthop_init` | INET; net/ipv4/nexthop.c | Keep routing; common inet registration. |
| `cuse_init` | CUSE, FUSE_FS; fs/fuse/cuse.c | Hold; fixed misc minor 203, module alias exists, but dynamic PortMaster/application consumer coverage incomplete. Keep FUSE and /dev/fuse. |
| `md4_mod_init`, `crypto_md5_mod_init`, `sm3_generic_mod_init`, `des_generic_mod_init`, `sm4_init`, `michael_mic_init` | CRYPTO_MD4/MD5/SM3_GENERIC/DES/SM4_GENERIC/MICHAEL_MIC; crypto/*.c | Keep encryption/legacy network and provider compatibility. SUN8I_SS also selects DES. |
| `asymmetric_key_init`, `x509_key_init`, `pkcs8_key_init`, `load_system_certificate_list` | ASYMMETRIC_KEY_TYPE, X509_CERTIFICATE_PARSER, PKCS8_PRIVATE_KEY_PARSER, SYSTEM_TRUSTED_KEYRING; crypto/asymmetric_keys/, certs/system_keyring.c | Keep all trust and signature checks, including signed Wi-Fi regulatory DB. |
| `gicv5_iwb_platform_driver_init` | ARM_GIC_V5; arch/arm64/Kconfig, drivers/irqchip | Hold; arch selection restores hidden option on olddefconfig. Do not modify shared IRQ/arch dispatch. |
| `uleds_misc_init`, `ntsync_misc_init` | LEDS_USER, NTSYNC; drivers/leds/uleds.c, drivers/misc/ntsync.c | Keep userspace LEDs/Windows compatibility; both MISC_DYNAMIC_MINOR, removal can renumber later devices. |
| `vc3_driver_init`, `vc5_driver_init` | COMMON_CLK_VC3/VC5; drivers/clk/clk-versaclock*.c | Candidate: dedicated Renesas/IDT clock ICs absent from both board DTs. Preserve H616 clock provider. |
| `blackhole_netdev_init` | NET; drivers/net/loopback.c | Keep invalidated-destination network core, used by inet blackhole device. |
| `sun4i_mdio_driver_init` | MDIO_SUN4I; drivers/net/mdio/mdio-sun4i.c | Candidate: legacy A10-compatible MDIO node absent, not shared MDIO_BUS/FIXED_PHY. |
| `gpio_keys_polled_driver_init`, `adc_joystick_driver_init` | KEYBOARD_GPIO_POLLED, JOYSTICK_ADC; drivers/input/keyboard/gpio_keys_polled.c, joystick/adc-joystick.c | Candidate: both DTs use IRQ keys and rocknix-singleadc-joypad. Keep GPIO/IIO/GPADC/HID and force feedback. |
| `dt_cpufreq_platdrv_init` | CPUFREQ_DT, CPUFREQ_DT_PLATDEV; drivers/cpufreq/cpufreq-dt*.c | Keep H700's actual Allwinner NVMEM-selected OPP driver. |
| `arch_timer_mmio_acpi_drv_init` | ARM_ARCH_TIMER; drivers/clocksource/arm_arch_timer_mmio.c | Hold source guard proposal; ACPI is off, shared timer must remain. Needs clocksource/time checks, not config-only removal. |
| `platform_mhu_driver_init` | PLATFORM_MHU; drivers/mailbox/platform_mhu.c | Candidate: Meson GXBB mailbox only; no node in either DT. |
| `stm_core_init` | STM; drivers/hwtracing/stm/core.c | Hold isolated candidate: no selected STM sources/protocols, but trace compatibility/configfs and full device numbers must be preserved. |
| `sdam_driver_init` | NVMEM_SPMI_SDAM; drivers/nvmem/qcom-spmi-sdam.c | Candidate: Qualcomm SDAM only, no matching DT; retain shared NVMEM and SPMI. |
| `gact_init_module`, `mirred_init_module` | NET_ACT_GACT/MIRRED; net/sched/act_*.c | Keep traffic control/policy and normal network capabilities. |
| `ip_auto_config` | IP_PNP; net/ipv4/ipconfig.c | Hold: local-card boot ordinarily returns after proc registration; preserve custom/recovery IP capability pending owner decision. |

## 74 review-behind-menu starts

| Exact starts | Kernel config / source owner | Disposition |
| --- | --- | --- |
| `inet_frag_wq_init`, `inet_init`, `inet_blackhole_dev_init`, `tcp_congestion_default` | INET; net/ipv4/inet_fragment.c, af_inet.c, devinet.c, tcp_cong.c | Keep shared IPv4/route/default BBR. Native PID1 starts loopback for RetroArch command traffic and local sockets. |
| `genl_init`, `net_dev_init`, `netdev_genl_init`, `sock_diag_init` | NET; net/netlink/genetlink.c, net/core/{dev,netdev-genl,sock_diag}.c | Keep generic netlink and network devices; bird-dev AF_NETLINK and network services. |
| `thermal_init`, `ths_driver_init` | THERMAL, SUN8I_THERMAL; drivers/thermal/ | Keep H616 thermal/cooling, safety throughout boot. |
| `usb_common_init`, `usb_init`, `usb_udc_init`, `usb_roles_init` | USB_COMMON, USB, USB_GADGET, USB_ROLE_SWITCH; drivers/usb/ | Keep USB recovery/card export, attached accessories and gadget role readiness. |
| `usb_phy_generic_init` | NOP_USB_XCEIV; drivers/usb/phy/phy-generic.c | Keep: active Sunxi MUSB driver programmatically registers it at sunxi.c:764, despite no DT compatible. |
| `usb_conn_driver_init`, `usb_extcon_driver_init` | USB_CONN_GPIO, EXTCON_USB_GPIO; drivers/usb/common/usb-conn-gpio.c, drivers/extcon/extcon-usb-gpio.c | Hold: no matching static nodes; runtime role/PHY and recovery path must be tested before changing. |
| `sun4i_usb_phy_driver_init`, `musb_driver_init`, `sunxi_musb_driver_init`, `gadget_cfs_init` | PHY_SUN4I_USB, USB_MUSB_HDRC, USB_MUSB_SUNXI, USB_CONFIGFS; drivers/phy/allwinner/, drivers/usb/{musb,gadget} | Keep active USB PHY/MUSB and signed repair/export (bird-usb-link.sh, bird-card-mode.sh). |
| `cec_devnode_init`, `cec_gpio_pdrv_init` | CEC_CORE, CEC_GPIO; drivers/media/cec/ | Keep CEC core; hold GPIO specific provider pending accessory/overlays, no matching static node. |
| `devfreq_init`, `devfreq_simple_ondemand_init`, `devfreq_performance_init`, `devfreq_powersave_init`, `devfreq_userspace_init` | PM_DEVFREQ and four governors; drivers/devfreq/ | Keep Panfrost's selected cooling/simple_ondemand and birdOS selectable performance/powersave/userspace paths. |
| `devfreq_event_init`, `devfreq_passive_init` | PM_DEVFREQ_EVENT, DEVFREQ_GOV_PASSIVE; drivers/devfreq/ | Candidate config experiments only; no selected event subdriver or current Panfrost passive use. Retain event/thermal provider if any consumer. |
| `init_soundcore`, `alsa_sound_init`, `alsa_timer_init`, `alsa_pcm_init`, `snd_soc_init` | SOUND, SND, SND_TIMER, SND_PCM, SND_SOC; sound/sound_core.c, sound/core/, sound/soc/ | Keep first-app PCM, sound class/major/timers, ASoC, exact sound IDs. |
| `alsa_seq_device_init`, `alsa_seq_init`, `alsa_seq_dummy_init` | SND_SEQ_DEVICE, SND_SEQUENCER, SND_SEQ_DUMMY; sound/core/seq/ | Keep MIDI/UMP, USB MIDI v2 and applications; dummy-through candidate only after proving module autoload & enumeration. |
| `alsa_sound_last_init` | SND built-in; sound/last.c | Hold: boot-list logging only, but diagnostic contract and simple owner review required. |
| `tc_filter_init` | NET_CLS; net/sched/cls_api.c | Keep packet policy, not startup-only work. |
| `ethnl_init` | ETHTOOL_NETLINK; net/ethtool/netlink.c | Keep supported adapter/link configuration and diagnostics. |
| `af_unix_init` | UNIX; net/unix/af_unix.c | Keep supervisor, D-Bus, local application IPC. |
| `netdev_led_trigger_init` | LEDS_TRIGGER_NETDEV; drivers/leds/trigger/ledtrig-netdev.c | Hold: accessible user/accessory indicator may use it. |
| `dw8250_platform_driver_init` | SERIAL_8250_DW; drivers/tty/serial/8250/8250_dw.c | Keep boot/BT UART and numbering. |
| `sun4i_tv_platform_driver_init` | DRM_SUN4I; drivers/gpu/drm/sun4i/sun4i_tv.c | Hold separate old A10 TV encoder source split; never drop shared DRM. |
| `sun8i_dw_hdmi_init` | DRM_SUN8I_DW_HDMI; drivers/gpu/drm/sun4i/sun8i_dw_hdmi.c | Keep HDMI connected-at-boot and stable card/display IDs. |
| `snd_dw_hdmi_driver_init` (AHB, GP, I2S: three linked registrations) | DRM_DW_HDMI_AHB_AUDIO/GP_AUDIO/I2S_AUDIO; drivers/gpu/drm/bridge/synopsys/ | Keep until owner verifies actual hardware config selects route; not just static DT label. |
| `panfrost_driver_init` | DRM_PANFROST; drivers/gpu/drm/panfrost/ | Keep first-app GPU and devfreq/thermal; owner readiness explicitly waits. |
| `thermal_mmio_driver_init` | THERMAL_MMIO; drivers/thermal/thermal_mmio.c | Candidate: Amazon AL-only match absent on both boards; retain THS, thermal core, cooling. |
| `hid_init`, `hid_generic_init` | HID, HID_GENERIC; drivers/hid/ | Keep USB/BT controllers/accessibility. |
| `sun8i_a33_mbus_driver_init` | ARM_SUN8I_A33_MBUS_DEVFREQ; drivers/devfreq/sun8i-a33-mbus.c | Candidate: dedicated H5/A64 matches only, both actual H700 DTs lack these; retain memory clocks/interconnect and GPU. |
| `sun20i_gpadc_driver_init` | SUN20I_GPADC; drivers/iio/adc/sun20i-gpadc-iio.c | Keep actual analog controller input and IIO. |
| `hdmi_codec_driver_init`, `sun4i_codec_driver_init`, `sun4i_i2s_driver_init` | SND_SOC_HDMI_CODEC, SND_SUN4I_CODEC, SND_SUN4I_I2S; sound/soc/{codecs,sunxi}/ | Keep internal and HDMI audio/connected first-app identities. |
| `sun4i_spdif_driver_init` | SND_SUN4I_SPDIF; sound/soc/sunxi/sun4i-spdif.c | Hold dedicated disabled node experiment, preserve IEC958/USB/HDMI and owner audio proof. |
| `nf_conntrack_standalone_init`, `nf_log_syslog_init`, `nf_nat_init`, `xt_init`, `tcpudp_mt_init`, `xt_nat_init`, `nf_defrag_init` (IPv4 and IPv6) | NF_CONNTRACK, NF_LOG_SYSLOG, NF_NAT, NETFILTER_XTABLES (including TCP/UDP matcher), NETFILTER_XT_NAT, NF_DEFRAG_IPV4/IPV6; net/netfilter/, net/{ipv4,ipv6}/netfilter/ | Keep firewall, address translation, packet policy, logging and ordering; no changes to protections. |
| `sysctl_ipv4_init`, `inet_diag_init`, `tcp_diag_init`, `inet6_init`, `packet_init` | SYSCTL, INET_DIAG/INET_TCP_DIAG, IPV6, PACKET; net/{ipv4,ipv6,packet}/ | Keep configuration, diagnostics and dual-stack/network accessory compatibility. |
| `tcp_bpf_v4_build_proto`, `udp_bpf_v4_build_proto` | NET_SOCK_MSG, BPF_SYSCALL; net/ipv4/{tcp_bpf,udp_bpf}.c | Keep stable socket/BPF functionality and protections. |

## Device tree population (analysis)

`of_platform_default_populate_init` is the 112th listed start
(drivers/of/platform.c, OF). Both exact overlaid DTBs match the recipe
(cd9d26485537…, 2b9331a65045…); each has 266 nodes, 104 with compatible
properties, 79 effectively enabled and 25 effectively disabled. The
existing population code skips nodes without required compatible, known
skipped or previously populated nodes, and refuses unavailable devices
(including parent bus recursion). Disabled DT nodes do not each create a
platform device. Conversely, the active MUSB generic PHY is created
programmatically, not from a matching DT. Do not infer board capability
from a count, delete symbols/aliases/overlays, or remove enabled nodes
without verified consumers. Both panel variants, HDMI branch, crashlog,
DRAM supply, UART1/BT and thermal overlays must continue to match.

## Experiment gate

Use isolated configs and compare full actually linked Image/compressed
bytes, module inventory, DTB hashes; do not apply a group by default.
The pinned H700 QEMU model is the next gate for both panel trees and
three PMIC bus speeds, before complete source SYSTEM guest boot/recovery
and owner hardware/accessory tests. Compare complete char/block classes,
`/proc/devices`, `/proc/misc`, tty/DRM/audio/input identities, not just
whether /init starts. Preserve the fixed 23 built-in contract, stable
input event0–4, codec, GPU and display, MMC and serial, plus attached USB/
BT/accessibility, HDMI/audio, Wi-Fi, offline repair and crashlog.
Do not make an absence-of-source evidence claim about downloaded ports.

## Isolated linked and board-model experiments (host / guest, experimental)

Seven separate candidates use the same pinned prepared Linux tree and
clock-search baseline, same Debian Clang/LLD 19.1.7 and deterministic
build identity. For each we restored that baseline config, disabled
only the named group, resolved olddefconfig and linked the complete
Image. The semantic config diff is exactly the intended symbols below;
both raw panel DTBs are byte-identical in every group, and only those
drivers disappear from the built-in inventory. The new
`boot_cut_group=none` in kernel.sh retains the default; change it to a
single named group for a disposable owner trial, then restore none.
No group is selected by this evidence.

| Group | Resolved config changes (y → n) | Image bytes | LZ4 bytes | Zstd bytes |
| --- | --- | ---: | ---: | ---: |
| clock-search control | none | 15,259,656 | 7,998,280 | 5,815,959 |
| input | KEYBOARD_GPIO_POLLED, JOYSTICK_ADC | 15,259,656 | 7,995,126 | 5,814,238 |
| clockchips | COMMON_CLK_VC3, COMMON_CLK_VC5 | 15,257,608 | 7,991,262 | 5,811,062 |
| mhu | PLATFORM_MHU | 15,259,656 | 7,997,355 | 5,815,435 |
| sdam | NVMEM_SPMI_SDAM | 15,259,656 | 7,998,384 | 5,816,290 |
| mdio | MDIO_SUN4I | 15,259,656 | 7,998,275 | 5,816,249 |
| thermal | THERMAL_MMIO | 15,259,656 | 7,998,697 | 5,816,318 |
| mbus | ARM_SUN8I_A33_MBUS_DEVFREQ | 15,259,656 | 7,997,180 | 5,815,814 |

Compression: same LZ4 1.10.0 -9 -T1, Zstd 1.5.7 -19 -T1 --check.
This is an incremental host A/B link, not an independent SDK build or
latency measurement. Compression size is not monotonic. Clockchips and
input look useful for owner experiments from source and size; MHU and
legacy MBUS are smaller; MDIO, SDAM and thermal have negligible or
negative compressed-size effects and are not selected on size alone.
No sum of individual savings is implied.

**Guest board model:** built QEMU 8.2.2 from the [official release
tarball](https://download.qemu.org/qemu-8.2.2.tar.xz) with its signature
matching the [published release key](https://www.qemu.org/download/)
fingerprint CEACC9E15534EBABB82D3FA03353C9CEF108B584. Tar SHA-256
`847346c1b82c1a54b2c38f6edbd85549edeb17430b7d4d3da12620e2962bc4f3`.
Applied the tracked h700-qemu.patch with zero fuzz; QEMU links with the
existing documented aarch64-softmmu TCG/fdt configuration. The guest
uses its real H700 model and the exact final overlaid trees, a disposable
blank SD image, rootless Debian GCC14 static /init probe, not a card or
complete SYSTEM.

The prior clock control/trial run passed both panel trees at three PMIC
bus speeds, three repeats each (36 starts). The optional
`--all-devices` check now also compares every reported sysfs
char/block number → path and class mapping against the first image of
each matched run in addition to the fixed 23 device IDs. Four host
inventory comparison cases plus nine recipe selection cases pass.
The input-vs-clock-control strict run (36 starts) and a separate
strict batch with clock control, pre-clock original and six other
groups (144 starts) both pass for **both panel trees**, all speeds
and repeats: **180 strict guest starts, zero reported inventory
differences; 216 starts including the earlier fixed-table probe**.
Each group has 18 strict own-image starts. This checks early device
identity as modeled, not hotplug, actual thermal, electrical/display
behavior, complete SYSTEM or first-app/recovery acceptance. Reported
emulated timing is noisy and no time or power win is inferred.

```sh
python3 tools/cloud/check-boot-order.py --all-devices QEMU FINAL_DTB CONTROL_IMAGE TRIAL_IMAGE
```

Repeat with revised-panel FINAL_DTB. Owner complete both-profile guest
startup then update/recovery and matched physical experiments remain
necessary before selecting a group; preserve all external ports,
USB/BT accessibility, HDMI/audio and stable full device identity. No
combined group tested or authorized.

### Two additional devfreq candidates (host / guest, experimental)

The actual resolved configuration has PM_DEVFREQ_EVENT=y but no
selected DEVFREQ_EVENT_* provider; the event-class registration is
not itself a sensor. DEVFREQ_GOV_PASSIVE=y requires a consumer that
supplies a parent devfreq device (Kconfig specifically notes it
cannot change frequency on its own through sysfs). Its selected
driver consumers are absent here. Neither is used in the existing
Panfrost/first-app paths or four configurable birdOS GPU governors.
Keep the core, event/thermal safety if used, OPP, Panfrost, all four
actual policy choices and owner power-management contract.

Same baseline and toolchain as above; isolated olddefconfig and
linked variant results, with both raw DTBs byte-identical:

| Group | Only config change (y → n) | Image bytes | LZ4 bytes | Zstd bytes |
| --- | --- | ---: | ---: | ---: |
| devfreq-event | PM_DEVFREQ_EVENT | 15,259,656 | 7,997,411 | 5,816,252 |
| devfreq-passive | DEVFREQ_GOV_PASSIVE | 15,259,656 | 7,997,365 | 5,815,569 |

Event has no built-in inventory delta; passive removes only
`kernel/drivers/devfreq/governor_passive.ko`. Image SHA-256:
`25ab31d9672c6a3eb9d02f9a712f46c7df4d3ad40e8370654b508a67baf878cd`
and `fa61b46dada1f31a171455a3a2a76f651950fd7169c5b22f3567c01cfc036ef2`
respectively. Both new optional single-group selectors are off by
default; unknown selector fails.

**Guest:** an additional 54 strict H700 model starts (control and
two candidates, both panel trees, three bus speeds, three repeats)
passed the 23-device table and complete reported sysfs comparison
without differences. Cumulative **234 strict / 270 total early
board-model starts**, no complete SYSTEM, physical GPU performance,
power, thermal or actual user capability acceptance. No combined cut
or new default is selected. The two groups still need canonical
first-app and real power/GPU governor behavior, including any owner
power-management integration, before selection.

## Cumulative candidate links (host, experimental; Dec 23)

For the board's new normal-setting review queue, retain the prior
individual evidence and link a cumulative sequence rather than adding
isolated savings. Exact recipe parent `48db0551`, pinned prepared
Linux 7.0.11, native clock-search patch, rootless Clang/LLD 19.1.7.
Each step adds only the named group's previous option removals to the
previous candidate; no selector is promoted in this document.

| Cumulative candidate | Image bytes | LZ4 bytes | Zstd bytes |
| --- | ---: | ---: | ---: |
| control | 15,259,656 | 7,998,280 | 5,815,959 |
| clockchips (VC3/VC5) | 15,257,608 | 7,991,262 | 5,811,062 |
| + input (polled GPIO / ADC joystick) | 15,257,608 | 7,987,858 | 5,809,087 |
| + MHU (Meson platform mailbox) | 15,257,608 | 7,987,115 | 5,807,957 |
| + legacy A33/H5 MBUS devfreq | 15,190,024 | 7,984,188 | 5,805,654 |

All five links completed. The resolved config and built-in module
inventory show only the intended six driver removals, one or two
per step. All four modified recipe variants passed the existing
focused inventory and selector tests. Total LZ4 reduction 14,092 B,
Zstd 10,305 B and Image 69,632 B: host size evidence only. The cloud
VM was reprovisioned after links and before cumulative guest replay;
its temporary binaries and QEMU build were not retained. Do not
report the previous isolated 234 strict starts as cumulative proof.
The code recipe remains unchanged, including its isolated selectors.

**Replay gate:** start from the exact control recipe (or a freshly
matched current control). In a disposable prepared kernel tree,
apply these cumulative Kconfig removals in order using `scripts/config
--disable` and `make olddefconfig`, preserving all other recipe
settings and build identity. Save the control and each linked Image;
compare exact `scripts/diffconfig`, `modules.builtin`, both panel DTBs
and compressed byte sizes. Use the existing `check-boot-order.py
--all-devices` with the same H700 QEMU 8.2.2 patch and both final panel
DTBs: control plus four cumulative Images, three speeds, three repeats
per panel (90 starts). If all match, select each group in a separate
review commit; canonical SYSTEM/device gates still apply. Current
main's unrelated changes must be held equal between arms. Do not
modify KALLSYMS, TRIM_UNUSED_KSYMS or MODVERSIONS: another owner.

**Retained, not selected:** SDAM, MDIO and thermal-MMIO have neutral
or worse compressed size and no measured latency gain; further
accessory or thermal proof is required. The devfreq-event/passive
groups remain isolated and need power/GPU behavior proof. No generic
network, crypto, trace, recovery, accessibility or hardware support
cuts based solely on apparent absence from the normal boot.

## A5 ranked kernel-object follow-ups (analysis, Dec 23)

Board comment 7991329717 ranks built-in object measurements from a
separate cloud build. Those numbers are not compressed Image deltas or
latency measurements. The following review uses the resolved seed and
current recipe (main `71c16a1`, rechecked at `2f43382`); no normal setting
changed. KALLSYMS and the export/symbol changes are another owner's
work, and IPv6 remains enabled.

| Candidate | Exact current consumer or compatibility boundary | Decision |
| --- | --- | --- |
| BPF_SYSCALL | The seed enables NET_SOCK_MSG and NETFILTER_BPF_LINK; the recipe already separately disables CGROUP_BPF/JIT. Userspace and recovery/ports are not fully inventoried. | Retain current behavior and existing protections; don't equate absence of one consumer with whole-system closure. |
| ETHTOOL_NETLINK | NetworkManager 1.50.2 identified driver-info, VLAN/carrier, address/WoL/settings operations use legacy SIOCETHTOOL. Kernel generic-netlink interface provides additional features and notifications. | Hold pending actual adapter, wireless/USB/network diagnostics and application consumer evidence. |
| FUSE_FS=m | FUSE_FS is tristate, CUSE depends on it and also becomes a module. The module aliases allow the fixed misc nodes to load providers; early PID1 reads `modules.devname` to create nodes. | Plausible isolated modular trial, hold default until real first-use/module/port/recovery and permissions tests. |
| net/sched | Selected NET_SCH_FQ_CODEL, DEFAULT_FQ_CODEL, ingress and classifier/actions; NM parses fq_codel and enumerates qdiscs. | Retain. Removing whole scheduler changes network latency and runtime policy. |
| IKCONFIG=m | Built-in snapshot becomes `configs.ko`; `/proc/config.gz` only exists while loaded, and standalone extraction changes. The recipe publishes the exact resolved config artifact separately. | Narrow on-request diagnostic module experiment; requires an explicit owner-approved diagnostic and recovery contract. |
| Multicast routing / QRTR | IP multicast routing is forwarding between interfaces, not local group discovery. Moonlight uses local IPv4 multicast and wake broadcast. QRTR tunnel registers a dynamic misc minor. | Local discovery stays. Routing hold until forwarding/PortMaster/recovery requirement is resolved; QRTR hold to preserve device identity. |

The actual independent source pin for NetworkManager is 1.50.2 in
`tools/system/load-map-packages.tsv` (not the older installed-version
note in the Wi-Fi doc). [Buildroot 2025.02.20 recipe](https://github.com/buildroot/buildroot/blob/2025.02.20/package/network-manager/network-manager.mk)
has no eBPF option override; [upstream meson](https://github.com/NetworkManager/NetworkManager/blob/1.50.2/meson.build)
resolves auto to false, and [its source target](https://github.com/NetworkManager/NetworkManager/blob/1.50.2/src/meson.build)
selects one implementation during build. For a build that did select
eBPF, [the pinned n-acd implementation](https://github.com/NetworkManager/NetworkManager/blob/1.50.2/src/n-acd/src/n-acd.c)
returns on failed map creation; no claim of the newer runtime fallback.
Actual staged binary options and the complete SYSTEM remain unverified.
The source [ethtool helpers](https://github.com/NetworkManager/NetworkManager/blob/1.50.2/src/libnm-platform/nm-platform-utils.c)
and [qdisc inventory](https://github.com/NetworkManager/NetworkManager/blob/1.50.2/src/libnm-platform/nm-linux-platform.c)
confirm the narrow legacy-operation and queueing observations, not the
absence of other consumers. See Linux [net Kconfig](https://github.com/gregkh/linux/blob/v7.0.11/net/Kconfig)
and [IPv4 Kconfig](https://github.com/gregkh/linux/blob/v7.0.11/net/ipv4/Kconfig).

For FUSE, [pinned Kconfig](https://github.com/gregkh/linux/blob/v7.0.11/fs/fuse/Kconfig)
and fixed misc aliases in `fs/fuse/dev.c`, `fs/fuse/cuse.c` and
`drivers/char/misc.c` establish the possible module route. The active
recipe installs stripped modules, `console.sh` retains the module tree,
`bird-init.c` static_nodes creates devname nodes (FUSE 10:229 mode 0666,
CUSE 10:203 default 0600). Preserve other device numbers, module alias
and depmod behavior, FUSE v2/v3 capabilities, ACL/passthrough/uring,
read/write/unmount/reopen and unprivileged first ordinary open; explicit
privileged load alone is not acceptance. PortMaster data is not in this
tracked tree, so source search cannot prove no user consumer. An
unloaded module may lack a sysfs char entry even while its node exists;
compare the fixed live node and unrelated numbering both before and
after permitted load, not just a boot inventory.

For IKCONFIG, [pinned Kconfig](https://github.com/gregkh/linux/blob/v7.0.11/init/Kconfig)
and [configs.c](https://github.com/gregkh/linux/blob/v7.0.11/kernel/configs.c)
show no automatic proc-path module loading. Plain read before explicit
`modprobe configs` fails; unload removes the proc entry. Test exact
config extraction from the uncompressed module and from `/proc/config.gz`
after load, re-load and retained resolved config artifact. Recovery and
diagnostics must still get their expected config, without putting the
module back on the critical startup path. Any adoption requires the
owner to accept the changed direct-read/extraction interface. No packed
size or real latency claim for any of these new options until linked
recipe-specific controls and individual candidate builds exist.

### IKCONFIG on-request diagnostics (host and guest, experimental)

An isolated virt-only Linux 7.0.11 pair uses the existing
`grow-guest.config` + `first-game-guest.config` baseline with module
unload enabled in both arms, GCC14.2, same build identity. Resolved
`diffconfig` is exactly `IKCONFIG y -> m`; the proc support remains y.
`kernel/configs.ko` is the candidate's only new module needed for this
fixture. No changes to the active recipe or another owner's symbols.

| Fixture output | Raw bytes | LZ4 bytes | Zstd bytes |
| --- | ---: | ---: | ---: |
| built-in Image | 7,677,960 | 3,823,009 | 2,857,115 |
| modular Image | 7,677,960 | 3,810,088 | 2,843,435 |
| configs.ko (unstripped fixture) | 19,176 | 15,136 | 14,566 |

With LZ4 1.10.0 `-9 -T1` and Zstd 1.5.7 `-19 -T1 --check`,
the fixture Image compressed delta is −12,921 / −13,680 bytes
respectively. The independent compressed fixture module costs slightly
more than that reduction; not a SYSTEM compression/installed-cost
measurement, nor the full H700 kernel's packed size. Raw Image stays
the same size because of alignment, not absence of a changed payload.
Control resolved config SHA-256
`e075b5a159a98fcbf231da8873acb574d84f5127b7152a45d8ddc768914370e3`,
candidate `7f83569be88f843322bf1a2489d8cc94ed93a252987f16abb04b9e62fff87235`;
Images `ab61789bfcc3b35b14dfbc4d935c47ba43f2d420583eb6f9130f36b70d1809f2`
and `f37439765d0ce954e5f8107462c3321fd48f4444f2a64c5de8b263e143e343ba`.
Module SHA-256 `846c1c492db6e9e066841ae5c6edbddec856b456d9bee1159d1006cc77ebed57`.

**Host:** actual pinned `scripts/extract-ikconfig` exactly reproduces
control configuration from built-in Image and candidate from uncompressed
configs.ko; candidate Image alone no longer yields config. **Guest:**
QEMU 10.0.13 ARM64 virt, authenticated Debian static BusyBox, control
plain `/proc/config.gz` exact; candidate proc absent before explicit
`modprobe configs`, exact candidate bytes after request, `modprobe -r`
removes proc entry, subsequent explicit load restores exact bytes.
No disk or network; all inputs byte-hash unchanged. Two independent
fresh guest starts, no physical performance claim.

Use the actual linked files and resolved kernel release to repeat:

```sh
python3 -B tools/cloud/check-ikconfig-guest.py CONTROL_IMAGE CONTROL_CONFIG MODULE_IMAGE MODULE_CONFIG CONFIGS_KO AARCH64_BUSYBOX KERNEL_RELEASE
```

The harness requires exact resolved-config equality except the single
option, and uses the existing initramfs archive helper. **Needs owner
review:** full H700 matched recipe packed-size/module inventory and
canonical SYSTEM diagnostic/recovery workflow, including consumers
that use direct proc reads or extract config from Image. Do not select
the modular normal recipe until that interface change is accepted.

### Matched H700 recipe links for IKCONFIG (host)

The actual normal recipe at `2f43382` (source-verified Linux 7.0.11 and
ROCKNIX archives, both panels, default switches off) was prepared with
`kernel.sh --prepare-only` and resolved using its exact normal config
block, rootless Debian GCC14.2/binutils 2.44 instead of the canonical
SDK. KALLSYMS and MODVERSIONS are unchanged, no export trim and the
sun8i crypto engine remains the original module. The first scratch
config attempt failed due to an incorrect local path, then a clean
matched preparation was used; no numbers from that failure.

| H700-linked output | Raw bytes | LZ4 bytes | Zstd bytes |
| --- | ---: | ---: | ---: |
| built-in control Image | 15,302,664 | 8,103,884 | 5,954,143 |
| IKCONFIG=m Image | 15,237,128 | 8,065,411 | 5,915,636 |
| stripped configs.ko | 44,168 | 39,708 | 39,105 |

Actual kernel delta −65,536 raw, −38,473 LZ4, −38,507 Zstd bytes;
the separately compressed module adds slightly more bytes than the
removed Image payload, not a calculation of total SYSTEM size. Exact
resolved `diffconfig` only IKCONFIG y→m, built-in inventory only removes
`kernel/kernel/configs.ko`; both raw DTBs byte-identical and match
recipe hashes. Exact config extraction from control Image and stripped
candidate module, candidate Image no config. Controls config SHA
`fef661f71a0d30d3ca8a3937c68fb15cce7cac58cedcfafc1c394166307c9f25`
and `623d63beed171200700ecf92d719208d3a7ca9efe42949df65ce4d832c959527`;
Images `307193728633fcc182420540d73e81b7e04c4b002cfb9702659641cb721eaa91`
and `bde873bae2101edf83a94e11963c0301563c9afd4c318772739c5b33eedbe91e`;
stripped module SHA-256
`69b56018d73849e7f30fa5e368e9bdd24e61ecda36c88aecc123b94052bfe84d`.
No full SYSTEM, H700 guest boot, physical latency or production
selection. On-request virtual diagnostic behavior proven above is
separate from these H700-linked bytes. Owner approval of the changed
plain proc/extraction interface, full canonical SYSTEM and recovery
still decide acceptance. New board 7992153881 confirms build-15 static
BPF search but not every libc-mediated syscall; preserve current BPF
behavior pending whole-system functional/security compatibility. Keep
`CRYPTO_DEV_SUN8I_CE` as requested; other thread's trials untouched.

## Cumulative H700-model gate completed (host / guest, review selection)

Repeated the four cumulative candidate groups on the actual normal recipe
`2f43382` with GCC14.2/binutils 2.44 (rootless, not canonical SDK; control
above). This is distinct from the earlier Clang-linked host measurements.
Actual config diff and builtin list remove only the six intended options,
never IKCONFIG, KALLSYMS, MODVERSIONS, crypto accelerator, trng or other
owner switches. Both raw panel trees match the fixed recipe digests.

| Candidate | Image bytes | LZ4 bytes | Zstd bytes |
| --- | ---: | ---: | ---: |
| control | 15,302,664 | 8,103,884 | 5,954,143 |
| clocks | 15,235,080 | 8,095,130 | 5,947,540 |
| + input | 15,233,032 | 8,091,606 | 5,944,725 |
| + MHU | 15,233,032 | 8,091,220 | 5,944,578 |
| + legacy MBUS devfreq | 15,233,032 | 8,088,614 | 5,941,862 |

Total −69,632 raw, −15,270 LZ4, −12,281 Zstd. No summed isolated
estimates. Exact final DTB SHA-256 original `cd9d26485537db23cc2404ad6ba29caf02b4c1c9874f88f3ea6efdd81cff9d26`,
revised `2b9331a6504551964d358a01ed8a87042f57920afd7777dce75d4a35e7f834de`.
The signed-hash QEMU 8.2.2 source and tracked H700 model patch from the
matched recipe revision, rootless GCC14.2 static probe, both exact final
DTBs, five Images × three PMIC bus speeds × three starts × two panels:
**90 strict starts passed**, all 23 fixed numbers and complete reported
sysfs number/path/class mappings equal the matched control. No actual
handheld/USB/hotplug/thermal/GPU or full SYSTEM timing. The model's
subsystem timing varied, so infer no boot speed from these observations.

Selections are four separate normal-setting **review** commits, not
main. Latest source `12b5d42` retains the actual normal source/recipe
used above; its new `known_upper` and `trng` switches are off. The
four proposed current-source recipe configurations resolved byte-for-byte
to each actually linked and guest-tested GCC configuration, all four
focused selector/inventory tests passed; the retired single-group
selectors now reject rather than offer two competing defaults. Other
isolated groups remain opt-in as described above, with no symbol or
crypto options edited. Actual canonical SYSTEM guests, peripherals,
first application and recovery remain owner integration gates.

**74 behind-menu and DT:** no generic driver deferral selected. The
full earlier 112-row disposition still includes consumers of display,
audio, USB, thermal, offline storage, security and recovery; moving
work beyond readiness can shift it into a first game. Both final DTBs
are about 49.4 KB (49,444/49,456 B), 266 nodes, 104 compatible properties,
24 explicit disabled-status rows. Linux platform population already
checks availability; disabled rows do not imply an unnecessary active
probe. Retain phandle providers, overlay targets and optional peripheral
compatibility. No source/device-tree deletion justified without the
actual consumer and boot/first-app evidence; bootloader owner untouched.
