# Cubie A7A 启动与 CPU 时钟实机记录

[English](README.md) · **简体中文** · [项目首页](../../README.zh-CN.md) · [GPU 与桌面](../../GPU/docs/reports/README.zh-CN.md)

Radxa Cubie A7A 上先后使用过两套系统。R9 试启动记录展示了怎样从原有 SD 卡启动另一套内核。Armbian 记录解释了为什么 CPU6 和 CPU7 一直停在 26 MHz，并给出了切换父时钟后的测量结果。**两套补丁序列中的 `0235` 含义不同。**

| 日期 | 系统 | `0235` 的作用 |
|---|---|---|
| 2026-12-15 | Radxa Debian 13 KDE R9，Linux `7.3.8-a733-gpu1` | 为 R9 的 BL31 保留 16 MiB 内存 |
| 2026-12-16 | Armbian Edge Debian 13，Linux `7.3.9-edge-sun60iw2` | 选择 Cortex-A76 集群的专用 PLL，使用不会休眠的方式等待锁定 |

## 1. R9 一次性试启动

这块 4 GB 开发板沿用了 U-Boot `2026.04-6-boot-dlan17-g7358ae9f6c72`、BL31 和 29.7 GiB SD 卡。根据 UUID 确认，两次挂载的根文件系统是同一个 ext4 分区。R9 将它识别为 `mmcblk1p3`，试启动内核将它识别为 `mmcblk0p3`。

[源码清单](../sources.lock)锁定 Linux v7.3.8 和 Armbian `75472e6e`。[239 个补丁](../patches/linux/series)包括 Armbian 的 237 个补丁，其中 `0215` 调整了上下文，另加 R9 内存预留和 `0236` PowerVR 固件元数据。[补丁重放](evidence/r9-boot/patch-replay.txt)得到相同的源码树。[配置重建](evidence/r9-boot/config-replay.txt)与[首启配置](../config/first-boot.config)逐字节一致。

1. 将 Image、DTB、initrd 和试启动菜单放在独立目录。以 `/boot.scr` 运行的 [U-Boot 脚本](../boot/a7a-once.cmd)先删除同一张卡第 1 分区上的 `/a7atry.flg` 并确认它已消失，再选择第 3 分区的试启动菜单。下一次启动仍默认进入原 R9 菜单。
2. [initramfs 钩子](../boot/zz-a733-recovery)创建临时 systemd 定时器，开机五分钟仍未通过 SSH 确认就请求重启。这个机制依赖系统进入 systemd。如果在启动早期卡住，可能仍需断电重上。
3. 约 45 秒后有线 SSH 恢复，执行[确认脚本](../boot/confirm-ssh.sh)取消定时器。[启动快照](evidence/r9-boot/boot.txt)显示网口协商到 1 Gbit/s、HDMI 已连接、一次性标记已删除。[独立 SSH 连接](evidence/r9-boot/ssh-idle.txt)空闲 310 秒后仍能执行命令。[图形测试结束时](evidence/r9-boot/after.txt)，tty1、ttyS0、SSH 和 zram 均处于活动状态，失败服务数为零。

实际启动的 Image 的 SHA-256 以 `e328f786` 开头，配置摘要以 `a15185c7` 开头。首次配置缺少 zram，后来补入匹配的 `zram.ko`，得到约 1.9 GiB 交换区。[带 zram 的重构配置](../config/a733-gpu1.config)生成的 Image 摘要以 `5553060a` 开头，版本字符串与首版相同。可用清单中的完整摘要核对镜像和配套模块。

## 2. 桌面菜单和恢复入口

[桌面安装脚本](../boot/install-plasma-boot.sh)增加了优先级更高的 `/extlinux/extlinux.conf`。[板端快照](evidence/r9-boot/board-status.txt)同时列出两层菜单。上层菜单默认选择 `desktop`，使用独立的 `initrd.desktop`。下层 `/boot/extlinux/extlinux.conf` 仍默认选择 `l0`。上一节的一次性试启动流程只适用于上层菜单尚不存在的状态。

