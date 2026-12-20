# Radxa Cubie A7A fixes for Armbian Edge

**English** · [简体中文](README.zh-CN.md)

Target **radxa-cubie-a7a** (Allwinner A733), Debian 13 Trixie, ARM64. The reference build uses [Armbian 3f4972ab](https://github.com/armbian/build/tree/3f4972ab998a51c0fb169a6ca4d350bc26c6555f) and [Linux v7.3.9](https://github.com/gregkh/linux/tree/d88db0afbbce4f1e9d73fcd16ec4ed872b6a5bc5). Armbian supplies the 237 base patches in `sun60iw2-7.3`.

## What to use

- [userpatches](userpatches/) contains the 13 local files matched against the original CPU and KDE build manifests. Only **0235** changes kernel source. The board configuration and image hooks complete the desktop setup.
- [optional/accelerators](optional/accelerators/) adds **0236–0240** and a merged Edge kernel configuration. These came from the separate A733 acceleration series. Enable them explicitly for that work.
- The R9 Linux 7.3.8 patch numbered `0235` reserves BL31 memory. Keep it out of this series.

| Local change | Effect |
|---|---|
| [0235 CPU-B PLL](userpatches/kernel/archive/sun60iw2-7.3/0235-clk-sunxi-ng-a733-restore-cpu-b-pll.patch) | Reparents the Cortex-A76 cluster left at 26 MHz. Polls the PLL atomically and restores the register on timeout. |
| [Board override](userpatches/config/boards/radxa-cubie-a7a.csc) | Loads `sun50i_cpufreq_nvmem` on Minimal. Allows video for the Trixie Edge KDE build. |
| [KDE extension](userpatches/extensions/a7a-kde.sh) | Installs Mesa from Trixie backports and GPU diagnostics. Disables suspend and hibernation. |
| [Wayland setup](userpatches/customize-image-host.sh) and [session settings](userpatches/a7a-kde/wayland.sh) | Select the display engine by path when present. Use a software cursor and QPainter for the SDDM greeter. |
| [Display extension](userpatches/extensions/a7a-display.sh) | Sets `cma=128M`, includes PowerVR firmware in initramfs, loads CPUFreq and installs a QPainter profile for new users. |
| [CPU guard](userpatches/a7a-kde/a7a-cpu-guard.service) | Restricts UID 1000 to CPUs 0–5 only if policy6 reports 26000 kHz at service start. |
| [QEMU workaround](userpatches/extensions/a7a-build-qemu.sh) | Temporarily runs `systemd-sysusers` through the builder's ARM64 QEMU. Use only for the old binfmt account-lock failure. |

The archived [Image rebuild helper](userpatches/a7a-cpu/build-image.sh) depends on the original workspace, kernel image hash and `cache/a7a-host/run`. Normal Armbian builds ignore it.

## Prepare a separate directory

Run the commands from this folder in Bash. Keep `armbian-build` next to the A733_Mainline checkout or adjust `ARMBIAN`. [prepare.sh](prepare.sh) verifies [SHA256SUMS](SHA256SUMS), creates a fresh directory and prints its absolute path. It refuses an existing destination. Armbian can add its own templates to this copy.

```bash
set -e
ARMBIAN="$(realpath ../../armbian-build)"
UP="$(./prepare.sh ../../userpatches-a7a)"
```

For the optional accelerator build, use the following command **instead of the last line**.

```bash
UP="$(./prepare.sh --with-accelerators ../../userpatches-a7a-accel)"
```

The optional series adds the PowerVR firmware declaration (`0236`), Cedrus clock, decoder and device tree changes (`0237–0239`), and etnaviv VIP9000 support (`0240`). Its configuration comes from `a733-hardware-acceleration/integration/edge.py stage`. Mesa and FFmpeg source patches are separate. Do not apply the same kernel patches twice.

## Build

Use the same Bash session. Armbian reads the selected `USERPATCHES_PATH` in place of its usual `userpatches` directory.

```bash
cd "$ARMBIAN"
opts=(BOARD=radxa-cubie-a7a BRANCH=edge RELEASE=trixie KERNELBRANCH=tag:v7.3.9
      KERNEL_CONFIGURE=no USERPATCHES_PATH="$UP")
./compile.sh kernel "${opts[@]}"
```

To include the desktop settings, build a KDE image. A kernel-only build does not execute the image hooks.

```bash
./compile.sh build "${opts[@]}" BUILD_DESKTOP=yes BUILD_MINIMAL=no A7A_KDE=yes \
  DESKTOP_ENVIRONMENT=kde-plasma DESKTOP_TIER=minimal \
  ENABLE_EXTENSIONS=a7a-kde,a7a-display
```

For the original build host's `Failed to take /etc/passwd lock: Invalid argument` error, use `ENABLE_EXTENSIONS=a7a-build-qemu,a7a-kde,a7a-display`. The helper expects `/usr/bin/qemu-aarch64` inside the target filesystem. The original image used `AIC8800_VERSION=5.0+git20260123.5f7be68d-12`. Package repositories can change.

## Verification and scope

The earlier board logs recorded `pll-cpu-b` as the CPU-B parent. All 24 transitions across 12 OPPs matched the requested frequencies. The board loaded `rogue_36.56.104.183_v1.fw`, reserved 128 MiB CMA and ran KWin with QPainter. PowerVR offscreen rendering worked. Native Vulkan presentation failed in that software-composited session.

The historical results cover the updated SD card. The original image files predate the fixes. The optional series has a separate source replay check. Inspect the running system with the commands below.

```bash
sudo cat /sys/kernel/debug/clk/cpu-b/clk_parent
cat /sys/devices/system/cpu/cpufreq/policy6/cpuinfo_cur_freq
grep '^Cma' /proc/meminfo
sudo dmesg | grep -E 'CPU-B clock|powervr.*loaded firmware'
# In a Plasma terminal
a7a-gpu-check
```

For subsequent builds, omit `USERPATCHES_PATH` and the A7A desktop options to return to your original Armbian settings.
