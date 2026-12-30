# A733 DDR test record

[Part review](rayson.md) · [Reproduction](replay.md) · [中文模板](../experiment-template.md)

Make a copy per run. Mark each result as measured, simulated, inferred, supplier-confirmed or unknown. Use anonymized identifiers for public records.

## Test definition

| Item | Record |
| --- | --- |
| Date, test ID, previous run and test type | |
| Hypothesis, one deliberate change and failure criterion | |
| Board revision, SoC, PMIC, DRAM suffix and die revision | |
| Toolchain, Git revisions, library version and build command | |
| Boot medium, image and configuration hashes, rollback method | |
| Instruments, temperature, sample count and duration | |

## Board and input review

| Check | Design requirement | Observation and evidence |
| --- | --- | --- |
| LPDDR5 compatibility, R10 and CS0 assignments | | |
| VDD1, VDD2H/L, MR13, VDDQ and PMIC mapping | | |
| Rail sequence, RESET_n, CK, WCK, ZQ_A | | |
| CA, DQ, DMI, RDQS, polarity and byte lanes | | |
| Rank, channel, geometry and frequency states | | |
| Header, group, ADC/GPIO, Bootparam validity and cache use | | |
| Entry words, extension and exit buffer | | |

## Observations

| Data | Capture or result |
| --- | --- |
| Voltage requests, measurements and clock rates | |
| Each state, pre-G message, mailbox code, post-G DMEM | |
| Controller mapping, refresh and timing before and after feedback | |
| SWSTAT, DFISTAT, STAT, first failure and timestamp | |
| MR5/6/8, MR14/15 and MR27/57 by channel and rank | |
| Library return, Boot0 override and usable capacity | |
| Persistence after power loss and full serial log | |

## Validation

| Scenario | Conditions, repetitions and result |
| --- | --- |
| Aliasing, boundaries, high addresses and each channel | |
| Data patterns, bandwidth and sustained load | |
| Cold starts, warm resets and temperature range | |
| DFS, self-refresh, suspend and resume | |
| Negative control and rollback retest | |

Record the first failing address, expected and actual values, affected lanes, outstanding risks and the next experiment.
