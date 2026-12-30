# 全志 A733 DDR 初始化与物料适配

[English](README.md) · **简体中文** · [技术文档目录](docs/README.md) · [参考资料索引](references/README.zh-CN.md)

从 **AW2501 普通 Boot0 的 `init_DRAM(0, buf)`** 出发，追踪打包选参、控制器初始化、PHY 训练请求、反馈回填和容量检查。当前物料是 **Rayson RS1G32LO5D2FDB-31BT**，离线回放使用 **libdram V0.601**。

**进度到 ARM 离线回放。** 当前候选使用双通道、各 x16、每通道单 Rank，单频目标 3600 MT/s。模型提供硬件就绪和 PMU 应答，返回 4096 MiB。上电前需核实具体颗粒、R10、供电网络和时序、ZQ 及线序。尚未进行实板验证，没有可烧录镜像。

| 接手任务 | 从这里开始 |
| --- | --- |
| 核实真正执行的代码与参数组 | [研究沿革](docs/01-context.md) · [Boot0、选参与缓存](docs/02-boot0.md) · [详细 BSP 报告](analysis/bsp_boot0/README.md) |
| 分析控制器、PHY、训练后反馈 | [初始化伪代码与 IP 对照](docs/03-init.md) · [原始分析](analysis/README.md) · [83 个偏移](analysis/bsp_boot0/ddrc_crosswalk.csv) |
| 查 32 个参数、MR 和 TPR | [字段总表](docs/04-fex.md) · [MR / TPR](docs/05-mr-tpr.md) · [七组对照](docs/evidence/matrix.csv) |
| 查 PRO3、A7A 供电与版本差异 | [电压请求、PMIC 设定和实际供电](docs/09-power.md) · [R6 与 R9 取样](docs/09-power.md#evidence) |
| 判断改表是否生效、哪些量会校准 | [32 项读写与覆盖](docs/10-parameters.md) · [社区 PMU 训练](docs/11-training.md) · [讨论问答](docs/12-discussion.md) |
| 复核 TPR6 和训练结果复用 | [复现方法](docs/08-replay.md#training) · [156 个地址](docs/evidence/tpr6.csv) · [MR14/15 消息](docs/evidence/training-mr14.csv) |
| 比较 PMU 接口与跨启动训练结果 | [262 字节消息](docs/13-pmu-compat.md) · [Boot0 与 U-Boot 写回](docs/14-bootparam.md) · [两次启动回放](docs/08-replay.md#handoff) |
| 继续适配新颗粒 | [Rayson 评审](docs/06-rayson.md) · [带注释 FEX](work/RS1G32LO5D2FDB-31BT.fex) · [纯数值 FEX](work/RS1G32LO5D2FDB-31BT-no-comments.fex) |
| 对比社区实现和其他库版本 | [U-Boot 主线及社区分支](docs/07-uboot.md) · [版本清单](references/sources.csv) |
| 重跑实验或记录新结果 | [复现与排障](docs/08-replay.md) · [输入清单](references/inputs.csv) · [实验模板](docs/experiment-template.md) |

## 快速核对

从仓库根目录执行以下命令。第一步仅需 Python 3.12 标准库和已提交的文件。

```sh
cd DDR
python -B docs/tools/check.py
```

默认检查会解析两份 FEX，并对照七组参数快照。要从原始板级配置重新提取参数并比对全部 33 份历史报告和 6 份证据表，请按[复现说明](docs/08-replay.md)运行 `--sweep --history`。

本仓库已有的 [ddr.bin](../u-boot/awbin/a733/ddr.bin) 与 V0.6036 参考样本相同。移植时需重新确认该版本的行为。本目录独立于现有 U-Boot 构建，不会自动替换其固件或板级配置。
