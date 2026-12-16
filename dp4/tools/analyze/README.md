# Analyze tools

Analysis utilities for rendered outputs and performance.

No ROM images required.

## Tools

- `rt60.py` — broadband/octave-band RT60 estimate from a rendered WAV.
  - Example: `python3 dp4/tools/analyze/rt60.py hall.wav`
- `cpu_bench.py` — host CPU benchmark helper for native/reference renders.
  - Example: `python3 dp4/tools/analyze/cpu_bench.py --samples 100000 --repeat 3 "dp4_native_render (program 1)"`
