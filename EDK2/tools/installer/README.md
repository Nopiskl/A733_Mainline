# Installer manifest tools

[Installer architecture](../../docs/installer.md) · [中文](#中文) · [Board configuration](../../CubieA7A.dsc)

[InstallOs](../../Application/InstallOs/InstallOs.c) downloads a catalog and its detached signature. [ManifestVerify()](../../Application/InstallOs/InstallOsVerify.c) verifies the bytes before the application parses the catalog. The catalog contains the hashes used to check each downloaded block and its decoded contents.

## File formats

| Property | Value |
|---|---|
| Signed input | Exact bytes of `manifest.json`, at most 256 KiB |
| Signature | RSA-PSS with SHA-256, MGF1-SHA-256 and a 32-byte salt |
| Public key | RSA-3072, exponent 65537 |
| `manifest.json.sig` | Raw 384-byte signature. The fetch buffer allows 4 KiB, then the verifier checks the modulus length. |
| Key ID in the log | First eight bytes of SHA-256 over the DER SubjectPublicKeyInfo |
| Board filter | `cubie-a7a` in the entry's `boards` array |

## Host tools

- [mkmanifest.py](mkmanifest.py) reads the XZ block index of a multi-block `.img.xz` and records ranges, decoder properties and digests. The image server must honor byte-range requests.
- [sign-manifest.sh](sign-manifest.sh) takes a private key path and a manifest path, writes the detached signature and verifies it before exiting. Editing the JSON afterwards changes the signed bytes.
- [keyhdr.py](keyhdr.py) converts a public PEM file into the C arrays embedded in the firmware.
- [range_decode_test.py](test/range_decode_test.py) checks HTTP range downloads and block decoding on the host. [run_tests.py](test/run_tests.py) exercises the JSON tokenizer.

## Key selection

| Public key | Embedded header | ID | Build selection |
|---|---|---|---|
| [Release](manifest-release-pub.pem) | [InstallOsKeyRelease.h](../../Application/InstallOs/InstallOsKeyRelease.h) | `1bb059cddfde135e` | Included whenever InstallOs is built |
| [Development](manifest-dev-pub.pem) | [InstallOsKeyDev.h](../../Application/InstallOs/InstallOsKeyDev.h) | `be52a04f02164647` | Added by `A733_INSTALLER_DEV_KEY=TRUE`, which also changes the catalog URL |

The default build accepts the release key only. The installer logs the manifest serial without enforcing a persistent minimum, so signature verification alone cannot establish freshness.

## 中文

[安装器](../../docs/installer.md#中文)先校验清单原始字节的签名，再解析镜像列表。清单包含各个 XZ 块的下载范围、解码参数和摘要。板卡标识填写 `cubie-a7a`，服务器需支持 HTTP Range。

`mkmanifest.py` 从多块 `.img.xz` 生成清单，`sign-manifest.sh` 对清单签名并复核，`keyhdr.py` 将公钥转换为固件使用的 C 数组。清单签名以后，修改空格或换行也会改变签名输入。具体长度和算法见上表。

默认构建只信任发布公钥。`A733_INSTALLER_DEV_KEY=TRUE` 会额外信任开发公钥，同时切换清单地址。串口日志中的密钥 ID 可以与上表核对。固件记录清单序号，但没有持久化最低可接受序号，签名有效的旧清单仍可能被接受。
