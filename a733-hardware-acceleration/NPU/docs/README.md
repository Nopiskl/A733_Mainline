# Deploy the A733 NPU and Teflon

**English** · [简体中文](README.zh-CN.md) · [A7A device identification report](reports/README.md)

[Project](../../README.md) · [Shared Mesa build](../../GPU/docs/README.md) · [Cedrus](../../Cedrus/docs/README.md)

The VIP9000Nano-DI appears as GC9000 revision `0x9202`. TensorFlow Lite loads `libteflon.so` through its external delegate interface. Mesa etnaviv submits jobs through DRM. PowerVR handles graphics separately.

## 1. Kernel

Armbian's [sun60iw2-7.3 series](https://github.com/armbian/build/tree/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/patch/kernel/archive/sun60iw2-7.3) includes `0230-soc-sunxi-sram-*`, `0231-drm-etnaviv-*`, `0232-arm64-dts-allwinner-a733-enable-NPU-*`, `0233-drm-etnaviv-*` and `0234-dt-bindings-*`. They cover SRAM selection at `0x08[1]`, the AHB clock, resets, board node and hardware identification.

Follow the [project instructions](../../README.md) to use the [Edge fragment](../config/edge.fragment) and [patch 0240](../patches/linux/0240-drm-etnaviv-a733-vip9000-pdmode.patch). The patch adapts [linux-cubie's etnaviv implementation](https://github.com/tcmichals/linux-cubie/tree/d8b8cc2be8a562b612de25b64ba9b746d7d7e5cc/drivers/gpu/drm/etnaviv) to the Linux 7.3.9 reset, clock and command buffer code.

| Files | Changes |
|---|---|
| `etnaviv_mmu.c` and `etnaviv_iommu_v2.c` | Select PDMODE and MODE1_K for `0x9000/0x9202`. Reserve the low 16 MiB of **device virtual address space**. Map the VIP SRAM window at `0x00400000`. |
| `etnaviv_buffer.c` | Initialize NN cores, remap SRAM and emit the corresponding synchronization commands. |
| `etnaviv_gpu.c` | Reload the page directory on context switches and resume. A threaded IRQ waits for NN writes before signaling fences. Timeouts go to the DRM scheduler for recovery. |

Configure this address window independently from system CMA. Keep Armbian's NPU SRAM selection. [Patch 0239](../../Cedrus/patches/linux/0239-arm64-dts-allwinner-a733-a7a-ve-dec.patch) describes the two Cedrus selectors.

## 2. Mesa and runtime

Use the [shared build](../../GPU/docs/README.md) to install graphics and `libteflon.so` together. The 19 etnaviv patches in [mesa.series](../../integration/edge/mesa.series) come from the [cubie-a5e recipe for A7A](https://github.com/tcmichals/cubie-a5e/tree/cdb648dc4be3482e1e50b9fc6944f93006193454/project-cubie-a5e/board/radxa/cubie_a7a/patches/packages/mesa3d). Apply them in order from `0001` to `0019`. They cover the Allwinner feature database, HW_V83 commands, CPU handling when TP hardware is absent, layout conversions and quantization fixes. Keep `-Dgallium-drivers=zink,etnaviv,softpipe` and `-Dteflon=true`.

Supply a TFLite runtime, a `benchmark_model` build with external delegate support and a quantized model. Set `MODEL` to a local INT8 file and use the delegate's absolute path. Limit Zink overrides to graphics processes.

```bash
set -e
: "${MODEL:?Set MODEL to an INT8 .tflite model}"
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

If all operators run on the CPU, check render node permissions, delegate dependencies and model quantization. The eight NN cores and TP features are separate capabilities. Some layout conversions can run on the CPU. Inspect delegated partitions and operator profiles to identify work performed on the NPU.
