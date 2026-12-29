#!/bin/bash
set -euo pipefail
trap 'echo CHECKFAILED' ERR
test "$SUDO_USER" = tester
test "$(findmnt -no SOURCE / | cut -c1-8)" = /dev/vda
test "$(uname -r)" = "KERNEL_RELEASE"
test -d /sys/firmware/efi
if getent passwd arx >/dev/null; then exit 1; fi
settings=$(lightdm --show-config 2>&1)
test -n "$settings"
if printf '%s\n' "$settings" | grep -E 'autologin-user[[:space:]]*=[[:space:]]*[^[:space:]]' >/dev/null; then exit 1; fi
test "$(dpkg-query -W -f='${db:Status-Status}' arx-man)" = installed
/usr/bin/arx-man --version
grep -qx 'Exec=env BROWSER=arx-window arx-man' /usr/share/applications/arx-man.desktop
test -s /usr/share/icons/hicolor/scalable/apps/arx-man.svg
test -s /usr/share/arx/desktop.png
test "$(readlink -f /etc/alternatives/desktop-background)" = /usr/share/arx/desktop.png
test "$(readlink -f /usr/share/backgrounds/xfce/xfce-x.svg)" = /usr/share/arx/desktop.png
test ! -e /usr/share/applications/calamares-install-debian.desktop
test -z "$(find /home/tester /etc/skel -iname '*calamares*.desktop')"
apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=3 update -qq
apt-get indextargets --format '$(URI)' | grep -E '^https?://.*/binary-amd64/Packages' >/dev/null
echo SYSTEMVERIFIED
