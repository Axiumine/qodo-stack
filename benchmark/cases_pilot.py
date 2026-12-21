"""Pilot set for the very large models (offloaded to RAM/SSD, a few tokens per second): 12 PRs picked from the hard and the
security sets (9 with one planted bug, 3 clean), so that a run takes hours instead of days. Same cases, same answer keys."""

import cases_hard
import cases_sec

NAMES = (
    "toctou-seat-limit", "order-by-injection", "money-cents-float", "cursor-equal-timestamps", "ssrf-webhook-test",
    "dst-day-boundary", "clean-ssrf-guarded-webhook", "clean-sort-whitelist",
    "pickle-restore-backup", "trust-remote-code-unknown-repo", "torch-load-checkpoint", "clean-safe-model-loading",
)
CASES = [c for module in (cases_hard, cases_sec) for c in module.CASES if c["name"] in NAMES]
assert len(CASES) == len(NAMES) == 12, len(CASES)
