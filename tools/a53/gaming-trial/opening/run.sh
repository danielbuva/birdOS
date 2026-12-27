#!/bin/bash
# On C, build 20, at the menu:  cd /run/bird-lab && bash quiet.sh bash run.sh [step...]
# Steps in order: b48 split sp save build20 player exits. By name only: button scene port closing systems. No restart, no kernel start. Nothing is installed.
# LOOK=1 waits after the first game of each step for a look from the Mac (touch go, or no).
# B48=0 leaves only the browsing of the first step. EXITS='both|time' leaves more games than the first two.
# Results: /run/bird-lab/out/. Copy it off, then: python3 report.py out
set -u; MADE=
L=/run/bird-lab; cd $L; O=$L/out; S=/run/bird-shadow; STATE=/storage/bird-data/Bird/state; DEV=/storage/bird-data/Bird/dev; mkdir -p $O
steps=${*:-b48 split sp save build20 player exits}
say() { echo "$(date -u +%T) $*" | tee -a $O/run.log; }
stop() { say "STOP: $*"; touch $O/stopped; exit 1; }   # inside a "while" only that loop ends, so the file ends the rest
# LOOK=1: after the first game of a step it waits for a look from the Mac: touch /run/bird-lab/go, or no
look() { [ -z "${LOOK:-}" ] || [ "$1" != 1 ] || { say "LOOK $2: go or no"; for i in $(seq 1800); do [ ! -e no ] || stop "no after the look"; [ ! -e go ] || { rm go; return 0; }; sleep 1; done; stop "nobody looked"; }; }
card() { [ -d $DEV ] || { mkdir $DEV && touch $L/dev-made; }; rm -rf $L/dev; cp -a $DEV $L/dev && touch $L/dev/$1 && mount --bind $L/dev $DEV || stop "$DEV"; }
scope() { local pm; case $1 in   # another bird-scope and PortMaster file over the build's, from the folder new-scope/
    new) mount --bind new-scope/bird-scope /usr/bin/bird-scope || stop "bird-scope"; python3 -B inns.py on || stop "exit program"; for pm in /storage/roms/Ports /storage/.config; do [ ! -f $pm/PortMaster/control.txt ] || mount --bind new-scope/portmaster-control.txt $pm/PortMaster/control.txt || stop "control.txt"; done ;;
    first) # the menu first (docs/RETURN_PATH.md): new-scope/ also has bird-gain, bird-standby, bird-kiosk and supervisor.sh. drive.py's "recent" starts the menu with them
        for pm in /usr/bin/bird-scope /usr/bin/bird-gain /usr/bin/bird-standby /flash/bird/bird-kiosk /flash/bird/supervisor.sh; do mount --bind new-scope/${pm##*/} $pm || stop "$pm"; done
        for pm in /storage/roms/Ports /storage/.config; do [ ! -f $pm/PortMaster/control.txt ] || mount --bind new-scope/portmaster-control.txt $pm/PortMaster/control.txt || stop "control.txt"; done
        # A PSP game and RetroArch only do it on a card with Bird/dev/menu-first: here a copy of that folder in memory has the file.
        card menu-first; python3 -B inns.py on bird-scope bird-gain || stop "exit program"; touch /run/bird/menu-first ;;
    build) ;;   # from 24 on the build does it by itself, so nothing is laid over: build | waits, the card says no | asks, for DS and RetroArch
    waits) card menu-waits ;;
    asks) card menu-first ;;
    *) ! mountpoint -q $DEV || umount $DEV; [ ! -e $L/dev-made ] || { rmdir $DEV; rm $L/dev-made; }
        python3 -B inns.py off bird-scope bird-gain; had=; [ ! -e /run/bird/menu-first ] || had=1; rm -f /run/bird/menu-first
        for pm in /usr/bin/bird-gain /usr/bin/bird-standby /flash/bird/bird-kiosk /flash/bird/supervisor.sh /usr/bin/bird-scope /storage/roms/Ports/PortMaster/control.txt /storage/.config/PortMaster/control.txt; do ! mountpoint -q $pm || umount $pm 2>/dev/null || umount -l $pm; done
        [ -z "$had" ] || systemctl restart essway ;; esac; }
