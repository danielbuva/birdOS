#!/bin/sh
# Mac side: authorize Dot's VM key for tools/cloud/gateway.py and nothing else.
#
#   tools/cloud/gateway-install.sh 'ssh-ed25519 AAAA... birdos-dot-vm'
#   tools/cloud/gateway-install.sh --remove
#
# The key only works from tailnet addresses, gets no terminal, forwarding or
# agent, and always runs the gateway. Units start disabled; this turns on
# file exchange only. Remote Login (sshd) must be on for the line to work.
set -eu
repo=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd -P)
keys=$HOME/.ssh/authorized_keys
marker=birdos-dot-gateway
python=$(command -v python3)

mkdir -p "$HOME/.ssh" && chmod 700 "$HOME/.ssh"
touch "$keys" && chmod 600 "$keys"
tmp=$(mktemp "$HOME/.ssh/authorized_keys.XXXXXX")
grep -v " $marker\$" "$keys" >"$tmp" || :
if [ "${1:-}" = --remove ]; then
	mv "$tmp" "$keys"
	"$python" -B "$repo/tools/cloud/gateway.py" disable all >/dev/null
	echo 'Dot gateway key removed and everything disabled.'
	exit 0
fi
case "${1:-}" in
ssh-ed25519\ *) ;;
*) rm -f "$tmp"; echo 'usage: gateway-install.sh "ssh-ed25519 KEY [comment]" | --remove' >&2; exit 2 ;;
esac
set -- $1
printf 'from="100.64.0.0/10,fd7a:115c:a1e0::/48",restrict,command="%s -B %s/tools/cloud/gateway.py" %s %s %s\n' \
	"$python" "$repo" "$1" "$2" "$marker" >>"$tmp"
mv "$tmp" "$keys"
"$python" -B "$repo/tools/cloud/gateway.py" enable files
for unit in B C; do
	[ -f "$repo/kernel/work/integration-08fe2b7/$unit.py" ] || echo "note: no wrapper for $unit yet; set it in ~/.config/birdos-gateway/config.json"
done
if ! nc -z -G 2 127.0.0.1 22 2>/dev/null; then
	echo 'Remote Login is off. Turn it on (needs your password):'
	echo '  System Settings > General > Sharing > Remote Login'
fi
command -v tailscale >/dev/null || [ -d /Applications/Tailscale.app ] || echo 'Tailscale is not installed on this Mac.'
