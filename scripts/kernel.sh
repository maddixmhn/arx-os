#!/bin/bash
# Run in the disposable Debian image builder, before live-build.
set -euo pipefail
tag=v6.18
signer=ABAF11C65A2970B130ABE3C479BE3E4300411886
out=$PWD/config/packages.chroot
mkdir -p "$out"
work=$(mktemp -d "${TMPDIR:-/tmp}/arx-kernel.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
export GNUPGHOME=$work/gnupg
mkdir -m 700 "$GNUPGHOME"
base=https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-${tag#v}
curl -fsSL --retry 3 "$base.tar.xz" -o linux.tar.xz
curl -fsSL --retry 3 "$base.tar.sign" -o linux.tar.sign
curl -fsSL --retry 3 "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x$signer" -o signer.asc
gpg --batch --import signer.asc 2>import.log
xz -d linux.tar.xz
gpg --batch --status-fd 1 --verify linux.tar.sign linux.tar >status 2>verify.log
awk -v expected="$signer" '$2=="VALIDSIG" && ($3==expected || $NF==expected) { ok=1 } END { exit !ok }' status
tar -xf linux.tar
cd "linux-${tag#v}"
[[ "v$(make -s kernelversion)" == "$tag" || "v$(make -s kernelversion)" == "$tag.0" ]]
# Start with Debian's hardware support, without its signing certificates.
apt-get download linux-image-amd64
image=$(dpkg-deb -f linux-image-amd64_*.deb Depends | cut -d' ' -f1)
apt-get download "$image"
dpkg-deb -x "${image}_"*.deb ../debian
cp ../debian/boot/config-* .config
scripts/config --set-str SYSTEM_TRUSTED_KEYS "" --set-str SYSTEM_REVOCATION_KEYS "" \
  --disable DEBUG_INFO_BTF --enable DEBUG_INFO_NONE --disable DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT \
  --disable MODULE_SIG_ALL --disable LOCALVERSION_AUTO --set-str LOCALVERSION "-amd64"
make olddefconfig
make -j"$(nproc)" bindeb-pkg KDEB_PKGVERSION="${tag#v}-1" KBUILD_BUILD_VERSION=1
cp ../linux-image-*-amd64_*.deb "$out/"
