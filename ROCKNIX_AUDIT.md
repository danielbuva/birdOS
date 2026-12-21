# ROCKNIX compatibility

This page maps what birdOS still takes from ROCKNIX as a pinned upstream
source and who owns each part. The stock ROCKNIX release is retired, and so is
systemd as PID 1.

| Question | Starting evidence |
| --- | --- |
| What must keep working? | [Active path](ACTIVE_PATH.md) and [regression baselines](REGRESSION_BASELINES.md) |
| Which files ship together? | [Component sets](docs/COMPONENTS.md), the selected manifest and actual SYSTEM contents |
| What still depends on a vendor build? | [RetroArch recipe](tools/retroarch/README.md), SDK inputs, dynamic dependencies and runtime-loaded plugins |
| What must survive? | [Device contract](DEVICE_PROFILE.md), [persistent data](docs/DATA_V1.md) and [signed updates](docs/OFFLINE_UPDATE.md) |

For each path, identify upstream source, ROCKNIX patches, birdOS policy,
runtime consumers and recovery use. Inspect optional configurations too.
A direct KMS RetroArch session cannot establish what MPV, external display
users or kiosk ports need. Verify clean source builds and compare real
workloads before retiring a dependency. Follow the [dev plan](DEV_PLAN.md).

## Stage 1 ownership map

Solid arrows trace the build that B and C run. Dotted arrows show build
inputs and private checks. The installed SYSTEM is the multilib profile.
Full, native and split are other profiles from the same source.

```mermaid
flowchart TD
    ROM[H700 ROM] --> SPL[SPL • live DRAM training and SD]
    SPL --> ATF[Trusted Firmware-A • EL3]
    ATF --> U[U-Boot • selected entry and kernel load]
    U --> L[Linux 7.0.11 • DTB and matched modules]
    HW[RG34XX-SP • Cortex-A53, Mali, panel, codec, PMIC, keys, SDIO and USB] --- L
    Blobs[Realtek firmware and signed radio data] --> L
    L --> E[BusyBox initramfs • bird-early]
    E --> F[Freestanding launcher • framebuffer and direct evdev]
    E --> V[Verify release and mount storage]
    V --> S[SYSTEM • bird-init as PID 1, bird-dev for device records]
    V --> D[Preserved STORAGE and DATA • settings, content and saves]
    D --> C[Card catalog, favorites and resume position]
    C --> F
    H[Signed offline update or external repair] --> V
    Sources[Pinned upstream sources and ROCKNIX board patches] -.-> Boot[SPL, BL31, U-Boot, Linux and early tools]
    Sources -.-> SDK[Buildroot • GCC and glibc for AArch64 and armhf]
    SDK -.-> Base[bird-init, udevd, D-Bus, Mesa, seatd, audio and networking]
    SDK -.-> Apps[Frontends, 35 A64 cores, 3 armhf, MPV and native apps]
    SDK -.-> PortsABI[Port dependencies and shared libraries]
    Extras[Standalone providers, Box64 and Box86, closed imports] -.-> S
    Base -.-> S
    Apps -.-> S
    PortsABI -.-> S
    Boot -.-> Guest[Guest checks • virtual hardware]
    S -.-> Guest
    S -->|only around device events| Udev[udevd]
    S -->|only on request| Bus[D-Bus, Bluetooth, Wi-Fi]
    S --> A[Application readiness • profile and services]
    A --> R[Supervisor and scoped content runner]
    F -->|one cancellable intent| R
    R --> P[Resolve provider and verify detached pack when needed]
    P --> Settings[Game policy • cached settings or ordered generation]
    D --> Settings
    Settings --> G[RetroArch • direct DRM, udev, shared save policy]
    G -->|dynamic Libretro ABI| Core[Selected core • simulation and serialization]
    Core --> G
    P --> M[Listen and Watch • MPV and controls]
    P --> Reader[Read • native KOReader]
    P --> Ports[Shared native ports and PortMaster]
    P --> Standalone[PPSSPP, OpenBOR and closed DraStic]
    Reader --> K[bird-kiosk • wlroots fullscreen]
    Ports --> K
    Standalone --> K
    M --> K
    K --> GPU[Mesa Panfrost and KMS • panel or optional HDMI]
    G --> GPU
    G -->|ALSA plugin| W[PipeWire and WirePlumber • codec and jack routing]
    M --> W
    W --> Out[Speaker, headphones, HDMI or Bluetooth]
    S --> B[Controls • lid, charge, volume and CPU policy]
    B --> W
    G --> X[Save, release resources and restore policy]
    K --> X
    X -->|resume row and input| F
```

| Boundary | Present supplier and decision |
| --- | --- |
| Silicon and firmware | H700 ROM is fixed. Keep board-specific SPL training, TF-A and U-Boot with their source and recovery evidence. B and C run the experimental [safe-mode loader](docs/BOOT_CONTRACT.md#independent-private-installations) with live detection. Firmware and card prefix are outside ordinary app updates. |
| Kernel and board | birdOS controls kernel build, patch selection, early input and service ordering. ROCKNIX contributes Linux configuration, board patches, DT, driver and firmware inputs. Keep module ABI, display, analog, rumble and variable RAM coverage. |
| Early menu | Freestanding birdOS launcher owns framebuffer, direct input and a single pending selection. It works before storage or app readiness. The final supervisor owns provider teardown and recovery. |
| Runtime | The [source build](tools/system/README.md) supplies the loader, libc, Mesa, audio server, udevd, D-Bus, interpreters and compatibility libraries for both ABIs. [bird-init](docs/SUPERVISOR.md) replaces systemd as PID 1. libsystemd stays because other programs link it. ROCKNIX still contributes profiles, setup and compatibility scripts. |
| Services | bird-init runs a fixed table. Fixed workers own power keys, brightness, charge cap and volume, and birdOS's own standby replaces ROCKNIX fake suspend for verified providers. Keep USB maintenance distinct from optional PortMaster Wi-Fi. Bluetooth and HDMI remain unverified options. Do not infer disuse from offline tests. |
| Applications | The installed multilib profile carries every core, 32-bit libraries, standalone providers, Watch, Read and native ports. Preserve one kiosk path across ports. The [native profile](tools/system/README.md#native-applications-without-compatibility-imports) retains PPSSPP, OpenBOR and native reading independently of the compatibility imports. |
| UI and content | [Build-time availability](tools/system/README.md#language-resources) serves KOReader and PPSSPP. Keep book fonts, keyboards, game language and per-user choices independent. RetroArch and its cores still ship compiled translations. |
| Persistent state | Retain [STORAGE](docs/STORAGE.md), owner identity, configuration, controller mappings, [save paths and content](docs/DATA_V1.md) independently of replaceable components. Keep migration copy-based. |
| Failure and update | A failed provider must relinquish resources. Shutdown and final unmounts belong to bird-init. A failed verified boot stops for external repair. Preserve [signed transitions](docs/OFFLINE_UPDATE.md), selected inventory and recovery copies. No update of the raw prefix. |

See the [remaining imports](docs/SOURCE_SYSTEM_HANDOFF.md#remaining-imports) for what is
still to retire or justify.
