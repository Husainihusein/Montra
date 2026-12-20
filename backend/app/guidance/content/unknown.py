"""Guidance for unknown network findings.

This guide covers only the unknown status for now. A finding with any other status falls back
to its lesson's guidance, as before, until the network content is written (content batch 3).
Memory and disk guidance, unknown findings included, now lives in memory.py and disk.py.

Unknown findings are about the evidence, never the host, so they are written together with the
evidence coverage guidance and share its builder. Where a rule records why its evidence was
missing in a way the checks can tell apart, it gets a variant for that reason.
"""

from app.guidance.content.evidence import (
    AGENT_RUNNING_STEP,
    COMMANDS_SHOW_NOW,
    COVERAGE,
    INVESTIGATE_AGAIN,
    NOTHING_TO_FIX,
    not_enough_data,
)
from app.guidance.schemas import (
    Condition,
    FindingGuide,
    Hypothesis,
    Interpret,
    Learn,
    Resolve,
    Understand,
    Variant,
)

UNKNOWN = ["unknown"]

# --- network.errors_drops ----------------------------------------------------------------

NO_INTERFACE_MEASURED = Variant(
    id="no-interface-measured",
    when=Condition(statuses=UNKNOWN, checks={"network_interfaces.sufficient": "met"}),
    understand=Understand(
        meaning=[
            "The agent sent network interface counters, but none of the interfaces could be judged.",
            "Either only loopback and container links were present, which Montra does not check, or no interface had two consecutive readings to compare yet. This is a gap in the evidence, not a network fault.",
        ],
    ),
    learn=Learn(
        focus=[
            "Errors and drops are counted per interval: Montra compares each reading with the one "
            "before it. An interface seen for the first time, or only once, has no interval yet.",
        ],
        terms=[COVERAGE],
        lessons=["network-errors", "evidence-coverage"],
        related_findings=["evidence.coverage"],
    ),
    investigate=[AGENT_RUNNING_STEP],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="The machine only has loopback or container interfaces, for example when the agent runs inside a container.",
                confirm=["The finding's summary says only loopback or container links were present."],
                rule_out=["The machine has a regular network interface such as `eth0`, `ens3` or `wlan0`."],
            ),
            Hypothesis(
                statement="Interfaces appeared during the window, or the agent had only just started, so no interval was complete.",
                confirm=["The finding's summary names interfaces but says no complete interval was measured."],
                rule_out=["Investigating a later window still finds no measured interval."],
            ),
        ],
        limitations=[COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(summary=NOTHING_TO_FIX, actions=[INVESTIGATE_AGAIN]),
)

NETWORK_ERRORS_DROPS = FindingGuide(
    rule_id="network.errors_drops",
    rule_versions=[1],
    version=1,
    statuses=UNKNOWN,
    variants=[
        NO_INTERFACE_MEASURED,
        not_enough_data(
            what="per-interface network counter",
            judge="whether packets were damaged or dropped",
            lesson="network-errors",
            source="newer-metric",
            coverage_line="per-interface network counters",
        ),
    ],
)

GUIDES = [NETWORK_ERRORS_DROPS]
