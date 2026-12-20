# A733 PowerVR 与 Mesa 部署

[English](README.md) · **简体中文** · [GPU 与桌面实机报告](reports/README.zh-CN.md)

[返回项目入口](../../README.zh-CN.md) · [解码](../../Cedrus/docs/README.zh-CN.md) · [推理](../../NPU/docs/README.zh-CN.md)

目标为 Cubie A7A 的 PowerVR BXM-4-64 MC1，BVNC `36.56.104.183`。图形应用经 EGL/GLES、Zink、PowerVR Vulkan 和 `powervr` 渲染。显示由 `sun4i-drm` 负责。`etnaviv` 服务于 NPU。按设备路径和驱动识别节点，避免固定 `card0` 或 `renderD128`。

## 1. 内核与固件

使用[公共步骤](../../README.zh-CN.md)生成 Edge 配置。Armbian 的 `0065–0068` 提供 GPU 门控及设备树，`0202–0205` 处理供电和调频。保留 `CONFIG_DRM_POWERVR=m` 和 `CONFIG_DRM_SUN4I=m`。本目录的 [0236](../patches/linux/0236-powervr-declare-a733-firmware.patch) 在 `pvr_drv.c` 中加入 `MODULE_FIRMWARE`，供 kmod 和 initramfs 工具识别。固件文件需另外安装。

