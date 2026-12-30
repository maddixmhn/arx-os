<div align="center">

<img src="./.github/arx-mark-dark.svg#gh-light-mode-only" width="88" alt="ARX">
<img src="./.github/arx-mark-light.svg#gh-dark-mode-only" width="88" alt="ARX">

# ARX OS

**A desktop with ARX built in.**

A Debian desktop that ships with the ARX tools ready to go.

</div>

---

A Debian 13 desktop with ARX built in. Early: version 0.2, for 64-bit PCs.

| The desktop | ARX Man at the first start |
| --- | --- |
| ![The ARX OS desktop with its panel and the installer](docs/shots/desktop.png) | ![ARX Man on ARX OS](docs/shots/arx-man.png) |

Both pictures come from the start test on GitHub, which boots every image with UEFI and with BIOS.

- **ARX Man** opens with the desktop. It looks at the computer, asks what you need, installs the model runner when you press the button, and brings a model that fits.
- **ARX Agent** opens in its own window: camera, anatomy, Earth Console, Knowledge Graph. It needs the internet.
- **ARX Code** is the coding agent. Run `arxcode` in a terminal.
- **Offline model**: run `arx-model` once. It installs Ollama and builds ARX from Google's Gemma 4 E2B (about 4.6 GB). ARX Code finds it by itself.
- **Installer**: Calamares, on the desktop, with optional disk encryption. GitHub installs every image on a virtual disk with UEFI, starts from it and checks the result. Installing without internet and with a legacy BIOS was tried once, also in a virtual machine. Real computers and disk encryption have not been tested yet.

## Keep your Linux distribution

[Linux package guide · راهنمای فارسی](docs/packages.html) covers Debian, Ubuntu, Fedora, Arch and openSUSE. Open the HTML file locally after downloading the repository. Review `packages.json` and `install.py` before running `python3 install.py install arx-vpn` to preview.

The weekly workflow checks public, stable GitHub Releases and proposes changes by pull request. A null version means no public release was pinned. Private projects have no download links. Review the publisher, filenames and hashes together. A hash checks the download against the reviewed file list. It does not authenticate the publisher.

## Image kernel

`scripts/kernel.sh` verifies the kernel.org tarball of the long-term release `v6.18.71` against Greg Kroah-Hartman’s signing fingerprint before extracting it. Change the tag there when kernel.org lists a newer 6.18 release. The builder uses Debian’s hardware configuration and builds a local image package. This kernel has no distribution Secure Boot signature. Review upstream security fixes before distributing an image.

## Try it

Download the ISO from Releases or extract it from the Actions artifact `arx-os-iso`. For a split release, put only the matching parts in an empty folder. Join them in numeric order with `copy /b *.part* arx.iso` in Windows Command Prompt or `cat *.part* > arx.iso` in a macOS or Linux terminal. Compare the result with `IMAGE.sha256` using PowerShell `Get-FileHash arx.iso`, macOS `shasum -a 256 arx.iso` or Linux `sha256sum arx.iso`. For a single ISO, substitute its filename.

**Writing the image erases the USB stick. Installing ARX OS with Erase disk destroys all data on the selected disk. Back up your files and check the drive size and name before each step.**

- **Windows** — Open Rufus, choose the USB device, select the ISO and press Start. Choose DD mode if asked.
- **macOS** — In balenaEtcher, choose Flash from file, select the ISO, select the USB stick and click Flash. Ignore any request to initialise the written disk.
- **Linux** — In GNOME Disks, select the USB drive, open the drive menu, choose Restore Disk Image, select the ISO and start restoring.

Boot the 64-bit PC from USB with Secure Boot disabled. Try the live desktop first. Open **Install ARX OS** to install. Remove the stick before booting the installed system.

It does not run on Macs with Apple silicon.

## Where things are

| Path | What it holds |
| --- | --- |
| `auto/config` | Image settings |
| `config/package-lists/` | Debian packages |
| `config/includes.chroot/` | Files copied into the system, including the ARX `Modelfile` |
| `config/hooks/normal/` | Installs ARX Code and ARX Man from checked sources |
| `test/boot.sh` | Starts the image with UEFI and BIOS and reads ARX Man on the screen |

The files in this repository are under the MIT licence. The image is built from Debian packages, each under its own licence. ARX OS is not affiliated with Debian. Gemma 4 is by Google, Apache-2.0.
