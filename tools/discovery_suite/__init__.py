"""Modular discovery suite for BMW E90/E91 KOMBI (SW 89.45.80) over Arduino Uno + KS0411."""

from .kombi_bench_core import (
    BLOCKED_KWP_SIDS,
    KNOWN_CC_NAMES,
    VERIFIED_BASELINE_CC_IDS,
    KombiBenchClient,
    decode_can_frame,
    mask_vin,
)
from .tagging_and_output import SuiteRunRecorder, prompt_observation, summarize_results_table

__all__ = [
    "BLOCKED_KWP_SIDS",
    "KNOWN_CC_NAMES",
    "VERIFIED_BASELINE_CC_IDS",
    "KombiBenchClient",
    "SuiteRunRecorder",
    "decode_can_frame",
    "mask_vin",
    "prompt_observation",
    "summarize_results_table",
]
