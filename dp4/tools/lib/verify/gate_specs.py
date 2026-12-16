"""Per-program S7 gate specifications.

The generic gate engine (program_gate.py) owns the plumbing shared by all
programs.  This module owns only the differences.  In particular the
hardcoded SysEx block offsets, factory blocks and expansion maps below are
*deliberately independent of dp4/out/programs/*/params.json*: they are the
cross-check, so they must not be derived from the metadata they verify.

Keep each value independent of the generated metadata when adding a program.
"""

from __future__ import annotations

# Independent DP/4+ SysEx algorithm-parameter block layout (sections 4.1/7).
# Shared by Hall Reverb and Large Room Rev, as in the original two gates.
HALL_BLOCK_OFFSETS = {
    "algo": 0, "decay": 1, "lfdecaytime": 2, "hfdamping": 3,
    "hfbandwidth": 4, "diffusion1": 5, "diffusion2": 6,
    "decaydefinition": 7, "detunerate": 8, "detunedepth": 9,
    "predelaytime": 10, "primarysend": 12, "ref1time": 13,
    "ref1send": 15, "ref2time": 16, "ref2send": 18,
    "ref1level": 19, "ref2level": 20, "positionbalance1": 21,
    "positionbalance2": 22, "positionbalance3": 23,
}

EVC_NAMES = [
    "8V Chorus LFO Rate",
    "8V Chorus LFO Width",
    "8V Chorus Stereo Spread",
    "8V Chorus Regen",
    "8V Chorus Left Regen Time",
    "8V Chorus Right Regen Time",
    "8V Chorus Delay Regen",
]

EVC_BLOCK_OFFSETS = {
    "8V Chorus LFO Rate": (1, 1),
    "8V Chorus LFO Width": (2, 1),
    "8V Chorus Stereo Spread": (3, 1),
    "8V Chorus Regen": (9, 1),
    "8V Chorus Left Regen Time": (5, 2),
    "8V Chorus Right Regen Time": (7, 2),
    "8V Chorus Delay Regen": (4, 1),
    "Mix": (33, 1),
    "Volume": (32, 1),
}

EVC_FACTORY = (
    "15004d7f00002d00220000000000000000000000000000000601407f07062b637f49"
)
# V1.15 OS parameter VM expansion of EVC_FACTORY, from the bank-9 scripts.
EVC_EXPECTED_GPRS = {
    "R90": 0x0001FD, "R91": 0x000324, "R92": 0x000217, "R93": 0x000257,
    "R94": 0x0002DB, "R95": 0x0002EE, "R96": 0x000348, "R97": 0x00028C,
    "R8D": 0x004D00, "R71": 0x7FFF00, "R73": 0x000000, "R8A": 0x000000,
    "R46": 0x064400, "R44": 0x84B700, "R89": 0x000000,
}
EVC_ALT_RAW = {
    "8V Chorus LFO Rate": 1,
    "8V Chorus LFO Width": 76,
    "8V Chorus Stereo Spread": 126,
    "8V Chorus Regen": 50,
    "8V Chorus Left Regen Time": 100,
    "8V Chorus Right Regen Time": 100,
    "8V Chorus Delay Regen": 10,
}

DD_NAMES = [
    "Left Input Delay Time",
    "Left Input Delay Time (fine)",
    "Left Input Delay Regen",
    "Left Input Delay Pan",
    "Right Input Delay Time",
    "Right Input Delay Time (fine)",
    "Right Input Delay Regen",
    "Right Input Delay Pan",
    "Dual Delay Cross Regen",
    "Dual Delay Regen Damping",
]

DD_BLOCK_OFFSETS = {
    "Left Input Delay Time": (1, 2),
    "Left Input Delay Time (fine)": (3, 1),
    "Left Input Delay Regen": (4, 1),
    "Left Input Delay Pan": (5, 1),
    "Right Input Delay Time": (6, 2),
    "Right Input Delay Time (fine)": (8, 1),
    "Right Input Delay Regen": (9, 1),
    "Right Input Delay Pan": (10, 1),
    "Dual Delay Cross Regen": (11, 1),
    "Dual Delay Regen Damping": (12, 1),
    "Mix": (33, 1),
    "Volume": (32, 1),
}

DD_FACTORY = (
    "0a0177001b8001f4091b7fc400000000000000000000000006011f7f070b326d7f29"
)
DD_EXPECTED_GPRS = {
    "R00": 0x7FFF00, "R02": 0x340700, "R03": 0xC55900, "R04": 0x7FFF00,
    "R07": 0xE5CACA, "R08": 0x3C7878, "R09": 0xE5CACA, "R0A": 0xC48888,
    "R0B": 0x000000, "R0C": 0x7F0000, "R0D": 0x000000, "R0E": 0x000000,
}
DD_ALT_RAW = {
    "Left Input Delay Time": 100,
    "Left Input Delay Time (fine)": 50,
    "Left Input Delay Regen": 50,
    "Left Input Delay Pan": 100,
    "Right Input Delay Time": 100,
    "Right Input Delay Time (fine)": 50,
    "Right Input Delay Regen": 50,
    "Right Input Delay Pan": 50,
    "Dual Delay Cross Regen": 50,
    "Dual Delay Regen Damping": 50,
}

