#!/bin/bash
# Boots the image twice, with UEFI and with legacy BIOS, and requires a desktop with the ARX Man window on it.
set -euo pipefail
iso=$1; mkdir -p shots
# One start with everything said on a serial line, to see what a slow start waits for.
mnt=$(mktemp -d); sudo mount -o loop,ro "$iso" "$mnt"
timeout 150 qemu-system-x86_64 -enable-kvm -m 4096 -smp 2 -cdrom "$iso" -display none -nic user,model=virtio-net-pci \
  -kernel "$mnt/live/vmlinuz" -initrd "$mnt/live/initrd.img" -append "boot=live components username=arx hostname=arx console=ttyS0 systemd.show_status=1" \
  -serial file:shots/start.log || true
sudo umount "$mnt"
for fw in uefi bios; do
  args=(); [ $fw = uefi ] && args=(-bios /usr/share/ovmf/OVMF.fd)
  qemu-system-x86_64 -enable-kvm -m 4096 -smp 2 -cdrom "$iso" -vga std -display none \
    -nic user,model=virtio-net-pci -monitor unix:mon,server,nowait "${args[@]}" & vm=$!
  ok=0; said=
  for i in $(seq 1 24); do
    sleep 10
    echo "screendump shots/$fw.ppm" | sudo socat - UNIX-CONNECT:mon >/dev/null
    sleep 1; convert "shots/$fw.ppm" "shots/$fw.png"
    colours=$(identify -format %k "shots/$fw.png"); echo "$fw $((i*10))s colours=$colours"
    # The first screen of ARX Man says what it needs. Reading it proves the window, the program and the page.
    convert "shots/$fw.png" -resize 200% -colorspace Gray "shots/read.png"; said=$(tesseract shots/read.png - 2>/dev/null | tr '\n' ' ')
    if grep -qiE 'ARX MAN' <<<"$said" && grep -qiE 'model runner|computer' <<<"$said"; then ok=1; break; fi
  done
  if [ $ok = 1 ]; then  # the desktop behind the window
    echo "sendkey ctrl-alt-d" | sudo socat - UNIX-CONNECT:mon >/dev/null; sleep 4
    echo "screendump shots/$fw.ppm" | sudo socat - UNIX-CONNECT:mon >/dev/null; sleep 1; convert "shots/$fw.ppm" "shots/$fw-desktop.png"
    # The ARX desktop is black and white. A picture of the desktop environment itself is not.
    tint=$(convert "shots/$fw-desktop.png" -resize 10% -fx 'abs(r-b)' -format '%[fx:int(1000*mean)]' info:); echo "$fw desktop tint=$tint"
    [ "$tint" -lt 30 ] || { echo "$fw: the desktop is not the ARX desktop"; kill $vm; exit 1; }
  fi
  kill $vm; wait $vm 2>/dev/null || true; rm -f mon "shots/$fw.ppm"
  [ $ok = 1 ] || { echo "$fw: ARX Man did not appear. On screen: ${said:-nothing}"; exit 1; }
done
rm -f shots/read.png
