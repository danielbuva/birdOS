# SPDX-License-Identifier: GPL-2.0-or-later
"""Parallel host tests use disposable files and private endpoints."""

# The menu tours, and other tests that film the menu. Only these share the sample
# folders, covers and film programs that tools/look/host_fixtures.py prepares once a run.
TOUR_NAMES = set("""
albatross amber artbook avocet bellbird birdcube birdtext bladebird bowerbird bunting cardinal chorus
cockatoo condor cormorant courser crossbill dipper duckling dunnock egret familiar fantail finch gannet
goldcrest goshawk halcyon harrier heron home-covers hummingbird jay jotter kestrel kingfisher lark lifelist linnet lookout
lorikeet lovebird lyrebird magpie merlin nightingale nightjar nuthatch oriole osprey owlet peacock phoebe
pigeonholes pipit plover puffin raven roadrunner robin roller rook roost sandpiper shearwater shrike siskin
skylark sparrow stopover swift tanager tern toucan treecreeper tumbler turnstone violetear wagtail warbler
waxbill waxwing weaver wheelbird xmbird
""".split())

# List names, not patterns. Keep new tests alone until their files, sockets
# and child processes have been checked. See the scheduling notes in kernel/rocknix/tests/conformance/host-scheduling/README.md.
PARALLEL = {"test_chooser.py", "test_configurator.py", "test_selection.py"}
PARALLEL.update(f"test-{name}.py" for name in """
a53 a53-core-model a53-cycles a53-gpu-reads a53-kept a53-variants achievements ahead-rule ahead-screen
alpha-parts american-english app-backup app-battery app-brattoi app-browser app-calculator app-clock
app-cleanup app-games app-kit app-moonlight app-photos app-picture app-player app-playtime app-remote-access
app-screen app-settle app-shortcuts app-start app-store app-terminal app-welcome
apps arcade-games arm64-fixed-xor-transform battery-empty battery-end battery-rest bench-biglist
bench-cards bench-graphs bench-kit bench-results beside bird-audio bird-bench bird-bluetooth bird-boot
bird-card-sync bird-chime bird-dev bird-frame bird-gain bird-grow bird-init bird-initcall-profile
bird-input bird-library-index bird-music bird-nav-latency bird-pace bird-panel bird-part
bird-parts-ahead bird-patch bird-phone bird-picture bird-pip bird-plane bird-radio bird-readahead
bird-reads bird-ready bird-recap bird-refresh bird-rescue bird-return-latency bird-second-card
bird-standby-awake bird-standby-deep bird-standby-perf bird-stats bird-tv bird-udev bird-update
bird-waits bird-zoom black-limit boot-order-inventory boot-terminals brotli-patch build-beside
build-version button-layout card-line card-map card-parts card-pause card-request card-stuck card-whole
cart-theme cfw-bench changed-steps charge-picture charger-start check-recipe check-recipe-apps
check-recipe-console check-recipe-cores clip clock-zones closing-game cloud-inputs codec-rate
collections-recent-screen converter copy-ahead core-memory-guest core-pixels core-recipe core-stress
cpu-volts data-preservation delivery desktop-migration disc-fast doc-links dos-save dpad-stick
drastic-copy drastic-first drastic-menu drastic-slot dsperate-host dw-uart-fixed-type-transform
early-ahead early-cuts early-fatseal early-press early-tables early-tools early-warm emulators-screen
exact-cores exfat-rename-host exit-chord fat-cut-check fat-fsinfo-proof fetch-cart-labels file-transfer
file-transfer-page files files-save filesystem-normal-guest-host film-times first-game first-press-late
fit-root-timestamp-patch fixed-controller-profile fixed-xor-decoder folder-first frame-power frame-tools
frontend-tree game-menu game-notes game-patches game-switch gaming-inventory genesis-pgo-host go-back
guest-diagnostics guide h700-pll-search h700-reclock h700-retime hand-over handheld hang-guard
hdmi-off-dtb hdmi-route host-beside host-socket-probe host-systemd-fixture host-wait idle-attribution
idle-power import-os-saves import-screen input-scan-time installer-build joypad-irq-transform kept-names
kernel-bird-init-fragment kernel-debug-options kernel-names kiosk-menu launch-split launch-views
launcher-action-trace launcher-catalog launcher-date launcher-menu launcher-state-controls
launcher-state-fsck launcher-state-recent launcher-theme layout-cursor library-order light-race load-map
look-film look-fixtures look-names look-sounds looks-trial memory-start-bird-boot memory-start-trial
memory-trial menu-first mesa-counted mesa-few mesa-index-diag-host mesa-repairs mgba-fast migration-card
migration-image migration-knulli migration-mixed-card migration-volume-inventory mpv-dim
native-early-init native-replay netplay new-unit no-systemd offline offline-build offline-transaction
only-a53-kernel open-everything opt-check other-lists other-saves packed panel-timing patches-job
plane-address played players playlimit playlog playtime playtime-card playtime-memory port-notice
port-ready portmaster-network-wait portmaster-provider-manifest provision psp-ready quail3d
ram-retention recipe-mounts refresh-look release-inputs release-launcher release-launcher-headers
release-license-inventory release-pack-assets release-verify relocate retention retired-imports
retroarch-local-commands return-row rom-facts saturn-sound save-adoption save-carry save-count
save-guest-contract save-queue save-room scope-collect scraper scraper-library scraper-title-table
screen-name screen-words second-card-saves selection shell-asserts shutdown-open-game sleep-trial
small-fix small-tree smaller-kernel song-launch sound-late source-archives source-bundle source-offer-plan
source-release-inventory start-code start-cost start-order start-part start-picture state-formats
state-slots stock-root-compat-log-prune stock-root-storage-policy storage-seed sum-check
sunxi-mmc-deferred-wifi-transform sync-cards sync-dav sync-engine sync-screens syncthing-app
system-trial systemd-users tailscale-app terminal-font themes thermal-cooling-dtb tv-out two-lines
uboot-boot0-dram uboot-check uboot-cpu-idle uboot-dram-probe uboot-fel
uboot-fixed-xor-kernel-transform uboot-flash uboot-frame uboot-lpddr3 uboot-mmc uboot-sdlat uboot-sleep
uboot-spl unit-logins update-path update-selected-step va39-config video-decoder volume-later warbler-deck wireless play-trace
""".split())
PARALLEL.update(f"test-{name}.sh" for name in """
albatross amber app-lines application-contract artbook avocet bellbird bird-click bird-kiosk bird-local-binary
bird-network-wifi bird-usb-host birdcube birdtext bladebird bowerbird bunting canonical-namespace
cardinal catalog-empty chorus cockatoo collection-screen-c condor core-options core-training cormorant
courser crashlog crashlog-report crossbill dipper duckling dunnock early-initramfs-markers early-volume
egret emergency-recovery extras familiar fantail finch fixed-control-exit-publication fixed-controls-c
gannet goldcrest goshawk halcyon harrier heron home-covers host-runner host-wait-shell hummingbird
input-tester-c jay jotter kestrel kingfisher lark launcher-boot-frame launcher-runtime-c lifelist linnet
lookout lorikeet lovebird lyrebird magpie menu-dim merlin missing-bios mpv-controls-c nightingale
nightjar nuthatch oriole osprey owlet peacock perf-modes phoebe pigeonholes pipit plover plumage
post-flash-transactions powerstate prebuild puffin raven release-steps repacked-source retroarch-build
roadrunner robin roller rook roost sandpiper shearwater shrike siskin skylark source-system sparrow
standby-amp standby-wifi stock-root-brightness stock-root-content-scope stock-root-fixed-autostart
stock-root-fixed-housekeeping stock-root-fixed-performance stock-root-fixed-platform
stock-root-fixed-setup stock-root-fixed-storage stock-root-fixed-sway stock-root-media-audio-policy
stock-root-mount-storage stock-root-mpv-controls stock-root-prepare-ports stock-root-rom-provider-map
stock-root-save-config stock-root-stage5-snapshot stock-root-supervisor stock-root-suspend-policy
stock-root-unit-ordering stock-root-usb stopover swift tanager tern toucan treecreeper tumbler turnstone
uboot-panel violetear volume-lock wagtail warbler waxbill waxwing weaver wheelbird wifi-screen-c xmbird
""".split())

