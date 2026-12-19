#!/bin/bash
set -euo pipefail

# Usage: fetch-ssh-keys.sh [cloudinit|kickstart]
# Requires: 1Password CLI (op) authenticated with a service account token
# (OP_SERVICE_ACCOUNT_TOKEN), the target vault ID (IAC_1PASSWORD_VAULT_ID),
# and jq. The token is consumed from the environment by op and is never
# printed or logged.

FORMAT="${1:-cloudinit}"

readonly OP_ITEM_CATEGORY="SSH Key"
readonly OP_ITEM_TAG="packer"

die() {
  echo "ERROR: $1" >&2
  if [[ $# -gt 1 ]]; then echo "$2" >&2; fi
  exit 1
}

command -v op &> /dev/null ||
  die "1Password CLI (op) not found" "Install: sudo pacman -S 1password-cli (Arch) or use the vendor install method"
command -v jq &> /dev/null ||
  die "jq not found" "Install: sudo pacman -S jq (Arch) or sudo apt-get install jq (Ubuntu)"

[[ -n "${OP_SERVICE_ACCOUNT_TOKEN:-}" ]] ||
  die "OP_SERVICE_ACCOUNT_TOKEN is not set" "Provide a 1Password service account token in the environment"
[[ -n "${IAC_1PASSWORD_VAULT_ID:-}" ]] ||
  die "IAC_1PASSWORD_VAULT_ID is not set" "Provide the 1Password vault ID in the environment"

# List SSH key items tagged for Packer, sorted by item ID for a stable key order
ITEM_IDS=$(op item list --vault "$IAC_1PASSWORD_VAULT_ID" --categories "$OP_ITEM_CATEGORY" --tags "$OP_ITEM_TAG" --format json |
  jq -r 'sort_by(.id) | .[].id') ||
  die "Failed to list 1Password SSH key items (check 'op' authentication)"

[[ -n "$ITEM_IDS" ]] || die "No 1Password SSH key items tagged '$OP_ITEM_TAG' found in vault $IAC_1PASSWORD_VAULT_ID"

KEYS_RAW=""
while IFS= read -r item_id; do
  key=$(op read "op://$IAC_1PASSWORD_VAULT_ID/$item_id/public key") ||
    die "Failed to read public key for 1Password item $item_id"
  KEYS_RAW+="$key"$'\n'
done <<< "$ITEM_IDS"

[[ -n "${KEYS_RAW//[[:space:]]/}" ]] || die "Failed to fetch SSH public keys from 1Password"

if [[ "$FORMAT" == "cloudinit" ]]; then
  prefix='      -'
elif [[ "$FORMAT" == "kickstart" ]]; then
  prefix='sshkey --username=fedora'
else
  die "Unknown format '$FORMAT'. Use 'cloudinit' or 'kickstart'"
fi

while IFS= read -r key; do
  [[ -z "$key" ]] && continue
  echo "$prefix \"$key\""
done <<< "$KEYS_RAW"
