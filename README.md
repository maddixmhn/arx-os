<div align="center">

<img src="./.github/arx-mark-dark.svg#gh-light-mode-only" width="88" alt="ARX">
<img src="./.github/arx-mark-light.svg#gh-dark-mode-only" width="88" alt="ARX">

# ARX OS

**A desktop with ARX built in.**

A Debian desktop that ships with the ARX tools ready to go.

</div>

---

A Debian 13 desktop with ARX built in. Private and early: version 0.1, for 64-bit PCs.

- **ARX** opens in its own window: camera, X-ray, Earth Console, Knowledge Graph. It needs the internet.
- **ARX Code** is the coding agent. Run `arxcode` in a terminal.
- **Offline model**: run `arx-model` once. It installs Ollama and builds ARX from Google's Gemma 4 E2B (about 4.6 GB). ARX Code finds it by itself.
- **Installer**: Calamares, with optional disk encryption.

## Try it

GitHub builds the image on every push and starts it in a virtual machine. Open the latest run under Actions, download `arx-os-iso`, and write the `.iso` to a USB stick with balenaEtcher. Starting from the stick does not change the computer. **Installing erases the disk you choose.**

It does not run on Macs with Apple silicon.

## Where things are

| Path | What it holds |
| --- | --- |
| `auto/config` | Image settings |
| `config/package-lists/` | Debian packages |
| `config/includes.chroot/` | Files copied into the system, including the ARX `Modelfile` |
| `config/hooks/normal/` | Installs ARX Code from its checked release |
| `test/boot.sh` | UEFI and BIOS start test |

Built from Debian packages, each under its own licence. ARX OS is not affiliated with Debian. Gemma 4 is by Google, Apache-2.0.
