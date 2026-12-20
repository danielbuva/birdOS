#!/bin/bash
# Dot's VM side of the guarded line to dani's Mac (see tools/cloud/README.md).
# The Mac runs only tools/cloud/gateway.py for this key, so every request is
# one of its verbs; anything else is refused there.
#
#   tools/cloud/mac.sh key                 make this VM's key, print the Mac's authorized_keys line
#   tools/cloud/mac.sh up                  join the tailnet (TS_AUTHKEY), userspace networking
#   tools/cloud/mac.sh send-build DIR NAME checksum DIR and copy it to the Mac inbox
#   tools/cloud/mac.sh VERB [ARGS...]      status, inputs, snapshot C, bench C mem, trial C run ...
#
# Needs BIRD_MAC_HOST (the Mac's tailnet name) and BIRD_MAC_USER. On a VM that
# does not keep files between sessions, store the private key from `key` as
# the secret BIRD_MAC_SSH_KEY and the tailnet key as TS_AUTHKEY.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
state=${BIRD_DOT_HOME:-$HOME/.config/birdos-dot}
key=$state/mac_ed25519
mkdir -p "$state" && chmod 700 "$state"
# Short-lived VMs keep the key as an environment secret instead of a file.
if [ -n "${BIRD_MAC_SSH_KEY:-}" ] && [ ! -f "$key" ]; then
    (umask 077 && printf '%s\n' "$BIRD_MAC_SSH_KEY" >"$key")
    ssh-keygen -y -f "$key" >"$key.pub"
fi

ssh_mac() {
    : "${BIRD_MAC_HOST:?set BIRD_MAC_HOST to the Mac tailnet name}" "${BIRD_MAC_USER:?set BIRD_MAC_USER}"
    [ -f "$key" ] || { echo "no key: run $0 key and install it on the Mac" >&2; exit 1; }
    local proxy=()
    command -v tailscale >/dev/null && proxy=(-o 'ProxyCommand=tailscale nc %h %p')
    exec ssh -T -i "$key" -o IdentitiesOnly=yes -o BatchMode=yes -o ServerAliveInterval=30 \
        -o UserKnownHostsFile="$state/known_hosts" -o StrictHostKeyChecking=accept-new \
        "${proxy[@]}" "$BIRD_MAC_USER@$BIRD_MAC_HOST" -- "$@"
}

case "${1:-}" in
key)
    [ -f "$key" ] || ssh-keygen -q -t ed25519 -N '' -C birdos-dot-vm -f "$key"
    echo "Give dani this line for tools/cloud/gateway-install.sh on the Mac:"
    cat "$key.pub" ;;
up)
    : "${TS_AUTHKEY:?set TS_AUTHKEY (a tagged, ephemeral key from the tailnet admin)}"
    command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
    if ! tailscale status >/dev/null 2>&1; then
        sudo -n sh -c 'nohup tailscaled --tun=userspace-networking --state=mem: >/var/log/tailscaled.log 2>&1 &' ||
            nohup tailscaled --tun=userspace-networking --state=mem: >/tmp/tailscaled.log 2>&1 &
        for _ in $(seq 20); do tailscale status >/dev/null 2>&1 && break; sleep 1; done
    fi
    tailscale up --auth-key="$TS_AUTHKEY" --hostname="birdos-dot-vm" --accept-routes=false
    tailscale status | head -n 5 ;;
send-build)
    [ $# = 3 ] && [ -d "$2" ] || { echo "usage: $0 send-build DIR NAME" >&2; exit 2; }
    dir=$(cd "$2" && pwd) name=$3
    (cd "$dir" && find . -type f ! -name SHA256SUMS -printf '%P\0' | sort -z | xargs -0 sha256sum >SHA256SUMS)
    echo "sending $(du -sh "$dir" | cut -f1) as $name" >&2
    tar -C "$dir" -cf - . | ssh_mac put-build "$name" ;;
''|-h|--help)
    sed -n '2,12p' "$0" ;;
*)
    ssh_mac "$@" ;;
esac
