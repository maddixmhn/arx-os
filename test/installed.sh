#!/bin/bash
# Every check runs and says its name, so one start tells everything that is wrong.
exec > >(tee /dev/ttyS0) 2>&1
bad=0
check() {
  local name=$1 out; shift
  if out=$("$@" 2>&1); then echo "ok   $name"; else echo "FAIL $name: $(tail -c 400 <<< "$out" | tr '\n' ' ')"; bad=1; fi
}
no_live_user() { ! getent passwd arx; }
no_autologin() {
  local settings; settings=$(lightdm --show-config 2>&1); test -n "$settings" || return 1
  ! grep -E 'autologin-user[[:space:]]*=[[:space:]]*[^[:space:]]' <<< "$settings"
}
no_installer() { local left; left=$(find /home/tester /etc/skel /usr/share/applications -iname '*calamares-install*.desktop'; find /home/tester /etc/skel -iname '*calamares*.desktop'); echo "$left"; test -z "$left"; }
picture() { local real; real=$(readlink -f "$1"); echo "$real"; test "$real" = /usr/share/arx/desktop.png; }
online_packages() { apt-get indextargets --format '$(URI)' | grep -E '^https?://.*/binary-amd64/Packages'; }
same() { echo "$1, expected $2"; test "$1" = "$2"; }

check user same "$SUDO_USER" tester
check disk same "$(findmnt -no SOURCE / | cut -c1-8)" /dev/vda
check kernel same "$(uname -r)" "KERNEL_RELEASE"
check uefi test -d /sys/firmware/efi
check live-user no_live_user
check autologin no_autologin
check arx-man-package same "$(dpkg-query -W -f='${db:Status-Status}' arx-man)" installed
check arx-man /usr/bin/arx-man --version
check arx-man-menu grep -x 'Exec=env BROWSER=arx-window arx-man' /usr/share/applications/arx-man.desktop
check arx-man-icon test -s /usr/share/icons/hicolor/scalable/apps/arx-man.svg
check picture test -s /usr/share/arx/desktop.png
check login-picture picture /etc/alternatives/desktop-background
check desktop-picture picture /usr/share/backgrounds/xfce/xfce-x.svg
check installer-gone no_installer
check package-update apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=3 update -qq
check package-sources online_packages
if [ "$bad" = 0 ]; then echo SYSTEMVERIFIED; else echo CHECKFAILED; fi
