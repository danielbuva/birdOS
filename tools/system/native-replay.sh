#!/usr/bin/env bash
# GitHub ARM64 builder stages; diagnostics only, no release or device access.
# Used by native-replay.yml and system-build.yml.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
: "${RUNNER_TEMP:?}" "${GITHUB_STEP_SUMMARY:?}"
docker_root=$(docker info --format '{{.DockerRootDir}}')

{
    printf 'Source: `%s`\n\n' "$(git -C "$here" rev-parse HEAD)"
    printf '| Stage | Exit | Seconds | Runner free (KiB) | Docker free (KiB) |\n'
    printf '| --- | ---: | ---: | ---: | ---: |\n'
} >> "$GITHUB_STEP_SUMMARY"

free_kib() {
    # Keep the original build exit status if the diagnostic itself fails.
    local value
    value=$(df -Pk -- "$1" 2>/dev/null | awk 'NR == 2 {print $4}') || value=
    printf '%s' "${value:-unknown}"
}

# BIRD_STAGES overrides the native sequence (system-build.yml passes the multilib one).
read -r -a stages <<< "${BIRD_STAGES:-fetch check base fetch-boot firmware kernel early fetch-cores cores apps clients \
    fetch-native-apps native-apps fetch-reader reader system-native system-native-test native-boot-test}"
for stage in "${stages[@]}"; do
    printf '::group::%s\n' "$stage"
    started=$SECONDS
    rc=0
    "$here/build.sh" "$stage" || rc=$?
    elapsed=$((SECONDS - started))
    runner_free=$(free_kib "$RUNNER_TEMP")
    docker_free=$(free_kib "$docker_root")
    printf '| %s | %s | %s | %s | %s |\n' \
        "$stage" "$rc" "$elapsed" "$runner_free" "$docker_free" >> "$GITHUB_STEP_SUMMARY"
    printf '::endgroup::\n'
    if (( rc != 0 )); then
        printf '::error::Native replay stage %s exited %s after %s s. See disk readings in the job summary.\n' \
            "$stage" "$rc" "$elapsed"
        exit "$rc"
    fi
done
