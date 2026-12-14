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
        get_setting() {
            local key value
            # The caller supplies platform and setting names, never a ROM
            # filename or configuration value as an array subscript.
            for key in ${2:+"$2.$1"} "system.$1" "$1" "global.$1"; do
                value=${bird_values[$key]-}
                if [[ -n $value ]]; then
                    printf '%s\n' "$value"
                    return
                fi
            done
            return 0
        }
    else
        unset bird_values
    fi
    unset -f bird_index_settings
fi
