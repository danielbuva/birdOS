"""Specialize the fallback launcher in the private root, before compression."""
import hashlib
from pathlib import Path
import re
import sys


def ordered_settings(script):
    """Specialize the pinned script after settings.patch, before argv routing."""
    # The original parallel writers shared both the append file and a
    # generated shell program. Keep the upstream decision functions in
    # source order with one owner for managed keys and output.
    # Only transform complete assignments. Leave compound expressions alone.
    def assign(match):
        indent, local, dest, key = match.groups()
        prefix = f"local {dest}\n{indent}" if local else ""
        return f'{indent}{prefix}bird_read {dest} "{key}"'

    script, assignments = re.subn(
        r'^( *)(local )?([A-Z0-9_]+)="?\$\(game_setting "?([a-zA-Z0-9_.]+|\$\{1\})"?\)"?$',
        assign, script, flags=re.M)
    script, jobs = re.subn(r'^(set_[a-z0-9_]+) &$', r'\1', script, flags=re.M)
    if assignments != 35 or jobs != 25:
        raise ValueError(f"review settings assignments {assignments} and jobs {jobs}")
    return script


def binary_selector(runner):
    body, = re.findall(r"^retroarch_binary\(\) \{\n.*?^\}", runner, re.M | re.S)
    return body


def filter_selector(script, runner):
    # AArch64 PCSX and its armhf alias need opposite plugin trees.
    start = script.index("declare -a IS_32BIT=(")
    end = script.index("\n)", start) + 2
    script = script[:start] + binary_selector(runner) + script[end:]
    start = script.index("            local CHECK_BITNESS=")
    end = script.index('                add_setting "none" "video_filter"', start)
    return script[:start] + '''            local RAD_BINARY BITS=64
            retroarch_binary "$CORE"
            if [[ $RAD_BINARY == retroarch32 ]]; then BITS=32; fi
''' + script[end:]


