"""All investigation rules, in evaluation order. Each module exposes a RULES tuple."""

from app.investigations.rules import coverage, cpu, disk, memory, network
from app.investigations.rules.common import RuleSpec

ALL_RULES: tuple[RuleSpec, ...] = (*coverage.RULES, *cpu.RULES, *memory.RULES, *disk.RULES, *network.RULES)