| 入口 | 当时的用途 |
|---|---|
| `desktop` | 7.3.8 Plasma Wayland，使用同一根文件系统 |
| `l0` | R9 `6.6.98-8-aw2511` 正常启动项，可用于维护。此时用户态已移除原厂图形栈。 |
| `l0r` | R9 附加 `single` 参数，适合本地救援，网络和 SSH 可能不会启动。 |

一次热重启后 SSH 没有恢复。断电重上后 SSH 恢复，登录界面黑屏。冷启动后执行[桌面确认脚本](../boot/confirm-plasma-boot.sh)，移除了单独设置的六分钟定时器，此后不再自动回退。[恢复检查记录](evidence/r9-boot/recovery-preflight.txt)显示 [restore-r9-menu.sh](../boot/restore-r9-menu.sh) 以只读方式核对过菜单与 R9 文件。该步骤只确认了恢复所需文件就绪。热重启失败的原因仍待定位。

## 3. Armbian Edge 大核时钟

CPU6 和 CPU7 共用 `policy6`。当时 CPU-B 的父时钟仍为 `osc26M`。PLL 虽然已预设为 520 MHz，但 `CLK_SET_RATE_NO_REPARENT` 使频率请求继续沿用当前父时钟。这解释了为什么 CPUFreq 请求较高的频率档位时，循环执行依然很慢。

[早期在线实验](evidence/cpu-7.3.9/live-failure.txt)触发了原子上下文调度错误和一次 Oops。原来的 PLL 使能回调可能在时钟框架持有自旋锁时休眠。请勿重新加载旧测试模块。[Armbian 用户补丁](../../../armbian-build-patch/userpatches/kernel/archive/sun60iw2-7.3/0235-clk-sunxi-ng-a733-restore-cpu-b-pll.patch)改用 `readl_poll_timeout_atomic` 检查锁定和更新位，超时时恢复寄存器。驱动探测时，如果集群仍在 26 MHz 且预设值在允许范围内，就选择 `pll-cpu-b`。电压表与 PLL 倍频值保持不变。

[修复后的启动日志](evidence/cpu-7.3.9/boot-ok.log)记录了构建标识 `armbian-a7a-cpub #2`。驱动探测时为 520 MHz，接着 CPUFreq 切到 780 MHz。Oops、警告和原子上下文调度错误均为零。内核 taint 4096 来自外部 AIC 模块。KWin 可调度到 CPU0–7，继续使用 QPainter 和 1080p60。

### 测量结果

每项数据取同一段 AArch64 两千万次递减循环绑核运行三次的中位数。短测试包含 `schedutil` 拉升频率所需的时间。

| 核心 | [原内核](evidence/cpu-7.3.9/before.log) | [重启进入修复版](evidence/cpu-7.3.9/after-boot.log) |
|---|---:|---:|
| CPU6 | 866.248 ms | 10.317 ms |
| CPU7 | 866.198 ms | 12.105 ms |

- [调频档位遍历](evidence/cpu-7.3.9/sweep.log)从 416 到 2002 MHz，12 档升降各一次。24 次目标频率、`cpuinfo_cur_freq` 和公共时钟框架读数均一致。调压器报告 0.8 至 1.05 V，逐档与电压表一致。这里使用的是软件读数。
- 两个大核各跑一份 OpenSSL SHA-256，[45 次逐秒采样](evidence/cpu-7.3.9/load.log)中两核均为 2002 MHz，温区最高读数为 54.684 °C。负载结束后集群可回到 416 MHz。
- [Armbian 原始记录](evidence/cpu-7.3.9/board-results.zh-CN.txt)说明当时只替换了 SD 卡上的内核和 `System.map`，保留 U-Boot、TF-A、DTB、initramfs 和模块。已有发行版镜像和 Debian 包仍包含原内核，重装该包可能覆盖修复。构建时可按[项目指南](../../README.zh-CN.md)先复制本地 Armbian 用户补丁，再合入其他补丁。

图形报告中的桌面回调对照发生在时钟修复之前。这里的循环耗时不能用来推算桌面帧率。

测试结束时的状态快照省略了两行账户状态信息。[校验值](evidence/SHA256SUMS)对应此处收录的文件。