# Screen-size fixtures compile into separate temporary directories and draw
# original frames in memory. No device or service is used.
PARALLEL.update({
    "test-app-kit-sizes.py",
    "test-battery-screen-size.py",
    "test-browser-controls-size.py",
    "test-calculator-screen-size.py",
    "test-clock-screen-size.py",
    "test-collection-intro-size.py",
    "test-default-menu-fit.py",
    "test-emulator-profiles-size.py",
    "test-external-game-menu-size.py",
    "test-files-screen-size.py",
    "test-free-games-screen-size.py",
    "test-game-menu-audit.py",
    "test-guide-phone-size.py",
    "test-moonlight-screen-size.py",
    "test-notes-screen-size.py",
    "test-patches-screen-size.py",
    "test-performance-display-audit.py",
    "test-photos-screen-size.py",
    "test-picture-compound-size.py",
    "test-pip-hint-size.py",
    "test-quick-panel-audit.py",
    "test-radio-screen-size.py",
    "test-scraper-status-size.py",
    "test-screen-size.py",
    "test-screen-text-audit.py",
    "test-shortcuts-screen-size.py",
    "test-terminal-screen-size.py",
    "test-tv-screen-size.py",
    "test-welcome-screen-size.py",
    "test-wifi-screen-size.py",
})