_BASE = {
    "samples": 288000,
    "source": "imp",
    "dump_compare": False,
    "tolerance_states": ("preset",),
    "tolerance_mode": "global",
    "tolerance_format": "window_ch",
    "tolerance_peak": True,
    "tolerance_summary_suffix": "",
    "sweep_samples": 20000,
    "sweep_sources": ("imp", "dc", "random"),
    "preset_sources": ("imp",),
    "record_sources": ("random",),
    "silent_sources": (),
    "preset_check": "any",
    "preset_names": (),
    "preset_offsets": (),
    "sweep_mode": "global",
    "sweep_peak": False,
    "sweep_show_peak": False,
    "param_selection": "manual",
    "param_range": (0, 0),
    "param_names": None,
    "param_order": False,
    "param_offsets": "none",
    "offset_map": {},
    "factory": "none",
    "factory_preset": "",
    "factory_hex": "",
    "doc_identity": None,
    "raw_source": "block",
    "alt_source": "limits",
    "alt_map": {},
    "write_mode": "dict",
    "same_check": True,
    "register_subset": False,
    "shadowed": {},
    "vm_own_writes": False,
    "expected_gprs": {},
    "allowed_extra": ("R7C", "R7D"),
    "context": (),
    "context_exempt": "",
    "panel_cases": (),
    "panel_cases_note": "",
    "panel_accept": (),
    "param_samples": 20000,
    "param_source": "imp",
    "probe_width": 20,
    "list_note": "",
    "offsets_note": "",
    "expected_gprs_note": "",
    "unknown_note": "",
    "final_note": "PASS",
}


def _spec(**kw):
    d = dict(_BASE)
    d.update(kw)
    return d


