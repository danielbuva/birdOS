#!/bin/sh
# Preserve the one useful ROCKNIX shutdown action without sourcing its complete
# interactive profile or copying an unchanged file on every shutdown.  A
# verified sibling temporary file keeps the previous checkpoint intact until
# the new snapshot is ready for one atomic rename.

set -u
umask 077

SOURCE=/storage/.config/system/configs/system.cfg
BACKUP=/storage/.config/system/configs/system.cfg.backup
LOG=/storage/bird-data/Bird/log/shutdown-latest.log
BACKUP_DIR=${BACKUP%/*}
LOG_DIR=${LOG%/*}
TEMP=
TEMP_STEM=${BACKUP}.tmp.$$
TEMP_SUFFIX=0

cleanup() {
 if [ -n "$TEMP" ]; then
  rm -f -- "$TEMP"
 fi
}

fail() {
 stage=$1
 code=$2
 reason=$3
 printf 'config stage=%s result=failed reason=%s exit=%s\n' \
  "$stage" "$reason" "$code"
 exit "$code"
}

interrupted() {
 trap - HUP INT TERM
 fail signal 79 interrupted
}

log_uptime() {
 UPTIME_PREFIX=$1
 UPTIME_VALUE=
 IFS=' ' read -r UPTIME_VALUE _ </proc/uptime || return 1
 printf '%s%s\n' "$UPTIME_PREFIX" "$UPTIME_VALUE"
}

# Whether these settings are damaged: a last line that was cut, a byte that no
# text has, or no host name. Letters like é are fine: a game's name can be in a key.
damaged() {
 last=$(tail -c 1 "$1") || return 0
 [ -z "$last" ] || return 0
 # Pass a failed first read through the pipe as one bad byte.
 bad=$({ LC_ALL=C tr -d '\011\012\040-\176\200-\377' <"$1" || printf x; } |
       LC_ALL=C tr '\000-\377' x) || return 0
 [ -z "$bad" ] || return 0
 grep -q '^system\.hostname' "$1" && return 1
 [ "$?" -eq 1 ] || return 0
 # A missing host name is allowed only if the backup lacks it too.
 grep -q '^system\.hostname' "$BACKUP"
 [ "$?" -ne 1 ]
}

[ -d "$LOG_DIR" ] || mkdir -p "$LOG_DIR" || exit 70
exec >>"$LOG" 2>&1 || exit 71
trap cleanup EXIT
trap interrupted HUP INT TERM

log_uptime 'Bird fixed shutdown save start uptime=' || \
 fail start 72 uptime-read

# Source and backup are siblings. Only a missing source needs a separate
# directory check to distinguish the two preflight failures.
if [ ! -s "$SOURCE" ]; then
 [ -d "$BACKUP_DIR" ] || fail preflight 73 backup-directory-missing
 fail source-check 74 source-missing-or-empty
fi

if [ -s "$BACKUP" ] && cmp -s "$SOURCE" "$BACKUP" 2>/dev/null; then
 # Send both lines to the exFAT log in one write on the ordinary path.
 log_uptime 'config stage=compare result=unchanged
Bird fixed shutdown save ready uptime=' || {
  printf 'config stage=compare result=unchanged\n'
  fail ready 75 uptime-read
 }
 exit 0
fi
printf 'config stage=compare result=changed\n'

# Use a regular builtin under noclobber. A failed redirection on the special
# builtin ':' would terminate a POSIX shell without a subshell. Skip existing
# non-regular files too, since noclobber alone can still open e.g. a FIFO.
set -C
while [ "$TEMP_SUFFIX" -lt 32 ]; do
 CANDIDATE=$TEMP_STEM.$TEMP_SUFFIX
 if [ ! -e "$CANDIDATE" ] && [ ! -L "$CANDIDATE" ] &&
    true 2>/dev/null >"$CANDIDATE"; then
  TEMP=$CANDIDATE
  break
 fi
 TEMP_SUFFIX=$((TEMP_SUFFIX + 1))
done
set +C
[ -n "$TEMP" ] || fail temp-create 76 exclusive-suffixes-exhausted
printf 'config stage=temp-create result=ready path=%s\n' "$TEMP"

if ! cp -p -- "$SOURCE" "$TEMP"; then
 fail copy 77 copy-failed
fi
printf 'config stage=copy result=complete\n'

# cmp checks both length and contents. Reject even a matching empty copy if
# the source was truncated between the preflight and the copy.
if [ ! -s "$TEMP" ] || ! cmp -s "$SOURCE" "$TEMP"; then
 fail verify 78 byte-mismatch
fi
printf 'config stage=verify result=identical\n'

# The older copy is what the next start repairs damaged settings with.
if [ -s "$BACKUP" ] && damaged "$TEMP"; then
 fail source-check 84 source-damaged
fi

if sync "$TEMP" 2>/dev/null; then
 printf 'config stage=flush result=complete method=file\n'
elif sync -f "$TEMP" 2>/dev/null; then
 printf 'config stage=flush result=complete method=filesystem\n'
elif sync; then
 printf 'config stage=flush result=complete method=global\n'
else
 fail flush 80 sync-failed
fi

if ! mv -f -- "$TEMP" "$BACKUP"; then
 fail commit 81 rename-failed
fi
TEMP=
printf 'config stage=commit result=complete\n'

# Persist the directory entry as well as the already-flushed file.  GNU
# coreutils supports a targeted syncfs through -f; the plain-sync fallback
# preserves compatibility with smaller ROCKNIX recovery toolsets.
if sync "$BACKUP_DIR" 2>/dev/null; then
 printf 'config stage=directory-flush result=complete method=directory\n'
elif sync -f "$BACKUP_DIR" 2>/dev/null; then
 printf 'config stage=directory-flush result=complete method=filesystem\n'
elif sync; then
 printf 'config stage=directory-flush result=complete method=global\n'
else
 fail directory-flush 82 sync-failed
fi

log_uptime 'Bird fixed shutdown save ready uptime=' || \
 fail ready 83 uptime-read
