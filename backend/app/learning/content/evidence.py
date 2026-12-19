"""Lessons: the evidence behind an investigation."""

from app.learning.schemas import Command, EnvironmentNote, Lesson, OutputField, Term

EVIDENCE_COVERAGE = Lesson(
    key="evidence-coverage",
    version=1,
    title="Evidence coverage and gaps",
    category="evidence",
    summary="Whether Montra received enough samples to judge the window, and where data is missing.",
    visuals=["coverage-strip"],
    concept=[
        "Coverage is the share of expected samples that actually arrived. The expected number comes "
        "from the configured expected interval of 6 seconds: a 15-minute window (900 seconds) is "
        "expected to hold about 150 samples (900 ÷ 6). That is a reference for measuring coverage, "
        "not a guaranteed count: the agent's real spacing varies slightly, and outages mean fewer "
        "samples. If 120 arrived, coverage is 120 ÷ 150 = 80%. Coverage never exceeds 100%, even if "
        "a few extra samples arrive.",
        "A gap is a stretch of time with no samples, longer than three expected intervals (18 "
        "seconds). Gaps before the first sample and after the last one count too: if the agent "
        "started halfway through the window, the first half is a gap.",
        "Coverage is also tracked per metric. The basic metrics (CPU, memory, disk and network "
        "usage) come from every agent version. The detailed ones (load average, CPU time breakdown, "
        "swap activity, disk I/O, inodes and per-interface errors) need a newer agent, so samples "
        "from an older agent leave them missing.",
    ],
    why_it_matters=[
        "A conclusion is only as good as its evidence. With 10% coverage, a two-minute CPU "
        "saturation could fall entirely into a gap and the investigation would never see it.",
        "Gaps are evidence in themselves. The agent may have been stopped, the host may have "
        "rebooted or slept, the network to the Montra backend may have failed, or the host may have "
        "been so overloaded that the agent could not run. If a gap lines up with the time of a "
        "problem, that is worth investigating.",
    ],
    how_montra_measures=[
        "Coverage is measured against a configured expected interval of 6 seconds, set in the "
        "backend's investigation limits and stored in every investigation's evidence summary. "
        "Expected samples are the window length divided by that interval. The interval is never "
        "inferred from the spacing of the samples that arrived, because an outage would stretch "
        "that spacing and make sparse data look complete.",
        "Gaps are also measured against the configured interval (more than 3 × 6 = 18 seconds "
        "without a sample). The observed spacing is only used to report the typical interval and to "
        "note when the agent reported at a rate more than 50% away from the expected one.",
        "Each metric needs at least 10 values covering at least 50% of the expected samples before "
        "a rule may judge it. Below that, the rule's finding is unknown and its checks say exactly "
        "which requirement was not met.",
        "No samples gives a warning, coverage below 50% gives a warning (sparse evidence), and gaps, "
        "missing detailed metrics or a reporting interval more than 50% off the expected one give "
        "info. This finding describes the data, so it never affects the host's overall status.",
    ],
    status_guidance={
        "ok": "The agent reported steadily through the whole window, so the other findings rest on complete data.",
        "info": "The data is mostly complete, but there were gaps or some detailed metrics were missing. Findings for missing metrics are unknown. Check whether the gaps coincide with the time you are interested in.",
        "warning": "There is too little data to rely on. Several findings are probably unknown, and short events may have been missed entirely. Check that the agent is running, then investigate again once more samples have arrived.",
    },
    commands=[
        Command(
            id="pgrep-agent",
            template="pgrep -a -f system_info.py",
            purpose="Lists running processes whose command line contains system_info.py: the Montra agent. It only lists processes; it never signals them.",
            example_output="48213 python system_info.py",
            output_fields=[
                OutputField(field="48213", meaning="The process ID (PID) of the agent."),
                OutputField(field="python system_info.py", meaning="The command line it was started with."),
            ],
            look_for=[
                "No output at all: the agent is not running on this machine, so no new samples are being sent.",
                "More than one line: two agents are running, which sends duplicate samples for the same host.",
            ],
            healthy_looks_like="Exactly one line.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="pgrep is part of procps and installed by default on most distributions."),
            ],
        ),
        Command(
            id="uptime-since",
            template="uptime -s",
            purpose="Prints the date and time the system last booted.",
            example_output="2026-12-19 13:32:04",
            output_fields=[
                OutputField(field="2026-12-19 13:32:04", meaning="Boot time, in the machine's local time zone."),
            ],
            look_for=[
                "A boot time inside the window you investigated: the host restarted, which explains a gap.",
            ],
            healthy_looks_like="A boot time well before the window.",
            environment_notes=[
                EnvironmentNote(environment="wsl2", note="This is when the WSL2 virtual machine started, not when Windows booted. WSL shuts the VM down when nothing is running in it, so it restarts often."),
            ],
        ),
    ],
    terms=[
        Term(term="Expected interval", definition="How often the agent should report: about every 6 seconds (5 s pause plus a 1 s CPU measurement)."),
        Term(term="Coverage", definition="Samples received divided by samples expected for the window."),
        Term(term="Gap", definition="A period longer than three expected intervals with no samples."),
    ],
    environment_notes=[
        EnvironmentNote(environment="wsl2", note="When Windows sleeps or hibernates, the WSL2 virtual machine is paused and the agent stops reporting, which shows up as a gap. Closing the terminal that runs the agent also stops it."),
        EnvironmentNote(environment="linux", note="After a reboot the agent only reports again once it is restarted, unless it runs as a service."),
    ],
    related=["reading-findings"],
)

LESSONS = (EVIDENCE_COVERAGE,)
