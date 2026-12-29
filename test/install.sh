#!/bin/bash
set -euo pipefail
mkdir -p shots
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
truncate -s 20G "$work/disk.raw"
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars.fd"
kernel=$(dpkg-deb -f config/packages.chroot/linux-image-*.deb Package)
sed "s/KERNEL_RELEASE/${kernel#linux-image-}/" test/installed.sh > "$work/check"
timeout 40m python3 test/installer.py "$work" "$1"
