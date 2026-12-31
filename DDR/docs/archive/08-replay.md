[入口](../zh-CN/README.md) · [社区对照](07-uboot.md) · [新实验记录](experiment-template.md)

# 08 复现、证据文件和排障

## 1. 复现当前结论

在仓库的 `DDR/` 目录执行。第一步只需 Python 标准库。它读取已提交的七组 LP5 参数快照，解析两份候选的 32 个字段，比对顺序、数值和相对 A7A 组 7 的四项差异。仅执行 `check.py` 不会联网。不要使用 `python -O`，回归检查依赖断言。

```sh
cd DDR
python -B docs/tools/check.py
```

### 运行 ARM 实验

测试版本为 Python 3.12.8、Arm GNU Toolchain `arm-none-eabi-gcc` 13.3.1（含 libgcc）、Unicorn 2.1.4、pyelftools 0.33 及 Capstone 5.0.9。可使用已激活的独立 Python 环境。将交叉编译器加入 PATH。

```sh
arm-none-eabi-gcc -print-libgcc-file-name
python -m pip install -r analysis/requirements.txt
python -B docs/tools/fetch.py replay
python -B docs/tools/check.py --replay
```

[获取脚本](../tools/fetch.py) 只向 `.inputs/` 添加[公开清单](../../references/inputs.csv)所列文件。`replay` 仅需一份 V0.601，`history` 包含它和其余 11 个输入，`manual` 仅取 Rayson PDF。文件先按长度和 SHA-256 校验，已有文件不同则报错。离线机器可以按清单路径复制文件，再用 `python -B docs/tools/fetch.py history --check` 检查。上述下载和运行均不接触硬件。

| 命令参数 | 执行范围 | 检查结果 |
| --- | --- | --- |
| 无参数 | 两份候选和矩阵快照 | 1 个交接 CSV |
| `--replay` | 加上 Rayson G 成功与首次回包 `0xff` 的失败路径 | 4 个交接 CSV，检查双通道、消息、供电请求、容量、保存位和失败短路 |
| `--sweep` | 包含 replay，加 40 行基线、变体和失败摘要，以及 96 次 DX/CA 逐位翻转 | 6 个交接 CSV，含掩码检查 |
| `--history` | 重新解析三份 BSP FEX，并在临时目录重建旧静态匹配、ARM 回放和 BSP 选参输出 | 历史 33 个文件按 UTF-8 文本比较，统一 BOM 与行尾差异 |
| `--sweep --history` | 一次跑完以上全部 | 预期最后打印 `OK 6 evidence file(s) matched` |
| `--export 新目录` | 可与 replay 或 sweep 合用，输出当前实验的 CSV 到全新目录，已有目录会拒绝 | 用于留新快照。仍保留固定基线的断言，不会自动更新本目录基线 |

```powershell
python -B docs/tools/fetch.py history
python -B docs/tools/check.py --sweep --history
```

[脚本](../tools/check.py) 用 [trace.py](../../analysis/trace.py) 的 `compile_arm` 将 ELF 与最小桩、libgcc 链到临时地址，运行 Unicorn Thumb 模型。每个实验重新构造参数和模拟器。P0 输入直接来自 FEX，**未把 Rayson 头部实际打入 SD 包**。历史选参实验另外执行 SD 中的选择、加载和取指针子程序。

外部电源、延时和 SMC 被替代。模型提供 PLL 锁定、队列空、SWSTAT、DFISTAT、正常态、MR 完成和 PMU 回包。其他内存初始零，许多写入可直接读回。读写检查只触及映射窗口。不能据此推导真实硬件复位值、信号训练、PMU 内部执行、Rayson 的实际 MRR、真实容量或存储持久化。

### 交接证据怎么读

| 文件 | 行数，不计表头 | 范围 |
| --- | ---: | --- |
| [matrix.csv](../evidence/matrix.csv) | 32 | 词号、十六进制字节偏移、FEX 键名、七组 BSP 与 Rayson。clk 也用十六进制 |
| [reads.csv](../evidence/reads.csv) | 32 | Rayson 成功路径的读取指令位置去重，基础词输入和回写。空读点只表示该路径未见读取 |
| [dmem.csv](../evidence/dmem.csv) | 21 | P0 进入 G 前已经构造的 MR 字节，按社区 ABI 标记。未列全部 DMEM |
| [controller.csv](../evidence/controller.csv) | 16 | Rayson 两通道的公共或 F0 关键寄存器的最后一次 ARM 写和函数偏移 |
| [changes.csv](../evidence/changes.csv) | 40 | 基线、失败、各 MR 低位和若干 TPR 等变体。最后一行同时启用 DFS 和分频表。`G_Pstate_rate` 是消息速率，变化偏移只列首轮 G 的前 16 个差异。最后两列是 P0 公共地址中 C PsLoop 和数据映射各自改变值的数目 |
| [phy-bits.csv](../evidence/phy-bits.csv) | 96 | 对三词各翻转 32 位，给出 C PsLoop 的 `CSR字地址:旧值>新值`。计数为不同 CSR 地址数，不含 PIE 后续覆写 |

