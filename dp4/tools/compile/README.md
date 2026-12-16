# Compile tools

Generate/check native engines from the DP/4 model.

## Tools

- `native.py` — native compiler driver.
  - Typical uses:
    - `python3 dp4/tools/compile/native.py --emit-validation`
    - `python3 dp4/tools/compile/native.py --program 1 --check`
    - `python3 dp4/tools/compile/native.py --emit-registry`
    - `python3 dp4/tools/compile/native.py --emit-presets`
  - ROM/images or generated `dp4/out/` inputs may be required depending on the operation; missing inputs fail with a clear error.