# Damaged files (tools/damaged): each case has its own folder and no other program.
PARALLEL.update(f"test-damaged-{name}.py" for name in """
achievements app-patches app-settings battery browser carry cartridges choices clock copying deck
discs dos drastic files gamemenu guide library looks lyrebird menu menu-early menu-reads moonlight
naming notes patches people photos picture player playscreens playtime psp radio readers scraper
second-card settings sleep start sync system-readers theme-art theme-records tv
""".split())
PARALLEL.add("test-theme-page-waits.py")
# Reviewed ordinary native text, calendar and catalogue fixtures; each uses
# private temporary output and no running service.
PARALLEL.update({
    "test-app-literal-hint-fit.py",
    "test-calculator-hint-fit.py",
    "test-clock-weekly-schedule.py",
    "test-app-license-scroll.py",
    "test-updater-wording.py",
    "test-standard-carry-words.py",
    "test-standard-eq-words.py",
    "test-standard-track-words.py",
    "test-tv-vulkan-heading-translations.py",
    "test-tv-vulkan-hint-translations.py",
    "test-vulkan-description-translations.py",
    "test-large-library-menu.py",
})

# Ordinary app entry, accounting and render fixtures: private temporary files,
# process-local counters and no live services. The real-time idle poll fixture
# is deliberately left serial.
PARALLEL.update({
    "test-app-render-memory.py",
    "test-app-settings-memory.py",
    "test-battery-title-work.py",
    "test-calculator-first-picture.py",
    "test-files-select-work.py",
    "test-game-choice-default.py",
    "test-game-choice-identity.py",
    "test-game-provider-choice.py",
    "test-game-settings-owners.py",
    "test-game-settings-reopen.py",
    "test-games-first-picture.py",
    "test-guide-search-work.py",
    "test-idle-wait-inventory.py",
    "test-menu-page-memory.py",
    "test-notes-first-picture.py",
    "test-photo-album-work.py",
    "test-shortcuts-first-picture.py",
    "test-stickless-defaults.py",
    "test-stickless-navigation.py",
    "test-sync-display-memory.py",
})

# These listen at, or send to, an address that a computer has once: the menu's and the
# screen's abstract sockets, RetroArch's port 55355, and netplay's ports, which any other
# connection may hold. Each
# gets a network of its own (host_network.py). Where that isn't possible, they take turns.
ADDRESSES = set("""
test-app-clock.py test-bird-kiosk.sh test-bird-library-index.py
test-bird-standby-awake.py test-bird-standby-deep.py test-bird-standby-perf.py test-charger-start.py
test-clip.py test-closing-game.py test-dsperate-host.py test-fixed-control-exit-publication.sh
test-fixed-controls-c.sh test-game-switch.py test-netplay.py test-playlimit.py test-save-queue.py
test-save-room.py test-scraper.py
""".split())

# These make system.slice among the computer's own control groups, and remove it: they
# take turns.
SHARED = set("""
test-exit-chord.py test-game-switch.py test-menu-first.py test-shutdown-open-game.py
""".split())

