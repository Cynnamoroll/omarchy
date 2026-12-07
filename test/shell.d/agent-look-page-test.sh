#!/bin/bash

set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/base-test.sh"

if [[ ! -x /usr/bin/node ]]; then
  skip "look page needs Arch's Node"
  exit 0
fi

test_tmp=$(mktemp -d)
trap 'rm -rf "$test_tmp"' EXIT
mkdir -p "$test_tmp/bin"
printf '<!doctype html><title>look</title>\n' >"$test_tmp/page.html"

# A Chrome that can't start with its sandbox, as where user namespaces are
# blocked: it quits unless told --no-sandbox, and logs each start either way.
cat >"$test_tmp/bin/google-chrome-stable" <<SH
#!/bin/bash
if [[ " \$* " == *" --no-sandbox "* ]]; then
  echo unsandboxed >>"$test_tmp/starts"
else
  echo sandboxed >>"$test_tmp/starts"
fi
SH
chmod +x "$test_tmp/bin/google-chrome-stable"

look() {
  PATH="$test_tmp/bin:$PATH" TMPDIR=$test_tmp "$ROOT/bin/omarchy-agent-look-page" "$test_tmp/page.html" --after 0 --out "$test_tmp/look.png" "$@"
}

rm -f "$test_tmp/starts"
if output=$(unset OMARCHY_LOOK_PAGE_NO_SANDBOX; look 2>&1); then
  fail "look page fails when Chrome can't start with its sandbox" "$output"
fi
[[ $(<"$test_tmp/starts") == "sandboxed" ]] || fail "look page never starts Chrome without its sandbox unasked" "$(<"$test_tmp/starts")"
[[ $output == *"OMARCHY_LOOK_PAGE_NO_SANDBOX=1"* ]] || fail "look page says how to run without the sandbox" "$output"
pass "look page fails closed when Chrome can't start with its sandbox"

rm -f "$test_tmp/starts"
OMARCHY_LOOK_PAGE_NO_SANDBOX=1 look >/dev/null 2>&1 || true
[[ $(<"$test_tmp/starts") == $'sandboxed\nunsandboxed' ]] || fail "OMARCHY_LOOK_PAGE_NO_SANDBOX=1 lets Chrome run without its sandbox" "$(<"$test_tmp/starts")"
pass "OMARCHY_LOOK_PAGE_NO_SANDBOX=1 lets Chrome run without its sandbox"