扰动是计算机内的差分输入，含不适合真实器件的设置。不要将整行当成建议的上板参数。若新实验改变基准，先给它单独的用例名与预期，不要为通过回归而覆盖旧数据或删除断言。

## 2. 历史输出怎么查

| 要查的内容 | 原始入口 |
| --- | --- |
| 符号、镜像和调用 | [verify.py](../../analysis/verify.py) · [入口证据](../../analysis/bsp_boot0/entry_evidence.txt) · [aw601_match](../../analysis/aw601_match.csv) · [aw601_refs](../../analysis/aw601_refs.csv) · [aw601_branches](../../analysis/aw601_branches.csv) |
| 选组和缓存输入 | [verify_bsp.py](../../analysis/bsp_boot0/verify_bsp.py) · [9 组实验](../../analysis/bsp_boot0/parameter_source.csv) |
| 参数、返回值、扫描、串口 | [12 组实验](../../analysis/cases.csv) · [参数 I/O](../../analysis/params.csv) · [核心入口](../../analysis/core_entries.csv) · [模拟日志](../../analysis/simulated.log) |
| 控制器、PHY、频点 | [83 项 DDRC 对照](../../analysis/bsp_boot0/ddrc_crosswalk.csv) · [按偏移汇总](../../analysis/registers.csv) · [LP5 访问](../../analysis/lp5_mmio.csv) · [PHY 统计](../../analysis/lp5_phy.csv) · [DFS](../../analysis/dfs.csv) |
| 改一个参数或反馈值 | [233 项旧差分](../../analysis/bsp_boot0/parameter_effects.csv) · [DMEM 频点差异](../../analysis/dmem_deltas.csv) · [反馈差分](../../analysis/feedback.csv) |
| 库与社区对照 | [V0.6035 匹配](../../analysis/radxa6035_match.csv) · [版本差异](../../analysis/versions.csv) · [社区写表差异](../../analysis/community_table.csv) |

`lp5_*` 为 A7A 组 2。`lp4_fixed_*` 用组 10 加固定组织，`lp4_scan_*` 用模拟失败和地址别名，`radxa_*` 用 V0.6035。`*_calls.csv` 中 r0～r3 是入口寄存器快照，未使用参数位置可能留有旧值。`*_mmio.csv` 用 `seq` 排序，`simulated_input` 标识桩响应。`last_pstate` 只代表最近的 PHY 频点。大量 CSR 写由 `*_phy.csv` 汇总。

下面是只读排查示例。可用寄存器地址、符号和 `seq` 关联不同 CSV。

```powershell
$analysis = 'analysis'
Import-Csv "$analysis/lp5_mmio.csv" | Where-Object { $_.physical_address -eq '0x0a110510' }
Import-Csv "$analysis/bsp_boot0/ddrc_crosswalk.csv" | Where-Object { $_.match -eq 'unmapped' }
Import-Csv 'docs/evidence/reads.csv' | Where-Object { -not $_.read_sites_function_plus_thumb_offset }
$lib = '.inputs/bsp/u-boot-aw2501/dramlib/sun60iw2p1/spl_libdram/libdram'
arm-none-eabi-nm -S $lib | Select-String 'init_DRAM|mctl_channel_init|phyinit_F_loadDMEM'
arm-none-eabi-objdump -dr -j .text.init_DRAM -j .text.dram_vol_set $lib
```

请使用上方 `check.py` 入口。脚本在临时目录按顺序运行静态匹配、ARM 主机回放和 Boot0 检查，原始 CSV 保持不变。[95 个偏移注释](../../references/observed.csv) 来自各组历史访问和 DFS 命令的并集。回放重新产生访问地址、数据和调用位置。寄存器名称、源码定位和九项反馈位域属于预先标注，无法独立验证 IP 版本或重建整个寄存器表。

## 3. 失败时先定位到哪一层

| 症状 | 第一项检查 | 下一步 |
| --- | --- | --- |
| 文件或哈希断言失败 | 检查输入文件路径、提交版本、两份 FEX 是否都修改过 | 保存差异，用 `matrix.csv` 找第一个不同的词，明确新基线 |
| `ModuleNotFoundError` 或链接器找不到 libgcc | 当前解释器、PYTHONPATH、交叉编译器与 multilib | 在相同 PowerShell 会话重查版本，确保使用 `arm-none-eabi` |
| `UC_ERR_WRITE_UNMAPPED` | 查模型的地址映射和容量自检第二窗口 | 3 GiB 例子需要 `0xa0000000` 的 16 KiB，交接脚本已加。不要直接判作颗粒故障 |
| 轮询卡住 | 最后函数、PC 偏移、MMIO、`simulated_input`、库版本 | 查时钟或握手缺什么，先确认语义再增加模型应答 |
| 板上参数仍旧 | 实际包、组号、Bootparam、入口 buf | 按 [02](../zh-CN/02-boot0.md) 从头到尾比对，先保留原始介质数据 |
| 只有某一频点失败 | 最早失败的 G、消息速率和 F 后的 DMEM | 检查映射、供电、训练输入、对应频点时序 |
| G 成功但容量或压力异常 | 读取 MSTR0、ADDRMAP、实际 Rank 和反馈前后时序 | 排除强制容量和头部覆盖，再定位别名、刷新、温度或运行期问题 |

