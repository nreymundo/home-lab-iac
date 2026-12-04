#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

echo "==> Pre-build: Generating ks.cfg with SSH keys from 1Password..."
../scripts/generate-autoinstall.sh http/ks.cfg.template http/ks.cfg

echo "==> Running Packer build..."
packer build "$@" .
