#!/bin/bash
# Boots the image twice, with UEFI and with legacy BIOS, and requires a desktop on screen.
set -euo pipefail
iso=$1; mkdir -p shots
for fw in uefi bios; do
  args=(); [ $fw = uefi ] && args=(-bios /usr/share/ovmf/OVMF.fd)
  qemu-system-x86_64 -enable-kvm -m 4096 -smp 2 -cdrom "$iso" -vga std -display none \
    -nic user,model=virtio-net-pci -monitor unix:mon,server,nowait "${args[@]}" & vm=$!
  ok=0
  for i in $(seq 1 16); do
    sleep 10
    echo "screendump shots/$fw.ppm" | sudo socat - UNIX-CONNECT:mon >/dev/null
    sleep 1; convert "shots/$fw.ppm" "shots/$fw.png"
    colours=$(identify -format %k "shots/$fw.png"); echo "$fw $((i*10))s colours=$colours"
    # A boot menu or console has a few hundred colours, the desktop has thousands.
    [ "$i" -ge 9 ] && [ "$colours" -gt 3000 ] && { ok=1; break; }
  done
  kill $vm; wait $vm 2>/dev/null || true; rm -f mon "shots/$fw.ppm"
  [ $ok = 1 ] || { echo "$fw: no desktop appeared"; exit 1; }
done