# The new systems' test programs (ROMS/ of trial-new-systems) lie on the card only while the step runs. A file that is there already stops it, and only what it copied goes away again.
kit() { local f; case $1 in
    on) (cd ROMS && find . -type f) | sed 's/^..//' >$O/kit-files; while read -r f; do [ ! -e "/storage/roms/$f" ] || { : >$O/kit-files; stop "on the card already: $f"; }; done <$O/kit-files; [ ! -e $O/stopped ] || exit 1
        (cd ROMS && find . -mindepth 1 -type d) | sed 's/^..//' | sort | while read -r f; do [ -d "/storage/roms/$f" ] || { mkdir "/storage/roms/$f" && echo "$f"; }; done >$O/kit-folders
        while read -r f; do cp "ROMS/$f" "/storage/roms/$f" || stop "no room for $f"; done <$O/kit-files; [ ! -e $O/stopped ] || exit 1 ;;
    off) [ -e $O/kit-files ] || return 0; while read -r f; do rm -f "/storage/roms/$f"; done <$O/kit-files
        [ ! -e $O/kit-folders ] || sort -r $O/kit-folders | while read -r f; do rmdir "/storage/roms/$f" 2>/dev/null || say "left /storage/roms/$f"; done; rm -f $O/kit-files $O/kit-folders ;; esac; }
