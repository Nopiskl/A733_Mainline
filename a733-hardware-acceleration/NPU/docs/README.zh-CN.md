# A733 NPU 与 Teflon 部署

[English](README.md) · **简体中文** · [A7A 设备识别记录](reports/README.zh-CN.md)

[返回项目入口](../../README.zh-CN.md) · [共享 Mesa](../../GPU/docs/README.zh-CN.md) · [Cedrus](../../Cedrus/docs/README.zh-CN.md)

VIP9000Nano-DI 对应 GC9000 revision `0x9202`。应用使用 TensorFlow Lite 的外部 delegate 接口加载 `libteflon.so`，由 Mesa etnaviv 经 DRM 提交任务。图形渲染使用另一个设备 PowerVR。

## 1. 内核

Armbian [sun60iw2-7.3](https://github.com/armbian/build/tree/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/patch/kernel/archive/sun60iw2-7.3) 已包含 `0230-soc-sunxi-sram-*`、`0231-drm-etnaviv-*`、`0232-arm64-dts-allwinner-a733-enable-NPU-*`、`0233-drm-etnaviv-*` 和 `0234-dt-bindings-*`。这些文件负责 `0x08[1]` 的 SRAM 选择、AHB 时钟、复位、板级节点及硬件标识。

按[公共步骤](../../README.zh-CN.md)使用 [Edge 配置](../config/edge.fragment) 和 [0240](../patches/linux/0240-drm-etnaviv-a733-vip9000-pdmode.patch)。补丁取自 [linux-cubie 的 etnaviv 实现](https://github.com/tcmichals/linux-cubie/tree/d8b8cc2be8a562b612de25b64ba9b746d7d7e5cc/drivers/gpu/drm/etnaviv)，适配 7.3.9 的复位、时钟和命令缓冲区代码。

| 位置 | 增量 |
|---|---|
| `etnaviv_mmu.c`、`etnaviv_iommu_v2.c` | 为 `0x9000/0x9202` 选择 PDMODE 和 MODE1_K。预留低 16 MiB **设备虚拟地址**，VIP SRAM 窗口位于 `0x00400000` |
| `etnaviv_buffer.c` | 初始化 NN 核，设置 SRAM 重映射，使用对应的同步命令 |
| `etnaviv_gpu.c` | 切换上下文及恢复供电时重装页目录。线程化 IRQ 等待 NN 写回后再完成 fence，超时交给 DRM 调度器恢复 |

这里的地址窗口与系统 CMA 大小分开配置。保留 Armbian 的 NPU SRAM 选择逻辑，Cedrus 的两个选择字段由 [0239](../../Cedrus/patches/linux/0239-arm64-dts-allwinner-a733-a7a-ve-dec.patch) 描述。

## 2. Mesa 与运行时

使用 [共享 Mesa 构建](../../GPU/docs/README.zh-CN.md) 一次安装图形驱动和 `libteflon.so`。[mesa.series](../../integration/edge/mesa.series) 中的 19 个 etnaviv 补丁来自 [cubie-a5e 的 A7A 配方](https://github.com/tcmichals/cubie-a5e/tree/cdb648dc4be3482e1e50b9fc6944f93006193454/project-cubie-a5e/board/radxa/cubie_a7a/patches/packages/mesa3d)，按 `0001–0019` 应用。包括 Allwinner 特征表、HW_V83 指令、无 TP 硬件时的 CPU 处理、布局转换和量化修正。保留 `-Dgallium-drivers=zink,etnaviv,softpipe` 与 `-Dteflon=true`。

TFLite 运行时、`benchmark_model` 和量化模型单独提供。选用带 external delegate 支持的构建。在目标环境指定本地 INT8 模型，使用 delegate 的绝对路径。图形程序的 Zink 强制选项只作用于对应进程。

```bash
set -e
: "${MODEL:?指定 INT8 tflite 模型文件}"
delegate=/opt/a733/mesa-26.1.7/lib/libteflon.so
test -r "$delegate"
for node in /sys/class/drm/renderD*; do
  [ -e "$node/device" ] || continue
  printf '%s  ' "${node##*/}"
  readlink -f "$node/device/driver"
done
benchmark_model --graph="$MODEL" --use_xnnpack=false --enable_op_profiling=true \
  --external_delegate_path="$delegate"
```

若仅出现 CPU 算子，先检查 etnaviv 渲染节点权限、delegate 的依赖和模型量化类型。A733 的 8 个 NN 核与 TP 能力分开描述。部分布局转换可以留在 CPU。查看运行时的委托分区和算子统计，再判断模型中哪些算子走 NPU。
