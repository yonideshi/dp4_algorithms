# DP/4 internal sampling frequency

Nov 2026.

## Result

The real DP/4 internal sampling frequency measures **~35.72 kHz**. This is a
device-level fact, not an algorithm-specific or Hall-specific finding.

This must be distinguished from the firmware's time-base constant: the OS
converts milliseconds with `f(ms) = (142*ms)>>2 = 35.5` samples/ms. That 35.5
value is firmware arithmetic, **not** the physical clock. A "50 ms" panel label
therefore produces 1775 DSP samples, which take 1775/35700 = 49.72 ms on real
hardware; panel ms labels are nominal by ~0.6%. Firmware-exact emulation keeps
35.5; hardware-facing rate conversion should use 35.7 kHz.

## Measurement

Setup: audio interface at 44.1 kHz, Mix=99, MIDI SysEx raw delay values.

| raw delay | firmware adds | measured at interface |
|---:|---:|---:|
| 50 ms | 1775 DSP samples | 2191 interface samples |
| 150 ms | 5325 DSP samples | 6574 interface samples |
| delta | 3550 DSP samples | 4383 interface samples = 0.099386 s |

`3550 / 0.099386 = 35,719 Hz`. Individual settings give 35,727 Hz and
35,721 Hz; best estimate ~35.72 kHz.

Using the **difference** between the two settings cancels interface buffers,
cables and fixed latency, which is why the delta is the reliable measurement.
