# Keep the configuration directory locked across read, edit and rename.
# The kernel drops the lock on exit. No traps on the caller or stale PID.
bird_edit_settings() (
    set -o pipefail
    local dir=${J_CONF%/*} input=$J_CONF out
    [[ -d $dir ]] || mkdir -p "$dir" || exit 1
    exec 9<"$dir" || exit 1
    flock -x 9 || exit 1
    [[ ! -L $input ]] || exit 1
    if [[ ! -f $input ]]; then
        [[ $1 == set ]] || exit 1
        # Its folder still names a file that the card doesn't give back.
        for out in "$input"*; do [[ $out != "$input" ]] || exit 1; done
        input=/usr/config/system/configs/system.cfg
    fi
    if [[ $1 == delete ]]; then
        # Avoid replacing the file when the key is already absent.
        grep -qF -- "$2=" "$input" || { [[ $? == 1 ]] && exit 0; exit 1; }
    fi
    out=$dir/.bird-settings.$BASHPID.$RANDOM
    [[ ! -e $out && ! -L $out ]] || exit 1
    umask 077
    set -C
    exec 8>"$out" || exit 1
    trap 'rm -f "$out"' EXIT
    trap 'exit 1' INT TERM
    # Lines that are no settings go when sorted, and awk may end a line at a zero
    # byte. One copy of the damaged file stays. The read finds such a byte.
    if [[ ! -e $J_CONF.damaged ]] && { IFS= read -r -d '' _ <"$input" ||
        { [[ $1 == sort ]] && LC_ALL=C grep -q '^[^a-z0-9]' "$input"; }; }; then
        cp -p "$input" "$J_CONF.damaged" || { rm -f "$J_CONF.damaged"; exit 1; }
    fi
    # awk may take a read error for the end of the file. cat says so.
    if [[ $1 == sort ]]; then
        cat "$input" | LC_ALL=C awk '/^[a-z0-9]/' | sort >&8 || exit 1
    else
        [[ $2 =~ ^[[:alnum:]] && $2 != *=* && $2 != *$'\n'* ]] || exit 1
        cat "$input" | BIRD_KEY=$2 awk 'index($0, ENVIRON["BIRD_KEY"] "=") != 1' >&8 || exit 1
        if [[ $1 == set && ${3-} != default ]]; then
            printf '%s=%s\n' "$2" "${3-}" >&8 || exit 1
        fi
    fi
    exec 8>&-
    chmod --reference="$input" "$out" && mv -f "$out" "$J_CONF" || exit 1
    trap - EXIT
)
set_setting() { bird_edit_settings set "$@"; }
del_setting() { bird_edit_settings delete "$@"; }
sort_settings() { bird_edit_settings sort; }

# Both ABIs in this root understand --bird-session. Only the direct
# provider needs to compare the reader after user profiles are sourced.
if [[ ${BIRD_EMULATOR:-} == retroarch && ${DISPLAY_PATH:-} == kms &&
      $0 == /flash/bird/run-content.sh ]]; then
    BIRD_ARCH_READER=$(declare -f get_setting)
fi

# Insert after the profile's get_setting definition and before user profiles.
# Give each one-shot generator one consistent snapshot.
# Keep the full upstream lookup for title overrides and nonstandard files.
if [[ $0 == /usr/bin/setsettings.sh && -s $J_CONF && -r $J_CONF ]]; then
    declare -A bird_values=()
    bird_index_settings() {
        local line key
        while IFS= read -r line || [[ -n $line ]]; do
            case $line in
                ''|'#'*) continue ;;
                *=*) key=${line%%=*} ;;
                *) return 1 ;;
            esac
            case $key in ''|*[!a-zA-Z0-9._-]*) return 1 ;; esac
            # Like the provider, keep the first occurrence, even if empty.
            if [[ ! ${bird_values[$key]+set} ]]; then
                bird_values[$key]=${line#*=}
            fi
        done <"$J_CONF"
    }
    if bird_index_settings; then
        # Only the fallback wrapper supplies a session. An empty mode masks
        # the previous launch's bare key while retaining global fallback.
        if [[ ${BIRD_NETPLAY_MODE+present} ]]; then
            bird_values[netplay.mode]=$BIRD_NETPLAY_MODE
        fi
        bird_lookup() {
            local key value
            bird_value=
            # The caller supplies platform and setting names, never a ROM
            # filename or configuration value as an array subscript.
            for key in ${2:+"$2.$1"} "system.$1" "$1" "global.$1"; do
                value=${bird_values[$key]-}
                if [[ -n $value ]]; then
                    bird_value=$value
                    return
                fi
            done
            return 0
        }
        get_setting() {
            local bird_value
            bird_lookup "$1" "$2"
            if [[ -n $bird_value ]]; then printf '%s\n' "$bird_value"; fi
        }
        bird_indexed_reader=$(declare -f get_setting)
    else
        unset bird_values
    fi
    unset -f bird_index_settings
fi
