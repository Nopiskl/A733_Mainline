[入口](../zh-CN/README.md) · [初始化调用链](../zh-CN/03-init.md) · [下一章 MR 和 TPR](05-mr-tpr.md)

# 04 A733 V0.601 的 32 词输入表

以下顺序对应 [当前无注释表](../../work/RS1G32LO5D2FDB-31BT-no-comments.fex) 和 [注释版](../../work/RS1G32LO5D2FDB-31BT.fex)。`buf` 指向 `ddr_info`，首 128 字节按 32 个小端 u32 解读。中间缺号的 MR 和 TPR 不占额外槽。不要按数字补齐或重排。打包后仍须核验实际头部。

- [完整输入矩阵](../evidence/matrix.csv) 按词对比七组 BSP 与 Rayson。
- [本次读取点](../evidence/reads.csv) 按词列出 `函数+Thumb 偏移`、输入和输出。读取一个字不证明该字每个位都有用途。
- “未读”均限定于当前 ARM 单频成功路径。零占位沿用参考表，不能由此删除字段或推断所有配置都不用。

| 词号 | buf+ | 字段 | 候选输入 | 用途和证据边界 |
| ---: | --- | --- | --- | --- |
| 0 | `00` | `dram_clk` | `1800` | WCK MHz 的当前解释，P0 目标 3600 MT/s。首次试配选择 |
| 1 | `04` | `dram_type` | `9` | 库选择 LPDDR5，8 为 LPDDR4 系列路径。LP5X 兼容性待核 |
| 2 | `08` | `dram_dx_odt` | `0x0e0e0e0e` | SoC 数据接收端接，四个 DBYTE，参考 |
| 3 | `0c` | `dram_dx_dri` | `0x0f0f0f0f` | SoC 数据输出驱动，参考 |
| 4 | `10` | `dram_ca_dri` | `0xec030e0f` | 两个 AC 实例的五组字段，参考 |
| 5 | `14` | `dram_para0` | `0` | 未读，零占位 |
| 6 | `18` | `dram_para1` | `0xa10a` | BG、Bank、行列几何，手册与容量函数对照 |
| 7 | `1c` | `dram_para2` | `1` | 位宽、Rank、容量覆盖及回填，本例每通道 x16、单 Rank |
| 8 | `20` | `dram_mr0` | `0` | 能力信息，FEX 槽未读 |
| 9 | `24` | `dram_mr1` | `0` | 库合入 CK/写延迟相关编码，本例回写 `0x80` |
| 10 | `28` | `dram_mr2` | `0` | 读延迟、nRTP、nWR，本例回写 `0x88` |
| 11 | `2c` | `dram_mr3` | `0x06` | BG、PDDS、WLS、DBI，驱动档继承 |
| 12 | `30` | `dram_mr4` | `0` | 温度与刷新相关信息，FEX 槽未读 |
| 13 | `34` | `dram_mr5` | `0` | 厂商 ID，FEX 槽未读 |
| 14 | `38` | `dram_mr6` | `0` | 修订号，FEX 槽未读 |
| 15 | `3c` | `dram_mr11` | `0x12` | DRAM 端接，参考 |
| 16 | `40` | `dram_mr12` | `0x44` | CA Vref 初值，参考 |
| 17 | `44` | `dram_mr13` | `0` | VRO 正常模式，Dual VDD2 需核对板级供电 |
| 18 | `48` | `dram_mr14` | `0x34` | DQ Vref，本路径同时送入 MR14、MR15，参考 |
| 19 | `4c` | `dram_mr16` | `0` | 初始 FSP0、CBT 等，后续可变 |
| 20 | `50` | `dram_mr17` | `0x06` | SoC ODT 及禁用控制，库还会加工 |
| 21 | `54` | `dram_mr22` | `0` | 读写 Link ECC 关闭 |
| 22 | `58` | `dram_tpr0` | `0x4040` | bit 16 参与电压选择，低位常量继承 |
| 23 | `5c` | `dram_tpr1` | `0` | bit 31 参与训练保存和历史结果处理 |
| 24 | `60` | `dram_tpr2` | `0` | 多频分频表，当前单频未读 |
| 25 | `64` | `dram_tpr3` | `0x3200` | 电压请求、PMIC 通道、DQ 映射，板级条件值 |
| 26 | `68` | `dram_tpr6` | `0x3514` | LP5 取 `0x35` 作为 PHY 初值，电气含义待核 |
| 27 | `6c` | `dram_tpr10` | `0x325f0000` | SequenceCtrl、保存和恢复，模型成功回写 `0x125f0000` |
| 28 | `70` | `dram_tpr11` | `0` | 未读，零占位 |
| 29 | `74` | `dram_tpr12` | `0` | 未读，零占位 |
| 30 | `78` | `dram_tpr13` | `0x61` | 固定几何、单频、双通道。bit 5 含义未定 |
| 31 | `7c` | `dram_tpr14` | `0` | 未读，零占位 |

偏移列为十六进制字节数。`boot_dram_info_t` 的扩展空间不能省。旧 [dram_v1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/arch/dram_v1.h) 和 [dram_v2.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/arch/dram_v2.h) 的 `dram_zq`、`dram_odt_en` 和直接 DRAMTMG 注释属于不同布局。

