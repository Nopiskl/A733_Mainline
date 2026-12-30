# Reproducing the A733 DDR evidence

[Engineering guide](README.md) · [中文复现与排障](../08-replay.md) · [Input manifest](../../../references/inputs.csv) · [Test record](experiment-template.md)

Run these commands from the repository root. The tracked data and Python standard library suffice for the first check. No SDK, board connection, submodule checkout or commercial register database is required.

```sh
cd DDR
python -B docs/tools/check.py
```

This parses both candidate FEX files and checks 32 words, key order, equality and the four differences from the saved A7A group 7. Use normal Python with assertions enabled. The default run uses the seven archived LPDDR5 columns. Full history reconstructs those columns from the pinned board files.

## Run the ARM model

The verified environment used Python 3.12.8 on Windows, Arm GNU Toolchain `arm-none-eabi-gcc` 13.3.1 with libgcc and the [pinned Python dependencies](../../../analysis/requirements.txt). Use an isolated Python environment and put the cross compiler on PATH.

```sh
arm-none-eabi-gcc -print-libgcc-file-name
python -m pip install -r analysis/requirements.txt
python -B docs/tools/fetch.py replay
python -B docs/tools/check.py --replay
```

[fetch.py](../../tools/fetch.py) downloads the V0.601 object, verifies its length and SHA-256 before saving it and refuses to overwrite mismatches. [check.py](../../tools/check.py) runs offline. It links the ARM object to stubs in a temporary directory and uses Unicorn for Thumb execution. The model provides PLL lock, queue and DFI readiness, MR completion, PMU replies and mapped memory. Delay, external voltage and SMC calls are stubbed. It executes neither real ARC training nor board I/O.

Expect one core initialization, one G at P0, zero DFS entries and a return of 4096 MiB. A synthetic first reply of `0xff` returns zero before DFI and training-result save. The [calls and MMIO in the archive](../../../analysis/README.md) describe other baselines, especially A7A group 2 at 8192 MiB with four G calls and 75 DFS commands. Do not mix these with the Rayson data.

## Full regression

```sh
python -B docs/tools/fetch.py history
python -B docs/tools/check.py --sweep --history
```

The history group includes the replay input. The optional `python -B docs/tools/fetch.py manual` obtains the [Rayson manual](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf). For offline use, copy the manifest paths into `DDR/.inputs/` and verify them with `python -B docs/tools/fetch.py history --check`.

| Mode | What is compared |
| --- | --- |
| Default | [32 matrix rows](../../evidence/matrix.csv) |
| `--replay` | Also [32 reads and write-backs](../../evidence/reads.csv), [21 message entries](../../evidence/dmem.csv) and [16 controller writes](../../evidence/controller.csv) |
| `--sweep` | Also [40 case summaries](../../evidence/changes.csv) and [96 bit flips](../../evidence/phy-bits.csv) |
| `--history` | Reads the pinned FEX inputs and reconstructs 33 historical outputs in a temporary tree, comparing UTF-8 text with BOM and line endings normalized |
| `--export PATH` | Creates a new directory with the selected evidence tables. Existing directories are refused. Baseline assertions still apply. |

The combined run ends with `OK 33 historical outputs reproduced in temporary directory` and `OK 6 evidence file(s) matched`. The [register annotations](../../../references/observed.csv) cover 95 offsets across multiple traces and DFS. Their names and reference locations are fixed inputs. Addresses, values, call sites and access counts come from executing the ARM code. Field names in the [feedback tests](../../../analysis/feedback.csv) remain candidate interpretations.

## Investigate a mismatch

1. Check input hashes and toolchain versions first. Preserve the old files when reviewing a changed upstream input. A different compiler can change link addresses captured in the history.
2. For an unmapped access or timeout, inspect the last PC, current function, requested address and `simulated_input`. Verify the model before drawing conclusions about hardware.
3. For a board-only failure, compare actual Boot0, selected group, cached data and entry buffer. Pinpoint the first failing training state. Archive the pre-G and post-G DMEM for that state.
4. When training completes but memory tests fail, check address mapping, rank count, any capacity override, feedback adjustments, refresh mode and temperature. Record the first failing address and expected and observed values.

<a id="training"></a>

## Reproduce the training data checks

Use the same dependencies and ARM compiler. From `DDR/`, skip the first line if the pinned history inputs have already been fetched.

```sh
python -B docs/tools/fetch.py history
python -B docs/tools/training.py
```

This separate check compares [eight LPDDR5 paths](../../evidence/training-paths.csv), [five PRO3 MR14 source combinations](../../evidence/training-mr14.csv) and [156 PHY addresses](../../evidence/tpr6.csv). The last two columns of the address table show a synthetic tag and its buffer position for each of the 72 reads. The script injects PHY tags `0x81…0xc8` and simulates eight MR reads at `lp5_sw_mr_rd+0x4a`, then supplies the saved bytes to another invocation. The offset is specific to the pinned V0.601 binary. Use `--export NEW_DIRECTORY` to generate a separate copy.

[Power and training](power-and-training.md) explains the boundaries. No ARC code or real hardware runs here. Release extraction, PMIC driver behavior, LPDDR4 cases and exhaustive MR2 sweeps were separate experiments. This command leaves the six evidence files checked by `check.py` untouched.

<a id="handoff"></a>

## Compare PMU inputs and replay two SD starts

Use the Python dependencies above and the ARM toolchain including `arm-none-eabi-objcopy`. Run from `DDR/`.

```sh
python -B docs/tools/fetch.py handoff
python -B docs/tools/handoff.py
```

The fetcher verifies 12 additional source files and four existing inputs. Append `--check` to the fetch command to check files offline. [handoff.py](../../tools/handoff.py) uses local inputs only. It checks [nine message snapshots](../../evidence/pmu-compat.csv) and a [two-start report for each of two A7A groups](../../evidence/bootparam.txt). Use `--export NEW_DIRECTORY` to save separate results.

The script compiles the community message initializer, parses 30 constant bytes, and checks three alternative stage masks. It runs selected ARM routines and compiles a test program from pinned Radxa C functions with a simulated MMC write. It passes the resulting 2 KiB to the next Boot0 load and tests negative cases including failed writes and invalid caches. It never accesses physical storage devices or runs ARC code. See [interpretation and limitations](pmu-and-bootparam.md).
