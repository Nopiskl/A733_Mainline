# Radxa Cubie A7A 的 U-Boot 架构与部署

[English](README.md) · [项目首页](../README.zh-CN.md) · [Radxa 打包工程](u-boot-dlan17)

已有 Radxa Debian R9 系统，只想试用新内核时，可以沿用卡上现有的引导程序。制作全新的 Armbian Edge 系统时，交给 Armbian 构建 SPL 和 U-Boot。两条路径都生成 `u-boot-sunxi-with-spl.bin`，但在 SD 卡上的写入位置不同。

| 启动方案 | 代码与固件来源 | SD 卡布局 |
|---|---|---|
| [Radxa R9](#radxa-r9) | dlan17 打包版本 `2026.04-6`，U-Boot 源码 `7358ae9f6c72` | 使用该版本安装脚本的合并镜像分支时，SPL 从 128 KiB 即扇区 256 开始 |
| [Armbian Edge](#armbian-edge) | 主线 U-Boot `v2026.07`，叠加 Armbian `3f4972ab` 中的 35 个补丁 | SPL 从 8 KiB 即扇区 16 开始 |
| [EDK2](../EDK2/tools/firmware/README.md#中文说明) | Radxa rsdk-t8 的 boot0、monitor、SCP 和 EDK2 固件 | boot0 从扇区 256 开始，启动包从扇区 24576 开始 |

表中一个扇区为 512 字节。这些位置只适用于对应的 SD 卡布局。不要把不同方案的启动区拼在同一张卡上。

## Radxa R9

### 从打包工程找到真正的 U-Boot 源码

本仓库用 Git 子模块固定了 [Radxa 的 u-boot-dlan17 打包工程](https://github.com/radxa-pkg/u-boot-dlan17/tree/523f571ebb1d1891f74eb59385e257a0fb1ca6d2)。它的[下级子模块](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/.gitmodules)分别提供 U-Boot 源码、TF-A、ARISC、DRAM 支持和打包工具。在 A733_Mainline 根目录执行以下命令，按记录的版本取回源码。

```bash
git submodule update --init --recursive -- u-boot/u-boot-dlan17
git submodule status --recursive -- u-boot/u-boot-dlan17
git -C u-boot/u-boot-dlan17/src rev-parse HEAD
```

打包工程对应 `523f571ebb1d1891f74eb59385e257a0fb1ca6d2`，其中 `src` 对应 `7358ae9f6c7209ad70ccfe121b6f608b0d1960fa`。这就解释了为什么 [R9 启动记录](../a733-hardware-acceleration/integration/sources.lock)中的版本串以 `g7358ae9f6c72` 结尾。

按上游的[开发容器配置](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/.devcontainer/devcontainer.json)准备交叉编译器和 SCP 工具链。进入打包工程根目录执行以下命令。

```bash
make deb
ls -l out/radxa-cubie-a7s/{setup.sh,u-boot-sunxi-with-spl.bin}
```

只需要 A733 统一启动文件时，在同一环境执行 `make radxa-cubie-a7s` 即可。[Debian 软件包链接规则](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/debian/u-boot-dlan17.links)让 `/usr/lib/u-boot/radxa-a733` 指向 A7S 产物目录。

### 为什么 A7A 构建目标叫 A7S

[Makefile.local](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/.github/local/Makefile.local#L69-L81) 选用的 [radxa-cubie-a7s_defconfig](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/configs/radxa-cubie-a7s_defconfig) 开启了 `CONFIG_RADXA_UNIFIED_IMAGE`。同一份镜像启动后读取硬件标识，再决定用哪块板的配置。虽然 `src/configs` 中也能找到独立的 A7A 配置，当前 Debian 打包规则选择的是统一镜像。

```text
A733 Boot ROM
    └─ SPL 与 DRAM 初始化
         └─ FIT 启动镜像
              ├─ BL31（EL3 固件）
              ├─ SCP 固件
              ├─ U-Boot 与控制设备树
              └─ BL31 将控制权交给 U-Boot
                   └─ board_late_init()
                        ├─ 读取板号
                        ├─ 修正 PCIe 引脚并点亮启动 LED
                        └─ 设置 fdtfile → 启动菜单 → Linux
```

打包规则将 `awbin/a733/ddr.bin` 作为早期 DRAM 初始化输入，将 `awbin/a733/bl31.bin` 传给 U-Boot。`scp.bin` 由 ARISC 工程按 `sun60iw2p1` 配置生成。仓库虽然带有 TF-A 子模块，这个 A733 构建目标实际使用的是预置 BL31。

[board_late_init()](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/board/sunxi/board.c#L886-L905) 调用 [radxa_set_board_type()](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/board/sunxi/cubie_board.c)。匹配 A7A 需要同时满足 `allwinner,sun60i-a733`、PK24 高电平和 [GPADC 通道 2](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/board/sunxi/cubie_board.h) 读数在 1519–1619 mV 之间。匹配后有两组动作。

- **U-Boot 自身使用的设备树**　将 PCIe 电源、唤醒和复位分别设为 PE11、PE12、PE13，并通过低电平有效的 PJ26 控制启动 LED。
- **Linux 使用的设备树**　将 `fdtfile` 设为 `allwinner/sun60i-a733-cubie-a7a.dtb`。若 extlinux 启动项显式写了 `fdt`，还要检查该路径最终选中的文件。

### 在 R9 上部署

1. **只换内核**　保留 SD 卡启动区。把配套的 Image、initrd 和 A7A DTB 放入独立目录，安装对应的 `/lib/modules/<release>`，用根分区 UUID 指定根文件系统。
2. **保留回退路径**　[原 R9 试启动](../a733-hardware-acceleration/integration/docs/README.zh-CN.md)在第 1 个 FAT 分区创建一次性标记。[a7a-once.cmd](../a733-hardware-acceleration/integration/boot/a7a-once.cmd) 先删除标记并确认，再用 `sysboot` 加载第 3 分区的试启动菜单。下一次开机可回到原菜单。[配置模板](../a733-hardware-acceleration/integration/boot/trial.conf.in)包含特定版本路径和 UUID 占位符，移植前应核对。
3. **更换引导程序**　优先在 R9 SD 镜像副本上操作，保留原卡用于恢复。核对[安装脚本的 update_bootloader()](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/setup/u-boot_setup-allwinner.sh) 中合并 SPL 文件对应的分支。SD 卡偏移为 128 KiB，UFS 和 SPI 另有处理。
4. **启动检查**　在 U-Boot 命令行执行 `version`、`printenv fdtfile` 和 `mmc list`。日志中应出现 `Override default fdtfile to allwinner/sun60i-a733-cubie-a7a.dtb`。如果板号识别失败，优先检查 GPIO 和 ADC 读数。

## Armbian Edge

[板级配置](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/boards/radxa-cubie-a7a.csc)选择 `radxa_cubie_a7a_defconfig`。[sun60iw2 系列配置](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/sources/families/sun60iw2.conf#L69-L96)使用主线 U-Boot `v2026.07`（`ece349ade297`），并从 [jernejsk/arm-trusted-firmware](https://github.com/jernejsk/arm-trusted-firmware/tree/5bc9605cbfc175276920c3204658c025da3ae279) 的 `a733` 分支编译 BL31。[补丁 0031](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/patch/u-boot/v2026.07-sun60iw2-edge/0031-arm64-dts-allwinner-add-Radxa-Cubie-A7A.patch) 添加了 A7A 的 defconfig 和控制设备树。SPL 加载 FIT 后由 BL31 进入 U-Boot，再由发行版的启动脚本加载 Linux。

先按[项目首页](../README.zh-CN.md#armbian-edge)准备同级的 Armbian 构建目录。以下命令从 A733_Mainline 根目录开始。仅需要引导程序包时执行 `uboot`，需要完整 Minimal 镜像时执行 `build`。

```bash
cd ../armbian-build
opts=(BOARD=radxa-cubie-a7a BRANCH=edge RELEASE=trixie BUILD_DESKTOP=no
      BUILD_MINIMAL=yes KERNEL_CONFIGURE=no KERNELBRANCH=tag:v7.3.9)
./compile.sh uboot "${opts[@]}"
./compile.sh build "${opts[@]}"
```

软件包输出到 `output/debs/`，整盘镜像输出到 `output/images/`。需要大核调频修复或 KDE 桌面时，在构建阶段加入 [Armbian 额外补丁](../armbian-build-patch/README.zh-CN.md)。[写入函数](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/sources/families/sun60iw2.conf#L207-L225)把合并文件放到镜像偏移 8192 字节处。把完整镜像写入备用 SD 卡之前，可以逐字节核对启动区。

```bash
# 在 armbian-build 目录中把 IMG 设为同一次构建的未压缩 .img 文件路径
: "${IMG:?Set IMG to the matching .img file}"
bin=cache/sources/u-boot-worktree/u-boot-sun60iw2-edge/v2026.07/u-boot-sunxi-with-spl.bin
test -s "$bin" && cmp -n "$(stat -c %s "$bin")" -i 0:8192 "$bin" "$IMG"
```

退出状态为 0 表示内容一致。如果已经清理编译缓存，也可以用 `dpkg-deb -x` 解开同次构建的 `linux-u-boot-radxa-cubie-a7a-edge` 软件包，从解包目录的 `usr/lib/linux-u-boot-edge-radxa-cubie-a7a/` 中取得合并文件。

用磁盘镜像工具把解压后的完整系统镜像写到备用 SD 卡。写入会覆盖目标盘分区，请先核实盘符。从这张卡启动，通过 115200 波特率的串口查看输出。正常情况下先出现 `U-Boot SPL 2026.07`，随后出现 `U-Boot 2026.07`。如果只看到第一行，先检查 DRAM 初始化和 FIT 加载。如果能进入 U-Boot 但 Linux 启动失败，再核对启动设备、DTB 和根分区 UUID。

启动后用 `uname -r` 查看内核版本，用 `tr -d '\0' </proc/device-tree/model` 查看机型，用 `findmnt -no SOURCE,UUID /` 核对根分区。确认引导程序版本应看 SPL、U-Boot 输出或 `version` 命令。

## 致谢

感谢 [dlan17](https://github.com/dlan17) 在 A733 启动固件和 [TF-A 移植](https://github.com/dlan17/trusted-firmware-a/tree/A733)方面的工作，感谢 Radxa 公开统一启动镜像的源码和打包规则。也感谢 U-Boot 与 Armbian 社区为 A7A 主线启动方案提供的支持。
