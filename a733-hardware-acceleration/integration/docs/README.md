# Cubie A7A boot and CPU clock results

**English** · [简体中文](README.zh-CN.md) · [Project](../../README.md) · [GPU and desktop](../../GPU/docs/reports/README.md)

Two different installations were used on the Radxa Cubie A7A. The R9 trial showed how to start a separate kernel from the existing SD card. The Armbian run established why CPU6 and CPU7 stayed at 26 MHz and measured their behavior after changing the parent clock. **Patch number `0235` means different things in these two series.**

| Date | Installation | Purpose of `0235` |
|---|---|---|
| 15 December 2026 | Radxa Debian 13 KDE R9, Linux `7.3.8-a733-gpu1` | Reserve 16 MiB for R9 BL31 |
| 16 December 2026 | Armbian Edge Debian 13, Linux `7.3.9-edge-sun60iw2` | Select the Cortex-A76 cluster PLL and wait for lock without sleeping |

## 1. R9 one-shot boot

The 4 GB board kept U-Boot `2026.04-6-boot-dlan17-g7358ae9f6c72`, BL31 and the 29.7 GiB SD card. The root filesystem was the same ext4 partition by UUID. It appeared as `mmcblk1p3` under R9 and `mmcblk0p3` under the trial kernel.

The [source manifest](../sources.lock) pins Linux v7.3.8 and Armbian `75472e6e`. The [239 patches](../patches/linux/series) include 237 Armbian patches with a context adjustment in `0215`, the R9 reservation and `0236` for PowerVR firmware metadata. [Patch replay](evidence/r9-boot/patch-replay.txt) reproduced the recorded tree. [Configuration replay](evidence/r9-boot/config-replay.txt) reproduced the [first boot configuration](../config/first-boot.config) byte for byte.

1. A separate directory held the Image, DTB, initrd and trial menu. [The U-Boot script](../boot/a7a-once.cmd) ran from `/boot.scr`. It deleted `/a7atry.flg` on partition 1 of the same card and verified its absence before selecting the trial menu on partition 3. The original R9 menu remained the default for the next boot.
2. The [initramfs hook](../boot/zz-a733-recovery) created a temporary systemd timer to request a reboot after five minutes without SSH confirmation. It depends on reaching systemd. An early boot hang can still require a power cycle.
3. Wired SSH returned after about 45 seconds. [Confirmation](../boot/confirm-ssh.sh) canceled the timer. The [boot snapshot](evidence/r9-boot/boot.txt) shows a 1 Gbit/s link, HDMI connected and the flag consumed. An [independent SSH connection](evidence/r9-boot/ssh-idle.txt) survived 310 seconds idle. [After the graphics run](evidence/r9-boot/after.txt), tty1, ttyS0, SSH and zram were active with zero failed services.

The booted Image has SHA-256 prefix `e328f786` and configuration prefix `a15185c7`. It lacked zram, so a matching `zram.ko` was added to provide about 1.9 GiB of swap. The [rebuild with zram](../config/a733-gpu1.config) produced Image `5553060a…` with the same release string. Use the full digests in the manifest to keep each image and its modules together.

## 2. Desktop menu and recovery

The [desktop installer](../boot/install-plasma-boot.sh) introduced a higher priority `/extlinux/extlinux.conf`. The [board snapshot](evidence/r9-boot/board-status.txt) shows both menu files. Only the upper one defaulted to `desktop` with a separate `initrd.desktop`. The lower `/boot/extlinux/extlinux.conf` still defaulted to `l0`. The one-shot procedure above assumes the upper menu is absent.

| Entry | Meaning at that point |
|---|---|
| `desktop` | 7.3.8 Plasma Wayland on the shared root filesystem |
| `l0` | Normal R9 `6.6.98-8-aw2511` boot for maintenance. The previous vendor graphics stack had been removed from user space. |
| `l0r` | R9 with `single`. Local rescue mode can leave networking and SSH inactive. |

SSH failed to return after a warm restart. A power cycle restored SSH, with a black screen at the greeter. [Desktop confirmation](../boot/confirm-plasma-boot.sh) removed the separate six-minute timer after that cold boot. No automatic rollback remained. The [recovery check](evidence/r9-boot/recovery-preflight.txt) verified the menus and R9 files using [restore-r9-menu.sh](../boot/restore-r9-menu.sh) in read-only mode. It establishes file readiness only. The reason for the warm restart failure remains open.

## 3. Armbian Edge CPU-B clock

CPU6 and CPU7 share `policy6`. The cluster clock was still sourced from `osc26M`. The PLL had a 520 MHz preset, but `CLK_SET_RATE_NO_REPARENT` kept frequency requests on the existing parent. This explained the slow loop even when CPUFreq requested a higher operating point.

An [early live experiment](evidence/cpu-7.3.9/live-failure.txt) triggered a scheduling-while-atomic error and an Oops. The old PLL enable callback could sleep under the clock framework's spinlock. Avoid reusing that test module. The [Armbian user patch](../../../armbian-build-patch/userpatches/kernel/archive/sun60iw2-7.3/0235-clk-sunxi-ng-a733-restore-cpu-b-pll.patch) uses `readl_poll_timeout_atomic` to check the lock and update bits and restores the register on timeout. During probe it selects `pll-cpu-b` if the cluster is still on 26 MHz and the preset is in range. It keeps the voltage table and PLL multiplier.

The [new boot log](evidence/cpu-7.3.9/boot-ok.log) records build `armbian-a7a-cpub #2`, 520 MHz at probe, then 780 MHz from CPUFreq. The error count for Oops, warnings and atomic scheduling was zero. External AIC modules accounted for taint 4096. KWin had access to CPUs 0–7 and kept QPainter at 1080p60.

### Measurements

Each value below is the median of three 20-million-iteration AArch64 decrement loops pinned to the indicated core. The short runs include `schedutil` ramp-up time.

| Core | [Original kernel](evidence/cpu-7.3.9/before.log) | [After reboot](evidence/cpu-7.3.9/after-boot.log) |
|---|---:|---:|
| CPU6 | 866.248 ms | 10.317 ms |
| CPU7 | 866.198 ms | 12.105 ms |

- The [operating point sweep](evidence/cpu-7.3.9/sweep.log) visited 12 frequencies from 416 to 2002 MHz in each direction. All 24 readings agreed across the target, `cpuinfo_cur_freq` and the common clock framework. Regulator readings matched the table from 0.8 to 1.05 V. These are software readings.
- With one OpenSSL SHA-256 load per core, [all 45 one-second samples](evidence/cpu-7.3.9/load.log) showed both cores at 2002 MHz. The hottest zone reached 54.684 °C. The cluster could return to 416 MHz after load.
- The [original Armbian notes in Chinese](evidence/cpu-7.3.9/board-results.zh-CN.txt) record a change to the kernel and `System.map` on the SD card. U-Boot, TF-A, DTB, initramfs and modules stayed in place. The existing image and Debian package still contained the previous kernel. Reinstalling that package can overwrite the fix. Copy the local Armbian user patches before staging as described in the [build guide](../../README.md).

The desktop callback comparison in the graphics report predates the clock fix. The loop timings cannot be used to predict a desktop frame rate.

The post-run snapshot omits two lines about account status. The [checksums](evidence/SHA256SUMS) cover the files included here.
