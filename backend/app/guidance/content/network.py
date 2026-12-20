"""Guidance for the network finding: errors and dropped packets per interface.

The rule judges interface counters only: errors (damaged packets, or packets that failed to
send) and drops (intact packets thrown away), added up over receive and transmit for each
interface the agent reports. It does not measure traffic volume, link speed, latency or loss
along the path, so the guidance keeps what the counters can establish apart from what needs
other evidence, and the local end of a link apart from the path and the remote end.

The rule names its checks and observations per interface (interface.eth0.errors), so this guide
refers to them with a wildcard segment (interface.*.errors). Measured values show the interface
that satisfied the variant's condition (errors-seen: the first interface with errors) or, for
status-only variants, the rule's first interface: the most severe, which carries the finding's
status and is the one its title names.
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
    Action,
    CommandRef,
    Condition,
    FindingGuide,
    Hypothesis,
    Interpret,
    Learn,
    Reading,
    Resolve,
    Step,
    TermRef,
    Understand,
    Variant,
)

UNKNOWN = ["unknown"]

IP_LINK_STATS = CommandRef(lesson="network-errors", command="ip-link-stats")
ETHTOOL_LINK = CommandRef(lesson="network-errors", command="ethtool-link")
ETHTOOL_STATS = CommandRef(lesson="network-errors", command="ethtool-driver-stats")
NSTAT = CommandRef(lesson="network-errors", command="nstat-retransmits")
PROC_NET_DEV = CommandRef(lesson="network-errors", command="proc-net-dev")
IP_LINK_DETAILS = CommandRef(lesson="network-errors", command="ip-link-details")
SS_TCP = CommandRef(lesson="network-errors", command="ss-tcp-info")

CRC_ERROR = TermRef(lesson="network-errors", term="CRC error")
DUPLEX = TermRef(lesson="network-errors", term="Duplex")
RING_BUFFER = TermRef(lesson="network-errors", term="Ring buffer")
RETRANSMISSION = TermRef(lesson="network-errors", term="Retransmission")

ERRORS_MEASURED = [
    "interface.*.errors_total",
    "interface.*.error_interval_share",
    "interface.*.drops_total",
    "interface.*.intervals",
]
DROPS_MEASURED = [
    "interface.*.drops_total",
    "interface.*.drop_interval_share",
    "interface.*.errors_total",
    "interface.*.intervals",
]

# --- Shared explanations -------------------------------------------------------------------

TITLE_INTERFACE_SHOWN = (
    "The values shown are for the interface the finding's title names, the most severe one. "
    "Other interfaces may have had the same problem: the full table in Technical evidence lists "
    "every interface the agent reported."
)
ERROR_INTERFACE_SHOWN = (
    "The values shown are for an interface that had errors: the first one in Montra's order, "
    "which runs from most to least severe. The full table in Technical evidence lists every "
    "interface the agent reported."
)
ERRORS_AND_DROPS = (
    "In broad terms, errors count packets the interface could not receive or send correctly, "
    "such as damaged frames, and drops count packets that were discarded, often because a buffer "
    "or queue was full. Exactly what each counter includes depends on the kernel and the driver: "
    "the receive drop count also includes packets the card missed, and some drivers count "
    "unwanted packets as drops. The breakdown by kind says more than the totals."
)
DIRECTIONS_ADDED = (
    "Montra adds receive and transmit together for each interface, so the finding cannot say "
    "which direction had the problem. `cat /proc/net/dev` and `ip -s -s link` show them "
    "separately, and so does the agent's own output (errors in/out, drops in/out)."
)
WHICH_INTERFACES = (
    "The agent reports the interfaces of the network namespace it runs in. It leaves out loopback "
    "and `veth*` container links, lists physical-looking interfaces before bridges such as "
    "docker0 or virbr0, and keeps at most 16. VPN and tunnel interfaces such as tun0 or wg0 are "
    "included. Interfaces inside a container's own namespace are not visible from the host, and "
    "a container without host networking sees only its own."
)
COUNTERS_ARE_LOCAL = (
    "Interface counters only describe this machine's end of each link. Loss or delay further "
    "along the path, a broken route, DNS failures or a slow server never appear in them, so "
    "clean counters do not mean the network works end to end."
)
NO_TRAFFIC_JUDGED = (
    "Investigations do not measure traffic volume, link speed or latency, so this finding cannot "
    "say whether a link was busy or congested. The dashboard's Network throughput chart adds up "
    "download and upload over all interfaces, loopback included, and is not compared with any "
    "link's bandwidth."
)
VIRTUAL_INTERFACES = (
    "On a virtual interface, such as a bridge, a tunnel or VPN, a container link, WSL2's eth0 or a "
    "cloud virtual machine's card, errors and drops come from software: queues, the hypervisor, "
    "the tunnel or the path beneath it. Cables, connectors and duplex only apply to physical "
    "cards."
)
WSL2_NETWORK = (
    "On WSL2, in its default NAT mode, eth0 is a Hyper-V virtual card behind Windows' own "
    "networking. Windows' physical adapter, Wi-Fi and VPN are outside what the agent sees."
)
DELTAS_BETWEEN_SAMPLES = (
    "Counts are increases between consecutive agent readings, about six seconds apart, so every "
    "error and drop between two readings is counted. Increases in snapshots that never reached "
    "Montra are lost, and a count cannot be placed more precisely than its interval."
)

# --- Shared steps ----------------------------------------------------------------------------

ALL_INTERFACES = Step(
    id="all-interfaces",
    command=PROC_NET_DEV,
    why="Shows every interface this machine can see, with receive and transmit counted separately, so you can tell which interfaces Montra reports and which direction the problem is in.",
    readings=[
        Reading(
            if_you_see="Receive errs or drop growing between two runs, transmit at 0.",
            it_could_mean="Packets arriving are damaged or discarded: the link, the sender, or this machine not collecting packets fast enough.",
        ),
        Reading(
            if_you_see="Transmit errs or drop growing.",
            it_could_mean="This machine fails to send or discards outgoing packets: its driver, queue or link.",
        ),
        Reading(
            if_you_see="Counters that do not change between runs.",
            it_could_mean="Nothing is going wrong now. The finding's counts happened in the window and have stopped, or come and go.",
        ),
        Reading(
            if_you_see="An interface named in the finding that is not listed.",
            it_could_mean="It has gone since the window, for example a VPN or container link, or you are in a different network namespace from the agent.",
        ),
    ],
)

ERROR_BREAKDOWN = Step(
    id="error-breakdown",
    command=IP_LINK_STATS,
    why="Breaks the interface's errors and drops down by kind and direction, which points to the cause. If the finding names several interfaces, start with the one whose values are shown above.",
    readings=[
        Reading(
            if_you_see="`crc` or `frame` errors growing.",
            it_could_mean="Frames arrive damaged: typically a cable, connector, switch port or interference.",
            next="Check the link speed and duplex.",
        ),
        Reading(
            if_you_see="`carrier` errors, or `collsns` on a full-duplex link.",
            it_could_mean="The link drops out, or the two ends disagree on duplex.",
            next="Check the link speed and duplex.",
        ),
        Reading(
            if_you_see="`dropped` or `missed` growing, with errors at 0.",
            it_could_mean="Packets are being discarded rather than counted as damaged: often this machine or the interface is not keeping up.",
        ),
        Reading(
            if_you_see="No counter growing between runs.",
            it_could_mean="The problem is not happening now. The counts since boot can date from a problem fixed long ago.",
        ),
    ],
)

INTERFACE_KIND = Step(
    id="interface-kind",
    command=IP_LINK_DETAILS,
    why="Shows whether the interface is a physical card or a virtual one, which decides whether cables and duplex can be the cause at all.",
    readings=[
        Reading(
            if_you_see="`bridge`, `veth`, `vlan`, `vxlan`, `tun` or `wireguard` on the third line.",
            it_could_mean="A virtual interface. Its errors and drops come from software or the path beneath it, not a cable.",
        ),
        Reading(
            if_you_see="`parentbus vmbus`, or a virtual machine's card such as `virtio`.",
            it_could_mean="A virtual card on a hypervisor, as on WSL2 or a cloud virtual machine. Physical faults happen on the host, outside this machine.",
        ),
        Reading(
            if_you_see="No interface type, on a physical machine.",
            it_could_mean="A physical card: cables, connectors, the switch port and duplex are all possible causes.",
        ),
    ],
)

LINK_SETTINGS = Step(
    id="link-settings",
    command=ETHTOOL_LINK,
    why="Shows the speed and duplex the link negotiated. A mismatch with the other end is a common source of errors on wired links.",
    readings=[
        Reading(
            if_you_see="`Duplex: Half`, or a speed lower than both ends support.",
            it_could_mean="The link negotiated badly, often because of a damaged cable or a setting forced on one end only.",
        ),
        Reading(
            if_you_see="Full duplex at the expected speed.",
            it_could_mean="Negotiation is fine; look at the cable, port or card instead.",
        ),
        Reading(
            if_you_see="A nominal speed such as 10000Mb/s on WSL2 or a virtual machine.",
            it_could_mean="The virtual card reports a fixed value that says nothing about the real network.",
        ),
    ],
)

DRIVER_COUNTERS = Step(
    id="driver-counters",
    command=ETHTOOL_STATS,
    why="Shows the statistics the network driver keeps itself, when it provides them. Their names and meanings vary between drivers, and they often name the reason for errors and drops more precisely than the kernel's totals.",
    readings=[
        Reading(
            if_you_see="`rx_no_buffer`, `rx_missed` or similar counters growing.",
            it_could_mean="Packets arrive faster than this machine collects them: its receive buffers fill up.",
        ),
        Reading(
            if_you_see="`crc` or alignment counters growing.",
            it_could_mean="Damaged frames: a physical-layer problem.",
        ),
        Reading(
            if_you_see="Counter names you do not recognise.",
            it_could_mean="They are specific to the driver. Its documentation explains them.",
        ),
        Reading(
            if_you_see="`no stats available`, or an `Operation not supported` error.",
            it_could_mean="This driver, like many virtual interfaces, keeps no statistics of its own. Rely on the kernel's breakdown instead.",
        ),
    ],
)

PROTOCOL_COUNTERS = Step(
    id="protocol-counters",
    command=NSTAT,
    why="`nstat` reports the kernel's network statistics, such as IP, TCP and UDP counters. This command keeps four of them, totals since boot for this network namespace, to show whether TCP is re-sending data and whether programs are losing UDP packets.",
    readings=[
        Reading(
            if_you_see="`TcpRetransSegs` above about 1% of `TcpOutSegs`.",
            it_could_mean="Packets are being lost somewhere, on this machine's link or further along the path. These totals cover all connections and interfaces since boot, so they cannot say which.",
            next="Check which connections re-send data.",
        ),
        Reading(
            if_you_see="`UdpRcvbufErrors` growing.",
            it_could_mean="A program is not reading its UDP packets fast enough: the drops are inside this machine, after the interface.",
        ),
    ],
)

CONNECTIONS = Step(
    id="connections",
    command=SS_TCP,
    why="Shows round-trip time and re-sent data for each open TCP connection, which separates a problem near this machine from one on the path to a particular peer. It covers TCP only: UDP traffic does not appear.",
    readings=[
        Reading(
            if_you_see="Retransmissions or a high rtt to one peer only.",
            it_could_mean="The problem is on the path to that peer or at its end, not this machine's interface.",
        ),
        Reading(
            if_you_see="Retransmissions to every peer.",
            it_could_mean="Look closer to this machine: its interface, its link or the first router.",
        ),
        Reading(
            if_you_see="Steady rtt and few retransmissions.",
            it_could_mean="TCP traffic is getting through cleanly now. This says nothing about UDP traffic.",
        ),
    ],
)

# --- Shared hypotheses -----------------------------------------------------------------------

PHYSICAL_LAYER = Hypothesis(
    statement="A physical-layer fault on a wired card: a damaged cable or connector, a failing switch port, or interference.",
    confirm=["The interface is a physical card, and `ip -s -s link` shows `crc` or `frame` errors growing."],
    rule_out=["The interface is virtual, or its error counters stay still while traffic flows."],
)
NEGOTIATION = Hypothesis(
    statement="The two ends of the link disagree on speed or duplex.",
    confirm=["`ethtool` shows half duplex or a lower speed than expected, or `ip -s -s link` shows collisions on a full-duplex link."],
    rule_out=["`ethtool` shows full duplex at the speed both ends support."],
)
DRIVER_OR_CARD = Hypothesis(
    statement="A driver, firmware or card problem.",
    confirm=["Driver counters point to the card itself, or the errors started after a driver or kernel update."],
    rule_out=["The same card behaves cleanly on another cable and port."],
)
VIRTUAL_PATH = Hypothesis(
    statement="The interface is virtual, and the errors or drops come from the software or host beneath it: a bridge, tunnel, container link or hypervisor.",
    confirm=["`ip -d link` shows a virtual type or `parentbus vmbus`."],
    rule_out=["The interface is a physical card."],
)
RECEIVE_OVERLOAD = Hypothesis(
    statement="Packets arrived faster than this machine collected them, so its receive buffers filled up.",
    confirm=["Receive drops in `/proc/net/dev`, with `missed` or driver `no_buffer` counters growing during busy traffic."],
    rule_out=["The drops are on the transmit side, or they grow at the same slow rate whether traffic is busy or quiet."],
)
TRANSMIT_QUEUE = Hypothesis(
    statement="This machine tried to send faster than the interface or its queue allowed, so outgoing packets were discarded.",
    confirm=["Transmit drops grow in `/proc/net/dev` while this machine sends heavily."],
    rule_out=["Transmit drops stay at 0."],
)
UNWANTED_PACKETS = Hypothesis(
    statement="Packets that nothing on the machine handles were counted as drops, which some kernels and drivers do. That is harmless.",
    confirm=["A slow, steady trickle of receive drops regardless of load, often on bridges or links that see broadcast and multicast traffic."],
    rule_out=["The drops rise and fall with traffic, or come with retransmissions and slow applications."],
)

# --- Shared actions ------------------------------------------------------------------------

CONFIRM_STILL_GROWING = Action(
    id="confirm-still-growing",
    title="Check whether the counters are still growing, and in which direction",
    kind="advice",
    when="Before changing any hardware or settings.",
    why_it_helps="Counters since boot include old problems. Only counts that grow now, in a known direction and of a known kind, point to a fault worth acting on.",
    verify_commands=[PROC_NET_DEV, IP_LINK_STATS],
    verify=["Two runs a minute apart show which counters grow, and whether on receive or transmit."],
)
REPLACE_CABLE_OR_PORT = Action(
    id="replace-cable-or-port",
    title="Replace the cable or move to another switch port",
    kind="disruptive",
    when="The interface is a physical wired card, and `crc`, `frame` or `carrier` errors keep growing.",
    why_it_helps="Swapping one part at a time, cable first and then port, shows which one is faulty and removes it.",
    prerequisites=[
        "Make sure you are not connected through this interface, or have another way in such as a console, because the link goes down while you swap.",
        "Agree a time with whoever depends on the machine's network.",
    ],
    risks=["The machine is unreachable over this link while it is unplugged, and may stay so if the new cable or port does not come up."],
    side_effects=["Connections through the link are interrupted and have to reconnect."],
    rollback="Plug the original cable back into the original port.",
    verify_commands=[IP_LINK_STATS, ETHTOOL_LINK],
    verify=["Error counters stop growing, and `ethtool` shows full duplex at the expected speed."],
)
FIX_NEGOTIATION = Action(
    id="fix-negotiation",
    title="Make both ends of the link negotiate the same speed and duplex",
    kind="disruptive",
    when="`ethtool` shows half duplex or a lower speed than both ends support, on a physical wired link.",
    why_it_helps="When both ends agree, usually by both auto-negotiating, collisions and the errors they cause stop.",
    prerequisites=[
        "Find out whether either end, this card or the switch port, has speed or duplex forced rather than auto-negotiated.",
        "Have another way into the machine: changing link settings briefly takes the link down.",
        "Agree the change with whoever manages the switch.",
    ],
    risks=["A wrong setting can leave the link down or worse than before, cutting off remote access."],
    side_effects=["The link renegotiates and connections through it are interrupted."],
    rollback="Restore the previous settings on both ends.",
    verify_commands=[ETHTOOL_LINK, IP_LINK_STATS],
    verify=["`ethtool` shows full duplex at the expected speed, and collisions and errors stop growing."],
)
ESCALATE_VIRTUAL = Action(
    id="raise-with-host-or-provider",
    title="Raise virtual-interface errors with whoever runs the host or the tunnel",
    kind="advice",
    when="The interface is virtual: a cloud or WSL2 card, a container link, a bridge or a VPN.",
    why_it_helps="The cause sits in the host, hypervisor or tunnel software, which only its owner can inspect or change.",
    verify=["Later investigations show the interface without errors or frequent drops."],
)

# --- Variants --------------------------------------------------------------------------------

FREQUENT_ERRORS = Variant(
    id="frequent-errors",
    when=Condition(statuses=["critical"]),
    understand=Understand(
        meaning=[
            "At least one interface had errors in a large share of the sample intervals: packets were repeatedly counted as received badly or not sent.",
            "Errors this persistent rarely fix themselves. On a physical card they usually mean a cable, port, card or negotiation problem; on a virtual one, a problem in the software or host beneath it.",
        ],
        measured=ERRORS_MEASURED,
    ),
    learn=Learn(
        focus=[
            ERRORS_AND_DROPS,
            DIRECTIONS_ADDED,
            TITLE_INTERFACE_SHOWN,
        ],
        terms=[CRC_ERROR, DUPLEX],
        lessons=["network-errors"],
    ),
    investigate=[ALL_INTERFACES, ERROR_BREAKDOWN, INTERFACE_KIND, LINK_SETTINGS, DRIVER_COUNTERS],
    interpret=Interpret(
        hypotheses=[PHYSICAL_LAYER, NEGOTIATION, DRIVER_OR_CARD, VIRTUAL_PATH],
        limitations=[COUNTERS_ARE_LOCAL, VIRTUAL_INTERFACES, WSL2_NETWORK, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary=(
            "Confirm the errors are still growing and find which kind they are before touching "
            "anything. Physical faults need hands on the hardware; virtual ones need whoever runs "
            "the host."
        ),
        actions=[CONFIRM_STILL_GROWING, REPLACE_CABLE_OR_PORT, FIX_NEGOTIATION, ESCALATE_VIRTUAL],
    ),
)

ERRORS_SEEN = Variant(
    id="errors-seen",
    when=Condition(statuses=["warning"], checks={"interface.*.errors": "not_met"}),
    understand=Understand(
        meaning=[
            "At least one interface had errors during the window, though not in most intervals.",
            "Even occasional errors usually mean packets were received damaged or could not be sent. They can be a one-off, such as a cable being reseated, or the early sign of a failing part.",
            "The values below are for an interface that had errors. If the title names a different interface, that one had frequent drops instead: both happened.",
        ],
        measured=ERRORS_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Errors that happen once and stop usually come from an event, such as a link going down "
            "and up. Errors that keep appearing, even rarely, usually come from a part that is "
            "starting to fail.",
            DIRECTIONS_ADDED,
            ERROR_INTERFACE_SHOWN,
        ],
        terms=[CRC_ERROR, DUPLEX],
        lessons=["network-errors"],
    ),
    investigate=[ALL_INTERFACES, ERROR_BREAKDOWN, INTERFACE_KIND, LINK_SETTINGS],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="A one-off event, such as a cable being reseated, a switch restarting or the link renegotiating.",
                confirm=["The errors are clustered at one moment in the window, and the counters do not grow now."],
                rule_out=["The errors are spread across the window, or still grow now."],
            ),
            PHYSICAL_LAYER,
            NEGOTIATION,
            VIRTUAL_PATH,
        ],
        limitations=[DELTAS_BETWEEN_SAMPLES, VIRTUAL_INTERFACES, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Find out whether the errors are still happening. If they stopped after one event, there may be nothing to fix; if they keep appearing, look for the failing part.",
        actions=[CONFIRM_STILL_GROWING, REPLACE_CABLE_OR_PORT, ESCALATE_VIRTUAL],
    ),
)

FREQUENT_DROPS = Variant(
    id="frequent-drops",
    when=Condition(statuses=["warning"]),
    understand=Understand(
        meaning=[
            "At least one interface dropped packets in a large share of the sample intervals, without errors.",
            "Drops usually count packets that were discarded rather than damaged, most often because buffers or queues were full. Depending on the kernel and driver, they can also include packets nothing on the machine wanted.",
        ],
        measured=DROPS_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Drops more often point to capacity than to damage: packets arriving faster than this "
            "machine collects them, or leaving faster than the interface sends them. The direction "
            "tells you which.",
            DIRECTIONS_ADDED,
            NO_TRAFFIC_JUDGED,
        ],
        terms=[RING_BUFFER, RETRANSMISSION],
        lessons=["network-errors"],
    ),
    investigate=[ALL_INTERFACES, ERROR_BREAKDOWN, DRIVER_COUNTERS, INTERFACE_KIND, PROTOCOL_COUNTERS],
    interpret=Interpret(
        hypotheses=[RECEIVE_OVERLOAD, TRANSMIT_QUEUE, UNWANTED_PACKETS, VIRTUAL_PATH],
        limitations=[TITLE_INTERFACE_SHOWN, WHICH_INTERFACES, VIRTUAL_INTERFACES, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary=(
            "Find the direction and the reason for the drops first. Harmless drops of unwanted "
            "packets need nothing; drops from full buffers mean the machine or the link needs "
            "more headroom."
        ),
        actions=[
            CONFIRM_STILL_GROWING,
            Action(
                id="spread-or-reduce-traffic",
                title="Spread out or reduce the traffic behind the drops",
                kind="advice",
                when="The drops grow during heavy traffic you can identify, such as backups, replication or bulk transfers.",
                why_it_helps="Smoother traffic, or less of it at once, keeps buffers and queues from filling.",
                verify=["Later investigations of the same times show drops in fewer intervals."],
            ),
            Action(
                id="plan-buffer-tuning",
                title="Plan receive buffer or queue tuning with the machine's owner",
                kind="advice",
                when="Driver counters show receive buffers filling during normal traffic, and the traffic cannot be reduced.",
                why_it_helps="Larger ring buffers or spreading packet processing over more CPUs give the machine more room to absorb bursts.",
                prerequisites=["Check the card's supported buffer sizes and current settings, and test changes on a non-critical machine first."],
                risks=["Changing ring buffers briefly resets the link on many cards, and larger buffers can add delay."],
                side_effects=["Settings made at runtime are lost at the next reboot unless they are made persistent."],
                verify=["Driver buffer counters stop growing during busy traffic."],
            ),
            ESCALATE_VIRTUAL,
        ],
    ),
)

OCCASIONAL_DROPS = Variant(
    id="occasional-drops",
    when=Condition(statuses=["info"]),
    understand=Understand(
        meaning=[
            "A few packets were dropped on at least one interface, in a small share of the intervals, without errors.",
            "Occasional drops are common during traffic bursts, or from packets nothing on the machine wanted. On their own they are not a problem.",
        ],
        measured=DROPS_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Only drops that come with slow applications or retransmissions matter. A trickle of "
            "drops on a busy or bridged interface is normal.",
            TITLE_INTERFACE_SHOWN,
        ],
        terms=[RING_BUFFER],
        lessons=["network-errors"],
    ),
    investigate=[ALL_INTERFACES, PROTOCOL_COUNTERS],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Short traffic bursts briefly filled a buffer.",
                confirm=["The drops line up with moments of heavy traffic."],
                rule_out=["The drops grow steadily, whether traffic is busy or quiet."],
            ),
            UNWANTED_PACKETS,
        ],
        limitations=[DIRECTIONS_ADDED, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Usually nothing to fix. Look further only if applications were slow or TCP re-sent data at the same time.",
        actions=[
            Action(
                id="watch-for-impact",
                title="Check for impact before acting",
                kind="advice",
                when="Users report slow or failing network connections at the times the drops happened.",
                why_it_helps="Retransmissions and slow connections show whether the drops reached applications.",
                verify_commands=[NSTAT, SS_TCP],
                verify=["Retransmissions stay well under 1% of sent segments."],
            ),
        ],
    ),
)

CLEAN_INTERFACES = Variant(
    id="clean-interfaces",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "No errors or drops were counted on any interface the agent reported.",
            "That covers this machine's end of each link only. It says nothing about loss, delay or failures further along the network.",
        ],
        measured=["interface.*.errors_total", "interface.*.drops_total", "interface.*.intervals"],
    ),
    learn=Learn(
        focus=[COUNTERS_ARE_LOCAL, NO_TRAFFIC_JUDGED, WHICH_INTERFACES],
        terms=[RETRANSMISSION],
        lessons=["network-errors"],
    ),
    investigate=[CONNECTIONS, PROTOCOL_COUNTERS],
    interpret=Interpret(limitations=[DELTAS_BETWEEN_SAMPLES, WSL2_NETWORK]),
    resolve=Resolve(summary="Nothing to fix at the interfaces. If connections are slow, the cause is elsewhere on the path or at the other end."),
)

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
    statuses=["critical", "warning", "info", "ok", "unknown"],
    variants=[
        FREQUENT_ERRORS,
        ERRORS_SEEN,
        FREQUENT_DROPS,
        OCCASIONAL_DROPS,
        CLEAN_INTERFACES,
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