## 4. 把新的研究继续下去

**缺板时**可在本地继续对照 `0x5b8`、`tpr6`、`tpr10[31]`、`tpr13[5]`，或将 `mctl_com_set_channel_timing_after_phy` 的反馈公式拆成可验证的测试。在另一份用例中做单变量修改，记录版本、输入、分支、输出和可反驳条件。**有板时**先完成 [Rayson 核对表](06-rayson.md)，用 [实验模板](experiment-template.md) 记录真实数据，优先取得每轮 PMU 的输出与控制器反馈前后值。

[全志 V881 物料调试入口](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/category/dram-%E7%89%A9%E6%96%99%E8%B0%83%E8%AF%95) 是早期对照来源。详见 [章节映射与适用边界](../../analysis/bsp_boot0/README.zh-CN.md#v881)。可借用控制器/PHY 分工、训练原理、调试和压力验证流程。V881 的 `para1`、`dram_zq`、`dram_odt_en` 和项目相关的 TPR 定义不能直接搬到 A733。

<a id="training"></a>

## 单独复现训练参数和扩展区实验

在 `DDR/` 下沿用本章的 Python 依赖和 ARM 工具链。使用已下载且校验通过的 `history` 输入时，直接执行第二行。脚本不访问硬件，默认逐项断言并比较下面三份 CSV，与 `check.py` 的六份证据表分开运行。

```sh
python -B docs/tools/fetch.py history
python -B docs/tools/training.py
```

| 证据 | 内容 |
| --- | --- |
| [training-paths.csv](../evidence/training-paths.csv) | 五组 A7A、PRO3 主组、PERF1 和 Rayson 的 LPDDR5 路径。`G_order` 为启动顺序，`written` 表示发生过写访问。单频行的空白表示没有做本次跨表比对 |
| [training-mr14.csv](../evidence/training-mr14.csv) | PRO3 的五组控制位组合，每轮 G 前的八个 MR14/15 消息字节。数据为十六进制，零表示模型中保留的初始字节 |
| [tpr6.csv](../evidence/tpr6.csv) | 社区表中值为 `0x35` 的广播行按[写表循环](11-training.md#overlap)展开，逐一对照 V0.601 六组多频回放。最后两列只为保存函数读取的 72 个地址提供标记和 RAM 字节偏移 |

[脚本](../tools/training.py)在 PRO3 保存函数读 PHY 时注入 `0x81…0xc8`，在 `lp5_sw_mr_rd+0x4a` 模拟 8 个 MR 读数。检查低七位打包和顺序后，将扩展区手动交给新一次初始化并检查目标寄存器和消息。没有持久化步骤。`--export 新目录` 可单独导出三份 CSV。切换库版本必须重查指令位置和消息布局。脚本不重跑另行记录的 PMIC 驱动、发行镜像、LPDDR4 或 MR2 全字节遍历实验。

<a id="handoff"></a>

## 对照 PMU 消息并模拟连续两次启动

在 `DDR/` 下使用上面的 Python 依赖和 ARM 工具链，另需同一工具链中的 `arm-none-eabi-objcopy`。

```sh
python -B docs/tools/fetch.py handoff
python -B docs/tools/handoff.py
```

[输入清单](../../references/inputs.csv)中 12 份新增源码和 4 份已有输入按长度及 SHA-256 核验。首次获取后可以用 `fetch.py handoff --check` 离线核验。运行 [handoff.py](../tools/handoff.py) 本身不联网，不打开块设备。默认逐项比较以下两份已提交的结果。可用 `--export 新目录` 另存。

| 报告 | 复核范围 |
| --- | --- |
| [pmu-compat.csv](../evidence/pmu-compat.csv) | 编译社区消息模板，逐轮对照 V0.601 的 262 字节，列出差异的字节偏移和摘要。解析社区 `pmu_sdata_init` 中的 30 个常量字节，核对九份快照。另用断言检查三个实验掩码如何传入 PMU |
| [bootparam.txt](../evidence/bootparam.txt) | A7A 第 0、2 组各模拟两次启动。校验 72 个 PHY 码、8 个 MR 读数、P0 消息、DFS 命令、模拟写入和回退分支。另检查写入失败、首次 G 失败及 TPR10 的 bit 30、31 |

[对比结论](13-pmu-compat.md)和[缓存机制](14-bootparam.md)说明如何读结果。脚本提取指定版本 U-Boot 的 C 函数并编译到临时测试程序。预选 FEX 组，模拟 MMC、芯片标识与硬件应答。没有执行完整 U-Boot、ARC 训练算法或实板实验。两次启动通过内存中的 2048 字节衔接。
