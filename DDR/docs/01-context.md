[返回入口](README.md) · [下一章 Boot0](02-boot0.md)

# 01 工作区、研究沿革和证据来源

## 如何接手

研究重点是 BSP Boot0 和 LPDDR5 物料适配。按下表固定提交，保留原分析使用的目录别名。第三方代码和二进制通过[输入清单](../references/inputs.csv)获取，已发布的回放只依赖公开输入。原始工程目录和构建环境不影响此处的复现。

| 资料 | 用途 |
| --- | --- |
| [分析主报告](../analysis/README.md) | 库版本、控制器与固件边界、12 组回放、社区对比 |
| [BSP 详细报告](../analysis/bsp_boot0/README.md) | 普通 Boot0 实证、缓存和差分、DDRC 对照、V881 文档使用范围 |
| [参考资料](../references/README.zh-CN.md) · [DDR54 对照索引](../references/ddr54.md) | 原厂资料定位、版本、参考限制和公开实验数据 |
| [DDR54 流程图](../work/ddr54-init.html) | 下载后用浏览器打开。DDR4/DDR5 UDIMM 的示意，A733 LPDDR5 调用顺序看 [03](03-init.md) |
| [work](../work) | Rayson 两份 FEX。候选表没有自动进入任一 BSP 目标 |

## 固定版本

这是工作区采集到的快照。后续提到“主线”均指下表的本地提交，不代表最新上游状态。