在目标系统核对 `powervr/rogue_36.56.104.183_v1.fw`。可从 [Armbian firmware](https://github.com/armbian/firmware/tree/316863bcae02ba6829e65f479e35cac8ebf4d657/powervr) 获取，分发前查看[许可说明](https://github.com/armbian/firmware/pull/164)。将 `KREL` 设为已安装的 Edge 内核版本。若发行版同名固件摘要不同，可使用内核专属目录，保留原文件。

```bash
set -e
: "${KREL:?填写目标 Edge 内核版本}"
fw=powervr/rogue_36.56.104.183_v1.fw
sha=3974e79f77e0228f6a76d9523bc77a638e679f05e0e97afcb1aa27e7f870c072
modinfo -k "$KREL" -F firmware powervr | grep -Fx "$fw"
if ! echo "$sha  /lib/firmware/$fw" | sha256sum --quiet -c -; then
  tmp=$(mktemp)
  curl -fL "https://raw.githubusercontent.com/armbian/firmware/316863bcae02ba6829e65f479e35cac8ebf4d657/$fw" -o "$tmp"
  echo "$sha  $tmp" | sha256sum -c -
  sudo install -Dm644 "$tmp" "/lib/firmware/updates/$KREL/$fw"
  rm -f "$tmp"
fi
sudo update-initramfs -u -k "$KREL"
```

本机 Armbian 的 [a7a-display.sh](../../../armbian-build-patch/userpatches/extensions/a7a-display.sh) 在制镜阶段检查 `usr/lib/firmware/powervr/` 原始路径并安装早期加载钩子。选用这个扩展时，在制镜前确保原始路径已由固件包提供。

## 2. 编译共享 Mesa

先按[项目入口](../../README.zh-CN.md)准备 Mesa 26.1.7 并应用 [mesa.series](../../integration/edge/mesa.series)。Mesa 已有该 BVNC 的设备信息。新增 [PowerVR 补丁](../patches/mesa/0001-pvr-preserve-drm-plane-offset.patch) 来自 [MiniMyth2](https://github.com/warpme/minimyth2/commit/4d494bb1717b3af68b5c32a96cd1534175b46d05)，本地补充了无 modifier 时偏移归零的初始化。

**为什么这个补丁影响视频颜色**　同一个 DMA-BUF 可以包含 Y、UV 两个平面。Zink 把各平面作为单独图像导入时，UV 往往有非零的 `pPlaneLayouts[0].offset`。补丁让 `pvr_pick_modifier()` 保存偏移，`pvr_BindImageMemory2()` 绑定时加上它，查询 subresource layout 时也返回它。应用仍须给出真实的 stride、offset 和 modifier。这个改动适用于驱动接受的线性布局。

在 ARM64 构建环境准备 Meson 1.4+、Ninja、Python 3.10+、Mako、PyYAML、pycparser、libdrm、Wayland、X11/XCB、GLVND 和 Vulkan 开发依赖。启用 Imagination 需要 Mesa 的着色器编译工具，源码构建时配套安装 LLVM、Clang 和匹配主版本的 LLVMSPIRVLib。Debian 可从 `apt build-dep mesa` 开始，需启用源码仓库。

```bash
# 从 A733 目录执行
set -e
mapfile -t args < integration/edge/mesa.args
meson setup out/build-mesa out/src/mesa-26.1.7 "${args[@]}"
meson compile -C out/build-mesa
DESTDIR="$PWD/out/mesa-root" meson install -C out/build-mesa
find out/mesa-root -name '*powervr*' -o -name libteflon.so -o -name 'zink_dri.so'
```

如需从 x86_64 交叉构建，构建机必须能运行编译着色器所需的工具。可用同一版本的 Mesa 在构建机原生构建 `mesa_clc`、`vtn_bindgen2` 和 `pco_clc`，选择 `-Dinstall-mesa-clc=true -Dinstall-precomp-compiler=true`。将工具加入 `PATH`，再给 ARM64 的 Meson 配置追加 `--cross-file <交叉配置文件> -Dmesa-clc=system -Dprecomp-compiler=system`。这能避免把 ARM64 的 `powervr_compiler` 链到 x86_64 的 `pco_clc`。

将 `out/mesa-root/opt/a733/mesa-26.1.7` 安装到目标系统相同的绝对路径。保留软链接。这个前缀同时提供 [Teflon](../../NPU/docs/README.zh-CN.md)。示例用子 shell 限定图形驱动选择，退出后恢复原环境。

```bash
(
  p=/opt/a733/mesa-26.1.7
  export LD_LIBRARY_PATH="$p/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  export VK_DRIVER_FILES="$p/share/vulkan/icd.d/powervr_mesa_icd.json"
  export __EGL_VENDOR_LIBRARY_FILENAMES="$p/share/glvnd/egl_vendor.d/50_mesa.json"
  export LIBGL_DRIVERS_PATH="$p/lib/dri"
  export PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1
  vulkaninfo --summary
  MESA_LOADER_DRIVER_OVERRIDE=zink eglinfo -B
)
```

## 3. Armbian KDE 的选择

- 本机 [a7a-kde.sh](../../../armbian-build-patch/userpatches/extensions/a7a-kde.sh) 安装 Trixie backports 的 Mesa 包，`a7a-pvr` 固定使用 `/usr/share/vulkan/icd.d/` 下的 ICD。需要上面的平面偏移补丁时，使用自编译前缀或由同一源码生成的发行版包。
- [wayland.sh](../../../armbian-build-patch/userpatches/a7a-kde/wayland.sh) 将 SDDM greeter 设为 QPainter，KWin 的 KMS 设备指向显示控制器。另一个 [90-a7a-compositor.sh](../../../armbian-build-patch/userpatches/a7a-kde/90-a7a-compositor.sh) 会为新建用户设置软件合成。启用桌面 GPU 合成时检查个人目录 `~/.config/plasma-workspace/env/` 中这两个变量，移出对应覆盖文件后重新登录。保留登录界面的独立配置。
- Vulkan 应选择 PowerVR，GLES 应能看到 Zink 和对应的 PowerVR 设备。若出现 llvmpipe、softpipe 或 GC9000，先检查进程实际加载的 ICD、DRI 目录及环境变量。仅 HDMI 点亮无法说明渲染设备选择。
- `GPU/desktop/` 和部分 `GPU/tests/` 脚本按 R9 系统布局编写，含版本或路径检查。Armbian 采用上述部署顺序。
