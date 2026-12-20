# A733 Mainline

[简体中文](README.zh-CN.md)

Linux and firmware support for the **Radxa Cubie A7A** with the Allwinner A733. Choose a boot path first. The kernel and user space guides can then be used independently.

| Start here | Purpose |
|---|---|
| [U-Boot](u-boot/README.md) | Keep the Radxa R9 bootloader, rebuild the dlan17 package, or boot Armbian Edge |
| [Armbian patches](armbian-build-patch/README.md) | Restore CPU-B clock selection, configure Plasma and include PowerVR firmware in the initramfs |
| [Hardware acceleration](a733-hardware-acceleration/README.md) | [PowerVR and Mesa](a733-hardware-acceleration/GPU/docs/README.md), [Cedrus and FFmpeg](a733-hardware-acceleration/Cedrus/docs/README.md), [etnaviv and Teflon](a733-hardware-acceleration/NPU/docs/README.md) |
| [EDK2](EDK2/README.md) | Build the A7A UEFI firmware and package it with Radxa's early boot components |

## Armbian Edge

Keep the Armbian build framework next to this checkout. Run these commands from the repository root if you need a fresh framework checkout.

```bash
git clone https://github.com/armbian/build.git ../armbian-build
git -C ../armbian-build checkout 3f4972ab998a51c0fb169a6ca4d350bc26c6555f
```

For a first build, use [the default overlay](armbian-build-patch/README.md#prepare-a-separate-directory) with Linux 7.3.9 and Debian Trixie. The optional `--with-accelerators` overlay contains a snapshot of kernel patches `0236–0240` and their configuration. [The acceleration guide](a733-hardware-acceleration/README.md) can regenerate those inputs from the individual modules. Choose one method for a build.