SPECS = [
    _spec(
        program=1, slug="hall_reverb", name="Hall Reverb", prefix="hr",
        aliases=("1", "01", "hall", "hr", "01_Hall_Reverb"),
        out_dir="hall_gate",
        wrapper_note="hall_reverb_render byte-identical to dp4_render",
        tolerance_accept="native engine accepted against the interpreter",
        sweep_accept=(
            "native engine within tolerances across every preset and source"
        ),
        final_note="PASS",
        param_count=20,
        param_offsets="norm_map",
        offset_map=HALL_BLOCK_OFFSETS,
        factory="rom",
        factory_preset="Hall Reverb",
        panel_accept=("Decay=2.4", "Predelay Time=120"),
        list_note="--list-params: 20 manual names",
        unknown_note="unknown name rejected; panel-scale --set accepted",
    ),
    _spec(
        program=2, slug="large_room", name="Large Room Rev", prefix="lr",
        aliases=("2", "02", "room", "large room", "02_Large_Room_Rev"),
        out_dir="lr_gate",
        wrapper_note="large_room_render byte-identical to dp4_render",
        tolerance_accept="native engine accepted against the interpreter",
        sweep_accept=(
            "native engine within tolerances across every preset and source"
        ),
        final_note="PASS",
        param_count=20,
        param_order=True,
        param_offsets="norm_map",
        offset_map=HALL_BLOCK_OFFSETS,
        factory="rom",
        factory_preset="Large Room Rev",
        write_mode="seq",
        shadowed={"Ref 1 Level": 0x8E},
        vm_own_writes=True,
        panel_cases=(
            ("Decay", "0.20", 0),
            ("Decay", "150.0", 127),
            ("Predelay Time", "120", 120),
        ),
        panel_cases_note=(
            "panel-scale Decay 0.20/150.0 and Predelay 120 map to raw 0/127/120"
        ),
        panel_accept=("Decay=2.4", "Predelay Time=120"),
        list_note="--list-params: 20 manual names in record order",
        unknown_note="unknown name rejected; panel-scale --set accepted",
    ),
    _spec(
        program=5, slug="large_plate", name="Large Plate", prefix="lp",
        aliases=("5", "05", "plate", "lp", "05_Large_Plate"),
        out_dir="lp_gate",
        wrapper_note="large_plate_render byte-identical to dp4_render",
        tolerance_mode="mono",
        tolerance_format="window_mono",
        sweep_mode="mono",
        tolerance_accept="native engine accepted against the interpreter",
        sweep_accept=(
            "native engine within tolerances across every preset and source"
        ),
        final_note="PASS",
        param_selection="index",
        param_range=(4, 15),
        param_count=12,
        # Metadata no longer carries probe results: take the factory raw
        # value from the independent ROM block and the alternate from the
        # record's min/max limits (the generic gate defaults).
        factory="rom",
        factory_preset="Large Plate Rev",
        same_check=False,
        register_subset=False,
        panel_accept=("Decay=2.4",),
        list_note="--list-params: 12 manual names",
        unknown_note=(
            "unknown name rejected; panel-scale --set Decay=2.4 accepted"
        ),
    ),
    _spec(
        program=10, slug="dual_delay", name="Dual Delay", prefix="dd",
        aliases=("10", "010", "dd", "dual", "10_Dual_Delay"),
        out_dir="dd_gate",
        samples=60000,
        sweep_samples=60000,
        source="dc",
        dump_compare=True,
        tolerance_states=("preset", "record"),
        tolerance_mode="per_channel",
        tolerance_format="state",
        tolerance_summary_suffix=" in both states",
        wrapper_note=(
            "interpreter wrapper byte-identical to dp4_render; dumps agree"
        ),
        tolerance_accept=(
            "native engine accepted against the interpreter in both states"
        ),
        sweep_accept=(
            "native engine within tolerances across every preset and source"
        ),
        final_note=(
            "PASS (other S7 gates remain separate: "
            "make check-lp check-hall check-lr check-chorus)"
        ),
        preset_sources=("imp", "dc"),
        record_sources=("imp", "dc", "random"),
        silent_sources=("imp",),
        preset_check="offsets",
        preset_offsets=("0x00264", "0x1662D", "0x1685E"),
        sweep_mode="per_channel",
        sweep_peak=True,
        sweep_show_peak=True,
        param_selection="category",
        param_count=10,
        param_names=DD_NAMES,
        param_offsets="dict",
        offset_map=DD_BLOCK_OFFSETS,
        factory="hex",
        factory_hex=DD_FACTORY,
        doc_identity=(10, "dual_delay"),
        raw_source="hex",
        alt_source="map",
        alt_map=DD_ALT_RAW,
        expected_gprs=DD_EXPECTED_GPRS,
        param_samples=60000,
        param_source="dc",
        probe_width=30,
        list_note="--list-params: exactly 10 manual names",
        offsets_note=(
            "block offsets: 10 algorithm params + Mix/Volume "
            "matched independently"
        ),
        expected_gprs_note="factory block: 12 explicit GPR expectations matched",
        unknown_note="unknown name rejected",
    ),
    _spec(
        program=21, slug="eight_voice_chorus", name="8 Voice Chorus",
        prefix="evc",
        aliases=(
            "21", "021", "chorus", "8 voice chorus", "8v chorus", "evc",
            "21_8_Voice_Chorus",
        ),
        out_dir="evc_gate",
        dump_compare=True,
        tolerance_states=("preset", "record"),
        tolerance_format="state_ch",
        wrapper_note=(
            "interpreter wrapper byte-identical to dp4_render; both dumps agree"
        ),
        tolerance_accept=(
            "native engine accepted against the interpreter in both states"
        ),
        sweep_accept=(
            "native engine within tolerances across every preset and source"
        ),
        final_note=(
            "PASS (other S7 gates remain separate: "
            "make check-lp check-hall check-lr)"
        ),
        record_sources=("imp", "dc", "random"),
        preset_check="offsets",
        preset_offsets=("0x00594", "0x166C6", "0x16792"),
        sweep_peak=True,
        sweep_show_peak=True,
        param_selection="index",
        param_range=(4, 10),
        param_count=7,
        param_names=EVC_NAMES,
        param_order=True,
        param_offsets="dict",
        offset_map=EVC_BLOCK_OFFSETS,
        factory="hex",
        factory_hex=EVC_FACTORY,
        doc_identity=(21, "eight_voice_chorus"),
        raw_source="hex",
        alt_source="map",
        alt_map=EVC_ALT_RAW,
        expected_gprs=EVC_EXPECTED_GPRS,
        context=("--set", "8V Chorus Delay Regen=raw:50"),
        context_exempt="8V Chorus Delay Regen",
        panel_accept=("8V Chorus LFO Rate=25",),
        param_samples=100000,
        probe_width=28,
        list_note="--list-params: exactly 7 manual names",
        offsets_note=(
            "block offsets: 7 algorithm params + Mix/Volume "
            "matched independently"
        ),
        expected_gprs_note=(
            "factory block: 15 explicit GPR expectations matched"
        ),
        unknown_note="unknown name rejected; panel-scale --set accepted",
    ),
]

BY_SLUG = {s["slug"]: s for s in SPECS}