## 1. 由物料推几何，再与库对照

手册给出两颗 16 Gbit die，各提供独立 x16 通道。BG 模式每颗 4 个 Bank Group，每组 4 Bank。行 16 位，列按 6 位加突发低 4 位得到等效 10 位。结合 `mctl_com_set_controller_address_map` 和 `DRAMC_get_dram_size` 的取位，可解释本例的组织字段。

```text
para1 = (2 << 14) | (2 << 12) | (16 << 4) | (6 + 4) = 0xa10a
物理容量 = 2^2 × 2^2 × 2^16 × 2^10 × 16 bit × 2 通道 = 32 Gibit = 4 GiB
```

BG 和 BA 在本颗粒均为 2 位，仅靠本例容量不能判定两个同宽字段的先后。地址解码应对照寄存器，别仅用容量相等反推布线。

```python
# 还原库的容量计算，参数名已缩写，返回 MiB
def size_mib(para1, para2, tpr13):
    if para2 & (1 << 31):
        return (para2 >> 16) & 0x7fff
    s = ((para1 & 15) + ((para1 >> 4) & 255) +
         ((para1 >> 12) & 3) + ((para1 >> 14) & 3) +
         ((para2 >> 12) & 15))
    subtract = 19 if (para2 & 15) and not (tpr13 & 0x40) else 18
    mib = 1 << (s - subtract)
    if (tpr13 & 0x70000) and (para2 >> 30) != 2:
        mib = mib * 3 // 4
    return mib
```

此伪代码面向合法组织。当前 `S=30`，返回 `2^12=4096`，`para2` 高半字回填成 `0x10000001`。单独改 `para2=0x1001` 时增加一个 Rank 指数字段，本例推算 8 GiB。`para2[31]` 可强制指定容量，不能用于证明真实容量。`tpr13[6]` 和 `[18:16]` 的反例见 [05](05-mr-tpr.md)。

## 2. 三个电气参数究竟作用于哪里

```text
SoC 发 DQ   DX_DRI   ─────→   DRAM 收 DQ   MR11.DQ_ODT / MR14、15 Vref
SoC 收 DQ   DX_ODT   ←─────   DRAM 发 DQ   MR3.PDDS
SoC 发 CA   AC 组    ─────→   DRAM 收 CA   MR11.CA_ODT / MR12 Vref
```

数据线端接用于减小反射，驱动强度影响边沿、过冲与时序裕量。七组非注释 `dram_type=9` 配置来自 [A7A](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex)、[perf1](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/perf1/sys_config.fex)、[pro3](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex)，跨长鑫和海力士等样本、1800/2000/2400 三个 clk 值，DX/CA 三项一致。同一 SoC PHY、同类接口与相近走线使复用同一组初值有工程依据。颗粒负载、Rank、封装、拓扑、供电、板材、走线和温度仍影响可用裕量。训练也不能保证消除过大失配。

`cubie_a7s` 和 `evb1` 当前未注释的相应组为类型 8，未纳入上述七组。A7A 组 10 的类型 8 用 `0x08080808 / 0x0e0e0e0e / 0x88030e0e`。分别将 LP5 的三项输入清零后对应 CSR 也写零。没有证据显示库会把零替换成七组常量，也没有硬件复位值或精确 Ω 换算。

### 逐位实验和寄存器映射

[96 次逐位翻转](../evidence/phy-bits.csv) 的比较范围为 `ddrphy_phyinit_C_initPhyConfigPsLoop` 在 P0 对同一 CSR 的最后一次写。下表偏移以 **16 位 CSR 字** 为单位。三项读取点分别为该函数 `+0x5386`、`+0x4d3c`、`+0x4d68`。

| 输入 | 提取 | 写入位置 | 当前半字值 |
| --- | --- | --- | --- |
| DX ODT | `n=(dx_odt >> (8*i)) & 15` | `DBYTE(i)+0x48/4a/4b` | `n<<8 = 0x0e00` |
| DX DRI | `n=(dx_dri >> (8*i)) & 15` | `DBYTE(i)+0x40/42/44/45` | `n×0x101 = 0x0f0f` |
| CA DRI `[3:0]` | `0xf` | `AC(i)+0x40/41` | `0x0f0f` |
| CA DRI `[11:8]` | `0xe` | `AC(i)+0x42/43` | `0x0e0e` |
| CA DRI `[17:16]` | `3` | `AC(i)+0x330` 和 `0x20331` | `0x33` |
| CA DRI `[27:24]` | `0xc` | `AC(i)+0x48/49` | `0x0c00` |
| CA DRI `[31:28]` | `0xe` | `AC(i)+0x4a/4b` | `0x0e00`，随后 PIE 阶段有清零操作 |

`DBYTE(i)=0x10000+i×0x1000`，i 取 0…3。`AC(i)=0x30000+i×0x1000`，i 取 0、1。观察掩码分别为 `0x0f0f0f0f`、`0x0f0f0f0f`、`0xff030f0f`。两条 DX 的每个字节只取低半字节，CA 是五组字段。此实验不能把五组逐一命名为具体 CA/CK/CS 引脚，也不能把编码 15 解释成 15 Ω 或最大物理驱动。精确对应需匹配版本的 LPDDR PHY CSR 和阻抗校准资料。
