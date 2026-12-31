# A733 LPDDR5 initialization

[DDR home](../README.md) · [简体中文](zh-CN/README.md) · [Short overview](en/README.md) · [Sources and input hashes](../references/README.md)

Radxa patches board parameters into a Boot0 image that already contains DDR initialization code. At startup Boot0 decides which parameters to use and calls `init_DRAM`. By the time DRAM works, several of those parameters have changed. Another 80 bytes may have appeared after the table. BSP U-Boot can write the whole block to the card and change the input to the next boot.

## From the boot image to the controller

**[01 Finding libdram in an A733 Boot0 image](01-context.md)**

A call that looks recursive in the standalone object jumps to `0x10a2c` in the SD image. Start with those four bytes and use relocations, branch targets and emulation to establish which function runs.

**[02 How Radxa Boot0 reaches libdram](02-boot0.md)**

The public tree contains a function that always returns zero. How does the A7A boot? Follow the packaging rule to the file it copies, then see why the serial log can say group 2 while the library receives group 1.

**[03 What happens inside init_DRAM?](03-init.md)**

Follow A7A group 2 to see why the controller gets a timing count of 19 and the caller gets 8192 MiB. Compare a failed training round with a failed memory check. Both return zero at different points in the sequence.

## From FEX to the training firmware

**[04 All 32 LPDDR5 parameters in sys_config.fex](04-fex.md)**

For each PRO3 word, compare the original value, observed reads, effective bits, overrides and where any results end up.

**[05 Which MR and TPR edits reach the PHY?](05-mr-tpr.md)**

Some edits change the message. Others change only the starting values or get overwritten before the firmware runs. MR14, TPR10 and frequency selection each have their own conditions.

**[06 How community U-Boot uses static tables](06-community.md)**

Expand one `0x35` entry into 36 PHY writes. Then follow ARM as it loads the ARC program and the 262-byte training message.

## From one training run to the next boot

**[07 Saving and reusing training results through U-Boot](07-training.md)**

The 32 parameters are followed by 72 PHY codes and eight MR readbacks. Follow those 80 bytes across two boots to see why the PMU still runs on a cache hit.

**[08 Can community and vendor PMUs produce the same results?](08-pmu.md)**

Matching messages establish what goes in. CA window searches, WCK alignment and controller feedback show how far the comparison extends into the algorithms and outputs.

**[09 From TPR0 and TPR3 to the PRO3 and A7A power rails](09-power.md)**

The schematic labels ELDO1 at 900 mV. The code requests 1080 mV. Its register setting represents 1075 mV. Following the driver and the wiring explains each difference.

[Profile matrix](evidence/matrix.csv) · [Controller analysis](../analysis/README.md) · [Boot0 analysis](../analysis/bsp_boot0/README.md) · [Archived studies and experiments](archive/README.md)