end() { [ ! -f closing.py ] || { scope old; python3 -B closing.py away; }; sh small-player/trial.sh off >/dev/null 2>&1; rm -f /run/bird/quick-close /run/bird/exit-probe; ! mountpoint -q /usr/bin/retroarch || umount -l /usr/bin/retroarch
    kit off
    for p in /storage/roms/*/ZZTEST-*.*; do [ ! -f "$p" ] || rm -f "$p"; done; for p in $MADE; do rmdir /storage/roms/$p; done
    ! mountpoint -q $STATE || umount $STATE 2>/dev/null || { umount -l $STATE; systemctl restart essway; }   # the menu holds a file in it
    bash shadow.sh off | tee -a $O/run.log; rmdir /storage/.cache/ParallelN64 2>/dev/null; }
[ -e $S ] && stop "shadow is already on, or left from the run before: look, then delete $S"
[ ! -e /storage/bird-data/Bird/dev/small-player ] || stop "a small-player file is there already"
rm -f $O/stopped go no; mkdir -p /storage/.cache/ParallelN64
bash shadow.sh on || stop "shadow"
trap end EXIT
cp -a $STATE $S/state && rm -f $S/state/home-tiles && mount --bind $S/state $STATE || stop "Bird/state not covered"   # without the person's own order of the home tiles: drive.py finds Recent by its place
games() { grep -E "^($1) " games.txt | while read -r _ core rel; do [ -f "/storage/roms/$rel" ] && echo "$core $rel" || say "MISSING $rel" >&2; done; }
times() { # name core rel way...
    local name=$1 core=$2 rel=$3; shift 3
    python3 -B drive.py recent "$rel" || stop "menu"
    RECENT=1 FIRST=/usr/lib/bird/first-game BIRD_READY=/usr/bin/bird-ready python3 -B firsts.py $O/$name.jsonl "$core" "$rel" "$@" || say "FAILED $name $rel"
    python3 -B drive.py recent "$rel"; }
# The first menu after a start stays through a restart of its service, so drive.py can't give it another list. One game started and left, and an ordinary one follows it.
early=$(cat /run/bird/initramfs-launcher.pid 2>/dev/null)
if [ -n "$early" ] && grep -q bird-launcher /proc/$early/comm 2>/dev/null; then
    first=$(grep -E '^both ' games.txt | awk 'NR == 1 {print $3}'); python3 -B starts.py $O/first-menu.jsonl 1 "first=$first" || stop "the first menu stayed"
fi
for s in $steps; do [ ! -e $O/stopped ] || exit 1; n=0; case $s in
b48) # first of all, the menu still on the list it was left on
    set -- $(grep -E '^both snes9x ' games.txt | awk '{print $3}') $(grep -E '^time mupen64plus_next ' games.txt | awk '{print $3}') $(grep -E '^pack ' games.txt | awk '{print $3}')
    have=; for g; do [ -f "/storage/roms/$g" ] || { say "MISSING $g"; continue; }; have="$have $g"
        printf '/storage/roms/%s' "$g" >/run/bird/ahead; bird-scope ahead >/dev/null 2>&1; rm -f /run/bird/ahead; done   # mounts a part, where the build has parts
    cp /usr/lib/bird/first-game $L/first-game && chmod 755 bird-ready
    python3 -B b48.py $O/b48.jsonl ${B48:-6} $have </dev/null || say "FAILED b48" ;;
sp) sh small-player/trial.sh on || stop "small player"
    games 'fit|time|both' | while read -r core rel; do
        case ${rel%%/*} in GB) system=gb ;; GBC) system=gbc ;; GBA) system=gba ;; FC) system=famicom ;; SNES) system=snes ;;
            MD) system=megadrive ;; MS) system=mastersystem ;; GG) system=gamegear ;; SG1000) system=sg-1000 ;; *) continue ;; esac
        say "SP1 $rel: $(sh small-player/trial.sh fit "$system" "$core" "/storage/roms/$rel" 2>&1 | tail -1)"
    done
    sh small-player/trial.sh off ;;
save) [ -d count ] && cp -a count $O/ || python3 -B rom.py write $O/count
    for e in gb:GB gba:GBA nes:FC sfc:SNES md:MD sms:MS; do [ -d /storage/roms/${e#*:} ] || { mkdir /storage/roms/${e#*:} && MADE="$MADE ${e#*:}"; }; cp $O/count/ZZTEST-count.${e%:*} /storage/roms/${e#*:}/ || stop "no folder ${e#*:}"; done
    python3 /flash/bird/bird-library-index.py --wait /storage/bird-data || stop "index"   # the menu lists only what the catalogue has; it lies under the cover, so the card's own stays
    python3 -B drive.py sp5 ${ROUNDS:-2} 2>&1 | tee -a $O/run.log; [ ${PIPESTATUS[0]} = 0 ] || stop "SP5"; look 1 save
    python3 -B drive.py sp5 50 2>&1 | tee -a $O/run.log; [ ${PIPESTATUS[0]} = 0 ] || stop "SP5" ;;
build20) games 'time|both' | while read -r core rel; do say "step 2 $rel"; times build20 "$core" "$rel" warm:1 cold:3 ready:3 readylast:3 warm:10 </dev/null; n=$((n+1)); look $n build20 </dev/null; done ;;
split) games 'both' | while read -r core rel; do say "split $rel"; tag=${core%%_*}
        python3 -B drive.py recent "$rel" || stop "menu"
        # cold reads the card and unpacks, packed only unpacks, warm does neither, ready has what a start reads ahead
        # (the everyday first game). Those with + are traced.
        for way in warm cold packed cold packed cold packed warm warm warm ready ready ready cold+ warm+ ready+; do
            ./game-start 30 > "$O/split-$tag-gs.tmp" 2>/dev/null & gs=$!
            rm -f $O/split-one.jsonl
            RECENT=1 FIRST=/usr/lib/bird/first-game BIRD_READY=/usr/bin/bird-ready python3 -B firsts.py $O/split-one.jsonl "$core" "$rel" $way </dev/null || say "FAILED $way $rel"
            wait $gs
            if [ -s $O/split-one.jsonl ]; then cat $O/split-one.jsonl >> "$O/split-$tag.jsonl"
                mv "$O/split-$tag-gs.tmp" "$O/split-$tag-gs-$(wc -l < "$O/split-$tag.jsonl").txt"; fi
            case $way in *+) mv steps-$tag-${way%+}-1.txt "$O/steps-$tag-${way%+}.txt" 2>/dev/null ;; esac
        done
        python3 -B drive.py recent "$rel"; n=$((n+1)); look $n split </dev/null
    done
    # C's loader prints no times of its own (LD_DEBUG says nothing there): the whole of a start that only says its version
    python3 -c 'import os, subprocess as sp, time
for i in range(12):
    if i in (0, 6): [os.posix_fadvise(os.open(f, os.O_RDONLY), 0, 0, os.POSIX_FADV_DONTNEED) for f in ("/usr/bin/retroarch", "/flash/SYSTEM")]
    t = time.monotonic(); sp.run(["/usr/bin/retroarch", "--version"], stdout=sp.DEVNULL, stderr=sp.DEVNULL); print("cold" if i in (0, 6) else "warm", round((time.monotonic()-t)*1000, 1), "ms")' > $O/link.txt ;;
port) # PORT='PORTS/Name.sh' [N=5] [PLAY=15], or a PSP or DS game (DS: a copy under its own name, its save lies beside it): how long closing it takes, and whom it waited for
    [ -f "/storage/roms/${PORT:?}" ] || stop "MISSING $PORT"
    python3 -B drive.py recent "$PORT" && python3 -B drive.py port $O/port.jsonl ${N:-5} "$PORT" ${PLAY:-15} || stop "port" ;;
closing) # ../ports: is a save made in a port's last second whole, with the build's bird-scope and with new-scope's. ARMS='new first first new': the menu first. Then REAL='ports/A.sh|ports/B.sh' (small letters, as the menu's list has it), as port does. A PSP game too, or one in RetroArch: KIND=none ARMS='old first first old' REAL='PSP/Name.iso'. From 24 on ARMS='waits build build waits'
    python3 -B closing.py make && python3 /flash/bird/bird-library-index.py --wait /storage/bird-data || stop "closing"
    for arm in ${ARMS:-old new new old}; do scope $arm; for kind in ${KIND:-tee map1 map2}; do [ $kind != none ] || continue; say "closing $arm $kind"
            python3 -B drive.py recent "ports/ZZTEST-$kind.sh" </dev/null || stop "menu"; python3 -B closing.py run $O/closing.jsonl $kind $arm ${N:-3} </dev/null || say "FAILED closing $arm $kind"; done
        [ $arm != first -a $arm != build ] || [ $kind = none ] || [ -n "${LOOP:-}" ] || python3 -B closing.py while $O/while.jsonl $kind </dev/null || say "FAILED while it closes"   # what a person does meanwhile
        [ -z "${LOOP:-}" ] || python3 -B closing.py loop $O/loop.jsonl $kind </dev/null || say "FAILED with a loop"   # LOOP=1: a sound thread that never sleeps
        printf '%s' "${REAL:-}" | tr '|' '\n' | while read -r rel || [ -n "$rel" ]; do say "closing $arm $rel"
            python3 -B drive.py recent "$rel" </dev/null && python3 -B drive.py port $O/port.jsonl ${N:-3} "$arm $rel" ${PLAY:-15} </dev/null || say "FAILED port $arm $rel"; done
        scope old; done ;;
player) sh small-player/trial.sh on || stop "small player"
    games 'both' | while read -r core rel; do say "step 3 $rel"; times player "$core" "$rel" warm:1 cold:3 ready:3 warm:10 </dev/null; n=$((n+1)); look $n player </dev/null; done
    sh small-player/trial.sh off ;;
exits) arms="usual quick"; [ ! -x new-retroarch ] || arms="usual new quick newquick"   # new-retroarch: another RetroArch to try beside the build's,
    [ ! -x before-retroarch ] || arms="$arms before"   # before-retroarch: the same without the one change in question
    [ ! -x probe-retroarch ] || arms=probe   # probe-retroarch: with ../exit/probe.patch, how early a picture could be there. Alone: its log is not free
    games "${EXITS:-both}" | while read -r core rel; do
        python3 -B drive.py recent "$rel"
        for arm in $arms $(printf '%s\n' $arms | tac); do
            case $arm in *quick) touch /run/bird/quick-close ;; probe) touch /run/bird/exit-probe ;; esac
            case $arm in new*|before|probe) mount --bind "${arm%quick}-retroarch" /usr/bin/retroarch || stop "$arm" ;; esac
            say "step 4 $rel $arm"; python3 -B drive.py exits $O/exits.jsonl 5 "$rel $arm" </dev/null || say "FAILED exit $rel $arm"
            rm -f /run/bird/quick-close /run/bird/exit-probe; ! mountpoint -q /usr/bin/retroarch || umount /usr/bin/retroarch
        done
        if [ -z "${EXITS:-}" ]; then sh small-player/trial.sh on || stop "small player"
            say "step 4 $rel player"; python3 -B drive.py exits $O/exits.jsonl 10 "$rel player" </dev/null || say "FAILED exit $rel player"
            sh small-player/trial.sh off; fi
        n=$((n+1)); look $n exits </dev/null
    done ;;
button) mkdir -p $O/button; python3 -B button.py write $O/button || stop "button.py"
    for e in gb:GB gba:GBA sfc:SNES; do d=/storage/roms/${e#*:}; [ -d $d ] || { mkdir $d && MADE="$MADE ${e#*:}"; }
        cp $O/button/ZZTEST-button.${e%:*} $d/ || stop "no folder $d"; done
    python3 /flash/bird/bird-library-index.py --wait /storage/bird-data || stop "index"   # the menu knows only games in its catalogue
    for rel in GB/ZZTEST-button.gb GBA/ZZTEST-button.gba SNES/ZZTEST-button.sfc; do
        python3 -B drive.py recent "$rel" || stop "menu"
        for arm in RetroArch player player RetroArch; do [ $arm = RetroArch ] || sh small-player/trial.sh on || stop "small player"
            say "button $rel $arm"; python3 -B drive.py button $O/button.jsonl 40 "$rel $arm" "$rel" </dev/null || say "FAILED button $rel $arm"
            [ $arm = RetroArch ] || sh small-player/trial.sh off; done
    done ;;
scene) games 'both|fit' | while read -r core rel; do   # SECONDS_EACH: ten minutes for the heaviest games, two otherwise
        python3 -B drive.py recent "$rel" || stop "menu"
        for arm in RetroArch player; do [ $arm = RetroArch ] || sh small-player/trial.sh on || stop "small player"
            say "scene $rel $arm"; python3 -B drive.py scene $O/scene.jsonl ${SECONDS_EACH:-120} "$rel $arm" "$rel" </dev/null || say "FAILED scene $rel $arm"
            [ $arm = RetroArch ] || sh small-player/trial.sh off; done; n=$((n+1)); look $n scene </dev/null
    done ;;
systems) # needs a build that has them (23) and their folders chosen. PICK='X1 PET' for some of them. The pictures in out/systems.jsonl.d have to be looked at
    [ -d ROMS ] || stop "copy ROMS/ of trial-new-systems here"; kit on
    python3 /flash/bird/bird-library-index.py --wait /storage/bird-data || stop "index"
    python3 -B systems.py $O/systems.jsonl ${PICK:-} </dev/null 2>&1 | tee -a $O/run.log; kit off ;;
*) say "no such step $s" ;;
esac; done
[ ! -e $O/stopped ] || exit 1; say "done"
