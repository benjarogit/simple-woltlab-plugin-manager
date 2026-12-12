#!/usr/bin/env bash
# Exercise only the index helpers in a disposable repository. Never run the publisher.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
git init -q
git -c user.name=Test -c user.email=test@example.test -c core.hooksPath=/dev/null commit --allow-empty -qm initial
cp "$root/.gitignore" .
mkdir -p tools/fixtures/demo releases
# shellcheck disable=SC1090
source <(sed -n '/^swpm_release_stage_safe() {/,/^}/p; /^swpm_release_guard_staged() {/,/^}/p' "$root/tools/release-manager.sh")
print_error() { echo "$*" >&2; }
touch swpm-family.{example,schema}.json tools/fixtures/demo/swpm-family.json
for path in swpm-family.json swpm-family.local.json swpm-family.demo.json tools/swpm-force-remove-demo.php; do
    touch "$path"
    if [[ $path == *.json ]]; then git check-ignore -q "$path"; fi
    git add -f -- "$path"
    if swpm_release_guard_staged 2>/dev/null; then exit 1; fi
    swpm_release_stage_safe
    git diff --cached --quiet -- "$path"
    test -f "$path"
    swpm_release_guard_staged
done
git ls-files --error-unmatch swpm-family.{example,schema}.json tools/fixtures/demo/swpm-family.json >/dev/null