| 目录 | 仓库和分支 | 提交前缀 | 作用 |
| --- | --- | --- | --- |
| [mainline/u-boot](https://github.com/u-boot/u-boot/tree/af98660d5964864feb70e7a7b5d963725e11c1fd) | [u-boot/u-boot](https://github.com/u-boot/u-boot) `main` | `af98660d5964` | 官方对照，本地 `origin/next` 是 `76e22b74997a` |
| [upstream/u-boot-a733](https://github.com/InfernoEmbedded/u-boot/tree/32a54a0203d7ce45338cd9d76602633a5b3eec5b) | [InfernoEmbedded/u-boot](https://github.com/InfernoEmbedded/u-boot) `upstream-v3-core-bringup` | `32a54a0203d7` | Orange Pi 4 Pro，LPDDR5 SPL 驱动和表 |
| [upstream/u-boot-pmu](https://github.com/InfernoEmbedded/u-boot/tree/57c2d3202c9d476c8f70ed2820b7d8d576b97651) | 同仓库 `upstream-pmu` | `57c2d3202c9d` | ARC EM4 训练固件的独立实现 |
| [upstream/u-boot-lpddr4](https://github.com/InfernoEmbedded/u-boot/tree/f41438a553e2a707dcc14b8e1247917171f75871) | 同仓库 `wip/sun60i-a733-lpddr4` | `f41438a553e2` | Cubie A7Z 的实验分支 |
| [bsp/u-boot-aw2501](https://github.com/radxa-pkg/u-boot-aw2501/tree/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae) | [radxa-pkg/u-boot-aw2501](https://github.com/radxa-pkg/u-boot-aw2501) `main` | `8c9fcff14d80` | 当前研究对象 |
| [radxa/u-boot-dlan17](https://github.com/radxa-pkg/u-boot-dlan17/tree/b0091d2f63b8bc867a639d72862de253458de5ff) | [radxa-pkg/u-boot-dlan17](https://github.com/radxa-pkg/u-boot-dlan17) `main` | `b0091d2f63b8` | SPL 嵌入 `ddr.bin` 的另一条路径 |

AW2501 子模块 `device-a733 6d911d1582dc`、`dramlib 35e84c835b26`、`spl-pub 8f30b7df8531`、`src 4c7078cfdf7f`、`tools 2c5370f4574f`。dlan17 的 `allwinner-dramlib b1c31a940733`、`src 7358ae9f6c72`。原始取材采用浅克隆、稀疏检出及选择性子模块。文件缺失时先核实检出范围。七个关键二进制的完整 SHA-256 在 [inputs.csv](../analysis/inputs.csv)。

## 研究问题与结论

按分析顺序列出问题和证据。早期判断发生变化的地方见下方修正。

| 原问题或工作 | 后续得到的结论 | 接着读 |
| --- | --- | --- |
| 克隆 A733 主线和 Radxa，查 `dram_sun60i_a733_tables.h` | 取得六条代码线，分开对照上游、社区、BSP。表里还含训练消息、布线、PIE 和训练后配置 | [07](07-uboot.md) |
| 对比同源 DDR54 和 V881 文档，跟踪 Boot0 宏分支 | 找到普通 SD 实际调用点和主机库，建立 DWC 对照 | [原始报告](../analysis/bsp_boot0/README.md) |
| “1.2 Radxa 常规打包和实际调用” | 常规目标复制模板并更新，调源码构建目标才涉及公开 `spl-pub` | [02](02-boot0.md) |
| 公开非 FPGA 入口是否完整 | 公开板级同名函数、独立库和预编译镜像要分开定位 | [02](02-boot0.md) |
| 是否配置过，哪里链接到正确的库 | 有 FPGA 板级配置。A527 有可参考集成，A733 公开链接实验有多个阻碍 | [02](02-boot0.md) |
| `buf` 是哪一组，依据属于源码还是逆向 | 头部结构来自源码，完整选组与缓存行为来自普通 SD 指令及模拟 | [02](02-boot0.md) |
| 只看 `init_DRAM`，附短伪代码 | 供电、探测、核心、训练保存、容量、自检 | [03](03-init.md) |
| 是否复用 Synopsys，保留多少函数名 | PHYInit 阶段和命名证据强，DDRC 以行为和寄存器对应为主 | [03](03-init.md) |
| 能否还原，控制器在哪，为什么会做平台改造 | 可以分阶段复现主机流程。精确固件和逐行来源仍未知 | [03](03-init.md) |
| 能否严格解释 `sys_config` 各字段 | 逐词读点、位扰动、DWC 标准字段和交叉证据分层 | [04](04-fex.md) · [05](05-mr-tpr.md) |
| 新颗粒预评估、空表、尽量补全、无注释版 | 最初只填能确认的 9 项。后来按要求补齐 32 项，保留参考值和占位说明。旧草稿未单独归档 | [06](06-rayson.md) |
| 三个 PHY 参数为何共用，MR 和 TPR 如何确认 | 7 组样本的共性、96 位扰动、训练前消息和主机回写已转为可复现实验 | [08](08-replay.md) |

后续讨论按问题整理在 [12](12-discussion.md)。[09](09-power.md) 追到普通与专用 Boot0 的 PMIC 驱动，[10](10-parameters.md) 扩展了多种装料和频点的字段表，[11](11-training.md) 追踪社区固件中的实际算法。三项新证据的复现范围见 [08](08-replay.md#training)。

[13](13-pmu-compat.md) 对应工作记录 017，比较社区消息模板与 V0.601。[14](14-bootparam.md) 对应 018，从首次训练跟到下一次启动。新的[两次启动实验](08-replay.md#handoff)使用内存模拟 SD 写入和读取。

## 对早期措辞的修正

1. “默认”应注明来源。七组配置一致说明 BSP 常用初值，硬件复位值未确定，将 DX/CA 输入清零也未触发库自动补回相同值。
2. “自动生成读写时序”在本库当前 LP5 分支具体表现为 OR 固定编码。不能推断它会为每个频率、每种颗粒自动计算最优值。
3. “训练成功”在本地只表示 ARM 收到模拟成功码。真实硬件、固件训练和断电保存仍缺证据。
4. 复现脚本覆盖静态匹配和回放报告。早期临时链接实验、固件打包和板上验证不在脚本范围内。
