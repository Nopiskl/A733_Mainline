# Network installer

[Architecture](README.md) · [中文](#中文) · [Manifest tools](../tools/installer/README.md)

The firmware menu launches [InstallOs](../Application/InstallOs/InstallOs.c) as an EFI application. It uses UEFI network and block-device protocols, so it can install a disk image before Linux starts. The menu entry, the list of compatible images and the list of writable drives are controlled by three different checks.

## From menu to image selection

| Check | Implementation | Consequence |
|---|---|---|
| Is the application in the firmware? | [CubieA7A.fdf](../CubieA7A.fdf) includes `InstallOs` and `ByaiMenu` when `A733_INSTALLER=TRUE`, the default in [CubieA7A.dsc](../CubieA7A.dsc). | The firmware can show the installer even when the network is disconnected. |
| Is the catalog valid for this board? | [ManifestVerify()](../Application/InstallOs/InstallOsVerify.c) verifies the exact downloaded bytes before [JSON parsing](../Application/InstallOs/ByaiJson.c). `InstallOsRun()` requires schema 1 and an `os` array. `ForThisBoard()` checks each entry's `boards` array for `cubie-a7a`. | An OS can be absent from the menu even when the catalog was signed correctly. |
| Can the image be written here? | [TargetScan()](../Application/InstallOs/InstallOsTarget.c) checks whole USB, SD and NVMe devices for usable media, capacity, write access, 512-byte sectors and alignment. | A drive can appear as a boot option and still be ineligible as an install destination. |

[InstallOsNet.c](../Application/InstallOs/InstallOsNet.c) brings up IPv4 using DHCP or a manual configuration. The application fetches `manifest.json` and its detached `.sig` over HTTP. The default build embeds the release public key. `A733_INSTALLER_DEV_KEY=TRUE` adds a development key and selects the development URL. The manifest's `serial` is logged. The application has no persistent minimum serial, so a previously signed catalog can still pass verification.

## Block verification and disk writes

```text
InstallOsRun()
  ├─ ManifestVerify() → ByaiJsonParse() → ForThisBoard()
  └─ TargetScan() → user confirmation → InstallOne()
       ├─ TargetBegin()
       ├─ ImageInstall() → TargetWrite() → TargetFlush() → TargetRead()
       ├─ TargetCommit()
       └─ TargetEnd()
```

1. **Choose the disk.** The installer excludes the device it was loaded from and, by default, media carrying Allwinner boot0. The shell's `--override` only relaxes the boot0 check. The [onboard SD driver](../Drivers/SunxiMmcDxe/SunxiMmcDxe.c) reports read-only Block I/O. The [settings protocol](board.md#where-uefi-settings-live) cannot write an OS image.
2. **Start the write.** After erase confirmation, `TargetBegin()` opens the device exclusively and invalidates the old MBR partition information. The original disk contents are already at risk at this point. Deferring the new partition table does not make a failed installation reversible.
3. **Verify each block.** [ImageInstall()](../Application/InstallOs/InstallOsImage.c) checks for contiguous image coverage. For a data block, the server must honor HTTP Range with status 206 and the requested length. The installer checks the compressed SHA-256, calls [`XzDecodeLzma2Block()`](../Library/XzDecodeLib/) and checks the decoded SHA-256 before writing. It constructs zero blocks locally and checks their digest too.
4. **Verify the media.** The writer holds back the final contents of sector 0. After flushing, the installer reads each block back. For sector 0 it first checks the temporary on-disk contents and substitutes the original image bytes in memory for the block digest. For an allowed disk with boot0, the image must have zeros in the protected gap before its first partition. The writer skips the gap and checks its hash separately.
5. **Commit the MBR.** Only after readback succeeds does `TargetCommit()` write, flush and reread the final sector 0. An image with the designated disk-ID marker receives a new disk ID here. This ordering reduces the chance that firmware tries to boot a partial installation.

## Install log

[InstallOsLog.c](../Application/InstallOs/InstallOsLog.c) sends JSON lines prefixed with `BYAI-LOG ` to the serial port and retains a RAM copy. `TargetSaveLog()` attempts to save `\EFI\byai\install-<sid>.jsonl` on the target's first FAT volume. The serial output is useful even when no FAT volume survives.

| Event | What to check |
|---|---|
| `MANIFEST_VERIFY` | Signature, configured public key and catalog schema |
| `TARGET_PROBE` | Target eligibility and exclusive access |
| `BLOCK_FETCH` | Block layout and HTTP range requests |
| `BLOCK_VERIFY` | Compressed and decoded data digests |
| `READBACK` | Data read after the drive was flushed |
| `MBR_COMMIT` | Preserved firmware gap and final sector 0 |

## 中文

[InstallOs](../Application/InstallOs/InstallOs.c) 是固件菜单启动的 EFI 应用，使用 UEFI 的网络和块设备协议，Linux 启动之前就能运行。排查安装器时，可以分别看入口、镜像列表和目标盘。

### 从菜单到镜像选择

- **入口是否存在**　[DSC](../CubieA7A.dsc) 默认启用 `A733_INSTALLER`，[FDF](../CubieA7A.fdf) 据此把 `InstallOs` 和 `ByaiMenu` 一起放进固件。即使没连上网络，也可以看到入口。
- **镜像是否适用于 A7A**　[网络模块](../Application/InstallOs/InstallOsNet.c)通过 DHCP 或手动配置建立 IPv4 连接，再通过 HTTP 获取 `manifest.json` 和 `.sig`。[ManifestVerify()](../Application/InstallOs/InstallOsVerify.c) 对下载的原始字节验签，成功后才解析 JSON。清单必须使用版本 1，`os` 数组中每个镜像的 `boards` 列表还要包含 `cubie-a7a`，才会出现在本板的列表里。
- **目标盘是否可写**　[TargetScan()](../Application/InstallOs/InstallOsTarget.c) 检查 USB、SD、NVMe 整盘的容量、写权限、512 字节扇区和传输对齐要求。可以从某块盘启动，并不意味着能往这块盘安装系统。

固件默认内置发布公钥。开启 `A733_INSTALLER_DEV_KEY` 会额外信任开发公钥，并使用开发服务器地址。清单中的 `serial` 会写入日志，当前代码没有持久保存已接受的最高序号，因此有效签名的旧清单仍可能通过校验。

### 为什么最后才写分区表

1. **选择磁盘**　安装器排除加载自身的设备，默认还排除带有 Allwinner boot0 的介质。Shell 的 `--override` 只放宽后一个条件。[板载 SD 驱动](../Drivers/SunxiMmcDxe/SunxiMmcDxe.c)对普通 Block I/O 只读，[UEFI 变量写入接口](board.md#中文)只覆盖专用窗口，不能借此写入系统镜像。
2. **开始安装**　用户确认擦除后，`TargetBegin()` 独占目标盘，使旧 MBR 的分区信息失效。从这一步起，原数据就可能丢失。延迟提交新分区表无法在安装失败时恢复旧系统。
3. **分块校验**　[ImageInstall()](../Application/InstallOs/InstallOsImage.c) 检查镜像各块能否连续覆盖整个镜像。普通块通过 HTTP Range 下载，要求服务器返回 206 和正确的长度。先检查压缩数据的 SHA-256，再调用 `XzDecodeLzma2Block()` 解码，校验解码结果后才能写盘。全零块由本地生成，同样需要校验。
4. **写完再读回**　写入阶段保留第 0 扇区的最终内容。刷新设备后逐块回读，对于第 0 扇区，先核对磁盘上的临时内容，再在内存里还原镜像字节以计算摘要。如果目标盘允许保留 boot0，镜像对应的分区前空隙必须为零。写入时跳过这片区域，前后单独核对其摘要。
5. **提交 MBR**　全部回读通过后，`TargetCommit()` 才写入、刷新并回读最终的第 0 扇区。如果镜像带有指定的磁盘 ID 标记，此时还会分配新的 ID。这样可以减少固件误启动残缺系统的机会。

### 日志怎么看

[日志模块](../Application/InstallOs/InstallOsLog.c)向串口输出以 `BYAI-LOG ` 开头的 JSON 行，并在内存中留存副本。`TargetSaveLog()` 尝试将其保存到目标盘第一个 FAT 卷的 `\EFI\byai\install-<sid>.jsonl`。若磁盘上还没有可用的 FAT 卷，可以看串口。`MANIFEST_VERIFY` 对应清单验证，`TARGET_PROBE` 对应目标盘检查，`BLOCK_FETCH` 对应块布局和下载，`BLOCK_VERIFY` 对应分块校验，`READBACK` 和 `MBR_COMMIT` 分别对应写后回读和最终提交。
