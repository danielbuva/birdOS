# SPDX-License-Identifier: GPL-2.0-or-later
"""Parallel host tests use disposable files and private endpoints."""

# The menu tours. Only these share the sample folders and covers that
# tools/look/host_fixtures.py prepares once a run.
TOUR_NAMES = set("""
albatross amber artbook avocet bellbird birdcube birdtext bladebird bowerbird bunting cardinal chorus
cockatoo condor cormorant courser crossbill dipper duckling dunnock egret familiar fantail finch gannet
goldcrest goshawk halcyon heron hummingbird jay jotter kestrel kingfisher lark lifelist linnet lookout
lorikeet lovebird lyrebird magpie merlin nightingale nightjar nuthatch oriole owlet peacock phoebe
pigeonholes pipit plover puffin raven roadrunner robin roller roost sandpiper shearwater shrike siskin
skylark sparrow stopover swift tanager tern toucan treecreeper tumbler turnstone violetear wagtail warbler
waxbill waxwing weaver wheelbird xmbird
""".split())

# List names, not patterns. Keep new tests alone until their files, sockets
# and child processes have been checked. See docs/CLOUD_HOST_RUNNER.md.
PARALLEL = {"test_selection.py"}
PARALLEL.update(f"test-{name}.py" for name in """
a53-core-model a53-cycles a53-gpu-reads a53-kept a53-variants a53 alpha-parts american-english
app-backup app-battery app-brattoi app-calculator app-kit app-moonlight app-photos app-picture
app-playtime app-screen app-shortcuts app-store app-terminal apps arcade-games
arm64-fixed-xor-transform battery-empty battery-end battery-rest beside bird-audio bird-bench
bird-bluetooth bird-boot bird-card-sync bird-chime bird-frame bird-gain bird-grow
bird-initcall-profile bird-input bird-library-index bird-music bird-nav-latency bird-pace
bird-panel bird-part bird-parts-ahead bird-patch bird-phone bird-picture bird-pip bird-plane
bird-radio bird-readahead bird-reads bird-recap bird-refresh bird-rescue bird-return-latency
bird-second-card bird-stats bird-tv bird-udev bird-waits bird-zoom boot-order-inventory
build-beside build-version button-layout card-line card-map card-parts card-pause card-request
card-stuck card-whole cart-theme cfw-bench changed-steps check-recipe-apps check-recipe-console
check-recipe-cores check-recipe cloud-inputs codec-rate copy-ahead core-memory-guest core-pixels
core-stress data-preservation delivery desktop-migration disc-fast doc-links dos-save dpad-stick
drastic-copy drastic-menu dsperate-host dw-uart-fixed-type-transform early-cuts early-fatseal
early-press early-tables early-tools early-warm emulators-screen exact-cores exfat-rename-host
fat-cut-check fat-fsinfo-proof fetch-cart-labels file-transfer-page file-transfer files
filesystem-normal-guest-host fit-root-timestamp-patch fixed-controller-profile fixed-xor-decoder
folder-first frame-power frame-tools frontend-tree game-menu game-notes game-patches
gaming-inventory genesis-pgo-host go-back guest-diagnostics guide h700-pll-search h700-reclock
h700-retime handheld hdmi-off-dtb hdmi-route host-socket-probe host-systemd-fixture
host-wait idle-attribution import-os-saves import-screen input-scan-time joypad-irq-transform
kept-names kernel-bird-init-fragment kernel-debug-options kernel-names kiosk-menu launch-split
launch-views launcher-action-trace launcher-catalog launcher-menu launcher-state-controls
launcher-state-fsck launcher-state-recent launcher-theme library-order light-race load-map
look-names look-sounds looks-trial memory-start-bird-boot memory-start-trial mesa-counted mesa-few
mesa-index-diag-host mesa-repairs mgba-fast migration-card migration-image migration-knulli
migration-mixed-card migration-volume-inventory mpv-dim native-early-init native-replay new-unit
offline-build offline-transaction offline only-a53-kernel open-everything opt-check panel-timing
patches-job plane-address play-trace played playlog playtime port-notice port-ready portmaster-network-wait
portmaster-provider-manifest provision psp-ready quail3d ram-retention recipe-mounts refresh-look
release-inputs release-launcher-headers release-launcher release-license-inventory
release-pack-assets release-verify relocate retention retired-imports retroarch-local-commands
rom-facts saturn-sound save-adoption save-carry save-count save-guest-contract save-queue save-room
scope-collect scraper screen-name screen-words selection shell-asserts sleep-trial small-tree smaller-kernel
song-launch sound-late source-archives source-bundle source-offer-plan source-release-inventory
start-code start-cost start-order start-part start-picture state-formats state-slots
stock-root-compat-log-prune stock-root-storage-policy sunxi-mmc-deferred-wifi-transform sync-cards
sync-dav sync-engine sync-screens syncthing-app system-trial systemd-users tailscale-app themes
thermal-cooling-dtb tv-out two-lines uboot-boot0-dram uboot-check uboot-dram-probe uboot-fel
uboot-fixed-xor-kernel-transform uboot-flash uboot-frame uboot-mmc uboot-sdlat uboot-spl
unit-logins update-path update-selected-step va39-config video-decoder warbler-deck wireless
""".split())
PARALLEL.update(f"test-{name}.sh" for name in """
albatross amber application-contract artbook avocet bellbird bird-click bird-local-binary
bird-network-wifi bird-usb-host birdcube birdtext bladebird bowerbird bunting canonical-namespace
cardinal catalog-empty chorus cockatoo collection-screen-c condor core-options core-training
cormorant courser crashlog-report crashlog crossbill dipper duckling dunnock
early-initramfs-markers early-volume egret emergency-recovery extras familiar fantail finch
fixed-control-exit-publication fixed-controls-c gannet goldcrest goshawk halcyon heron
host-wait-shell hummingbird input-tester-c jay jotter kestrel kingfisher lark launcher-boot-frame
launcher-runtime-c lifelist linnet lookout lorikeet lovebird lyrebird magpie menu-dim merlin
missing-bios mpv-controls-c nightingale nightjar nuthatch oriole owlet peacock perf-modes phoebe
pigeonholes pipit plover plumage post-flash-transactions powerstate puffin raven release-steps
retroarch-build roadrunner robin roller roost sandpiper shearwater shrike siskin skylark
source-system sparrow standby-amp standby-wifi stock-root-brightness stock-root-content-scope
stock-root-fixed-autostart stock-root-fixed-housekeeping stock-root-fixed-performance
stock-root-fixed-platform stock-root-fixed-setup stock-root-fixed-storage stock-root-fixed-sway
stock-root-media-audio-policy stock-root-mount-storage stock-root-prepare-ports
stock-root-rom-provider-map stock-root-save-config stock-root-stage5-snapshot
stock-root-supervisor stock-root-suspend-policy stock-root-unit-ordering stock-root-usb stopover
swift tanager tern toucan treecreeper tumbler turnstone uboot-panel violetear wagtail warbler
waxbill waxwing weaver wheelbird wifi-screen-c xmbird
""".split())

# Start the longer tests early so neither worker waits for a long tail.
LONG = """test-handheld.py test-release-verify.py test-offline-build.py test-bird-boot.py
test-themes.py test-cart-theme.py test-desktop-migration.py test-delivery.py test-bird-rescue.py
test-bird-local-binary.sh test-stock-root-usb.sh test-launcher-runtime-c.sh""".split()