# These mostly wait, for a timer or a program's time limit, and use about a third of a
# processor at most. Four of them take one job between them (host_runner.room).
WAITING = {f"test-{name}" for name in """
app-clock.py app-picture.py app-settle.py app-start.py app-store.py
app-welcome.py bird-dev.py bird-init.py bird-phone.py bird-standby-awake.py bird-stats.py black-limit.py
charger-start.py codec-rate.py drastic-menu.py emulators-screen.py exit-chord.py first-game.py
fixed-controls-c.sh frame-power.py game-menu.py game-notes.py game-switch.py guide.py light-race.py
memory-trial.py menu-first.py netplay.py patches-job.py players.py playlimit.py refresh-look.py
shutdown-open-game.py stock-root-mount-storage.sh stock-root-mpv-controls.sh stock-root-supervisor.sh
sync-cards.py sync-dav.py sync-engine.py uboot-fel.py volume-later.py
""".split()}

# These measure what the clock says while they work. They go first at the processor,
# as only root can ask for, and run alone where that isn't possible.
FIRST = {"test-ahead-screen.py", "test-light-race.py"}

# This one goes first and keeps three processors busy for half a minute. None of WAITING
# runs beside it: their time limits would run out.
GREEDY = {"test-ahead-screen.py"}

# These need their folder on a disk (host_runner.py keeps the others' in memory):
# a game that still writes to a file in memory is not taken for one that saves.
DISK = {"test-exit-chord.py"}

# Start the longer tests early so no worker waits for a long tail, and with them
# those that share a job or take turns.
LONG = [f"test-{name}" for name in """
app-settings-memory.py app-render-memory.py
app-clock.py exit-chord.py game-menu.py bird-phone.py uboot-flash.py plumage.sh packed.py cart-theme.py
changed-steps.py app-store.py achievements.py handheld.py release-verify.py offline-build.py
migration-card.py bird-init.py stock-root-supervisor.sh charger-start.py app-start.py netplay.py
core-recipe.py light-race.py sync-cards.py game-switch.py sync-engine.py
guide.py codec-rate.py shutdown-open-game.py bird-standby-awake.py drastic-menu.py uboot-fel.py
sync-dav.py frame-power.py ahead-screen.py scraper.py desktop-migration.py installer-build.py
update-path.py source-system.sh save-adoption.py menu-first.py a53-kept.py app-kit.py
update-selected-step.py bird-boot.py selection.py
""".split()]

# Ordinary external app navigation: private temporary panel, input, home and
# read-only original fixtures. No download, active timer or service starts.
PARALLEL.update({
    "test-conformance-calculator.py",
    "test-conformance-clock-navigation.py",
    "test-conformance-free-games-navigation.py",
    "test-conformance-licenses.py",
})
# Measured host fixture lengths in descending order, append without
# disturbing the existing long-test order.
LONG += ["test-conformance-calculator.py", "test-conformance-clock-navigation.py",
         "test-conformance-free-games-navigation.py", "test-conformance-licenses.py"]

# Ordinary read-only external app routes; original private card, notes,
# journal, gauge and panel fixtures. Photos requires unavailable source
# inputs and remains serial.
PARALLEL.update({
    "test-conformance-battery-view.py",
    "test-conformance-files-navigation.py",
    "test-conformance-notes-wrap-fit.py",
})
LONG += ["test-conformance-notes-wrap-fit.py", "test-conformance-battery-view.py",
         "test-conformance-files-navigation.py"]

# Ordinary native display-only fixtures: process-local drawing and fictional
# calendar, numerical field, hint and language data, with private panel output.
PARALLEL.update({
    "test-app-centered-hints.py",
    "test-calendar-direction-hints.py",
    "test-clock-centered.py",
    "test-clock-fields-ordinary.py",
    "test-kit-hint-ordinary.py",
    "test-z1-translations.py",
})
LONG += [
    "test-app-centered-hints.py",
    "test-z1-translations.py",
    "test-calendar-direction-hints.py",
    "test-clock-centered.py",
    "test-kit-hint-ordinary.py",
    "test-clock-fields-ordinary.py",
]

# Ordinary display helper and native text-only states. Private in-memory
# outputs; no app main, network, device, media decode or jobs are invoked.
PARALLEL.update({
    "test-browser-display-ordinary.py",
    "test-media-text-audit.py",
    "test-ordinary-empty-text-audit.py",
})
LONG += [
    "test-media-text-audit.py",
    "test-ordinary-empty-text-audit.py",
    "test-browser-display-ordinary.py",
]