def specialize(vendor, runner):
    if hashlib.sha256(vendor).hexdigest() != "9d654a46b310045788808700597e9c00d99ca5730ed0ca95e426e02c33fc30f5":
        raise ValueError("review upstream launch and cleanup policy")
    script = vendor.decode()
    core = '-L /tmp/cores/${CORE}_libretro.so'
    if script.count(core) != 1:
        raise ValueError("review compatibility core lookup")
    script = script.replace(core, '-L "${BIRD_PROVIDER_DIR:-/tmp/cores}/${CORE}_libretro.so"')

    def replace(start, end, replacement=""):
        nonlocal script
        a = script.index(start)
        b = script.index(end, a + len(start))
        script = script[:a] + replacement + script[b:]

    replace("    ### Assume we're running 64bit Retroarch", "    ### Configure specific emulator requirements",
            binary_selector(runner) + '\n    retroarch_binary "$CORE"\n    export RABIN=$RAD_BINARY\n\n')

    # The vendor writes a path for a separate guide reader. Do that here
    # without another shell, login profile or rm error on every miss.
    replace('  /usr/bin/game-guides-tool', '### Function Library', r'''guide=/storage/.config/sdl2text/game_guide.path
if [[ -f ${1%.*}.txt ]]; then
    mkdir -p "${guide%/*}" && printf '%s\n' "${1%.*}.txt" >"$guide"
elif [[ -e $guide ]]; then
    rm -f "$guide"
fi

''')
    # Keep a named pairing agent only when one was actually running.
    # Do not kill by substring or start an unrelated transient service.
    replace('        bluetooth enable', '        set_kill')
    replace('function bluetooth()', '### Enable logging')
    replace('bluetooth disable', 'set_kill stop', '''if [[ $BLUETOOTH_STATE == 1 ]] && systemctl -q is-active bluetooth-agent.service; then
    systemctl stop bluetooth-agent.service || exit 1
    trap 'systemctl -q is-active bluetooth.service && systemctl start --no-block bluetooth-agent.service' EXIT
fi
''')
    replace('        rm ${ROMNAME}.nvmem*', '\n', '        : # retain adjacent NVRAM')
    # Reuse the direct path's policy. Legacy cards keep the upstream
    # destinations. Never launch after a failed generation or migration.
    policy, = re.findall(r"^retroarch_save_profile\(\) \{\n.*?^\}", runner, re.M | re.S)
    replace('NETWORK_PLAY="No"', '\n', '')
    replace('SET_SETTINGS_TMP=', '\n')
    # Mode is one launch's input. Only inspect options, never the ROM name
    # or substrings of controller values. Preserve host > client > spectator.
    replace('    # Make sure NETWORK_PLAY', '    ### Set set_kill', r'''    bird_mode=
    previous=
    for option in "${@:2}"; do
        case $option in
            --host|--host=*) bird_mode=host; break ;;
            --connect|--connect=*) bird_mode=client ;;
            spectator)
                if [[ $previous == --netplaymode && -z $bird_mode ]]; then bird_mode=spectator; fi ;;
            --netplaymode=spectator)
                if [[ -z $bird_mode ]]; then bird_mode=spectator; fi ;;
        esac
        previous=$option
    done

''')
    replace('    ### Configure retroarch', '  ;;\n  *)', r'''    EXTRAOPTS=$(BIRD_ARGV=1 BIRD_NETPLAY_MODE="$bird_mode" /usr/bin/setsettings.sh "${PLATFORM}" "${ROMNAME}" "${CORE}" \
        --controllers="${CONTROLLERCONFIG}" --autosave="${AUTOSAVE}" --snapshot="${SNAPSHOT}") || quit 1

''' + policy + '''
    RAD_DATA=/storage/bird-data
    if [[ -n ${BIRD_PROVIDER_DIR:-} || -f $RAD_DATA/Bird/state/save-profile ]]; then
        RAD_ROM=$ROMNAME
        RAD_CORE=$CORE
        RAD_SOURCE=$RETROARCH_APPEND_CONFIG
        RAD_APPEND=$RAD_SOURCE.bird
        retroarch_save_profile && mv -f "$RAD_APPEND" "$RAD_SOURCE" || quit 1
    fi

    options=()
    if [[ -n $EXTRAOPTS ]]; then mapfile -t options <<<"$EXTRAOPTS"; fi
''')
    script = script.replace(' --config ${RETROARCH_TEMP_CONFIG}', ' "${options[@]}" --config ${RETROARCH_TEMP_CONFIG}')
    # The SP has one panel, one CPU cluster and no controlled fan.
    replace('### Set the cores to use', '### Configure GPU performance mode', 'unset EMUPERF\n\n')
    replace('if [ "${DEVICE_HAS_FAN}"', '### Display mode')
    replace('### Disable touch on the secondary screen', '### Go back to system display mode')
    replace('### Restore cooling profile.', '### Restore system GPU')
    return script


if __name__ == "__main__":
    target, runner, settings = map(Path, sys.argv[1:])
    # Emit a complete argument per line for the wrapper. The direct path
    # still expects the original one-line cache format.
    source = runner.read_text()
    generator = filter_selector(ordered_settings(settings.read_text()), source)
    for flag, value, count in (("host", "", 4), ("connect", "${NETPLAY_HOST_IP}", 2),
                               ("set-shader", "/tmp/shaders/${SHADER}", 1)):
        original = f'echo -n " --{flag}' + (f' {value}' if value else '') + '"'
        if generator.count(original) != count:
            raise ValueError("review RetroArch argument producers")
        arg = f"--{flag}" + (f"={value}" if value else "")
        emit = f'printf "%s\\n" "{arg}"'
        if flag == "set-shader":
            emit = f'[[ -z $SHADER ]] || {emit}'
        generator = generator.replace(original, f"if [[ $BIRD_ARGV == 1 ]]; then {emit}; else {original}; fi")
    settings.write_text(generator)
    target.write_text(specialize(target.read_bytes(), source))
