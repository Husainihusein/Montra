"""Lessons: network interfaces."""

from app.learning.schemas import Command, EnvironmentNote, Lesson, OutputField, Term

WSL2_VIRTUAL_NIC = EnvironmentNote(
    environment="wsl2",
    note="WSL2's eth0 is a Hyper-V virtual network card (driver hv_netvsc). Cable, signal and duplex problems happen on Windows' physical adapter and never appear inside WSL; errors or drops here point to the virtual link or an overloaded host.",
)

NETWORK_ERRORS = Lesson(
    key="network-errors",
    version=1,
    title="Network errors and dropped packets",
    category="network",
    summary="The difference between damaged packets (errors) and discarded packets (drops), and what each points to.",
    visuals=["packet-path"],
    concept=[
        "Every network interface keeps counters since boot. Two of them tell you about trouble, and "
        "they mean different things.",
        "Errors are packets that arrived damaged or could not be sent properly: failed checksums "
        "(CRC errors), frames of the wrong length, lost carrier signal, or collisions. They usually "
        "point to the physical layer: a faulty cable or connector, a failing network card or switch "
        "port, interference on Wi-Fi, or mismatched speed or duplex settings between the two ends.",
        "Drops are packets that were fine but were thrown away. The most common reason is that "
        "packets arrived faster than the system took them from the card, so its receive buffer was "
        "full. Some kernels and drivers also count packets nobody wanted (for example a protocol "
        "nothing on the machine listens to) as drops, so a slow trickle can be harmless.",
        "Missed packets (`missed` or `rx_missed_errors`) are packets the network card itself had no "
        "room for: a sign the machine is not keeping up with incoming traffic.",
    ],
    why_it_matters=[
        "Every lost packet has a cost. For TCP connections, lost packets are re-sent after a delay, "
        "so transfers slow down and requests take longer. For UDP (DNS, video, games, many metrics "
        "systems) the data is simply gone.",
        "Errors rarely fix themselves: a bad cable or port gets worse. Frequent drops mean the "
        "machine or the interface is overloaded and needs tuning or more capacity.",
    ],
    how_montra_measures=[
        "The agent reads error and drop counters for each interface (psutil's per-interface "
        "counters, from `/proc/net/dev`) and sends how much they increased since the previous sample, "
        "for receive and transmit. It skips loopback (lo) and veth container links, and sends at most "
        "16 interfaces. The first sample after the agent starts has no previous reading, so its "
        "counts are unknown.",
        "For each interface the rule adds up errors and drops over the intervals where both "
        "directions were known. Errors in at least 25% of intervals are critical; any errors are a "
        "warning; drops in at least 25% of intervals are a warning; any drops are info. The finding "
        "takes the worst interface and lists every interface.",
    ],
    status_guidance={
        "critical": "Errors happened in a quarter or more of the intervals on at least one interface. That is a persistent fault: check cabling, the switch port, the network card and its speed and duplex settings.",
        "warning": "Either some errors occurred (damaged packets, worth checking even when rare), or packets were dropped frequently because the interface or host could not keep up.",
        "info": "A few packets were dropped. Occasional drops are common during traffic bursts or from unwanted packets and are not a problem by themselves.",
        "ok": "No errors or drops on any reported interface during the window.",
        "unknown": "Montra had no usable per-interface counters: the agent did not report them (an older agent), too few samples had them (fewer than 10, or under half the window), it reported no interfaces, or no complete interval was measured yet. This is not a healthy result.",
    },
    commands=[
        Command(
            id="ip-link-stats",
            template="ip -s -s link show {interface}",
            purpose="Shows the interface's packet counters since boot, with errors broken down by type.",
            example_output=(
                "2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc mq state UP mode DEFAULT group default qlen 1000\n"
                "    link/ether 00:00:5e:00:53:01 brd ff:ff:ff:ff:ff:ff\n"
                "    RX:  bytes  packets errors dropped  missed   mcast\n"
                "    9182736451 7741203   1204     318       0   20114\n"
                "    RX errors:  length    crc   frame    fifo overrun\n"
                "                     0   1197       7       0       0\n"
                "    TX:  bytes  packets errors dropped carrier collsns\n"
                "    1203948112 3301228      0       0       0       0\n"
                "    TX errors: aborted   fifo  window heartbt transns\n"
                "                     0      0       0       0       2"
            ),
            output_fields=[
                OutputField(field="RX / TX errors", meaning="Damaged packets received / failed transmissions.", look_for="Any value that keeps increasing."),
                OutputField(field="RX / TX dropped", meaning="Packets discarded, usually for lack of buffer space.", look_for="A count rising quickly during busy periods."),
                OutputField(field="missed", meaning="Packets the network card had no room for."),
                OutputField(field="crc / frame / length", meaning="Kinds of receive errors: corrupted, misaligned or wrong-sized frames.", look_for="CRC errors point to cabling, connectors or interference."),
                OutputField(field="carrier / collsns", meaning="Lost link signal / collisions.", look_for="Collisions on a full-duplex link mean a duplex mismatch."),
            ],
            look_for=[
                "In the example, almost all receive errors are CRC errors: a classic sign of a bad cable or port.",
                "Run it twice a minute apart: only counters that increase matter. Old errors may date from a problem fixed long ago.",
            ],
            healthy_looks_like="errors, dropped and missed at 0, or not increasing between runs.",
            environment_notes=[WSL2_VIRTUAL_NIC],
        ),
        Command(
            id="ethtool-link",
            template="ethtool {interface}",
            purpose="Shows the negotiated link speed and duplex, and whether a link is detected.",
            example_output=(
                "Settings for eth0:\n"
                "\tSupported link modes:   1000baseT/Full\n"
                "\tSpeed: 100Mb/s\n"
                "\tDuplex: Half\n"
                "\tAuto-negotiation: on\n"
                "\tLink detected: yes"
            ),
            output_fields=[
                OutputField(field="Speed", meaning="The speed the link negotiated.", look_for="Lower than the card and switch support (e.g. 100Mb/s on gigabit hardware) often means a damaged cable."),
                OutputField(field="Duplex", meaning="Full: both directions at once. Half: one direction at a time.", look_for="Half duplex on a modern wired link usually means a negotiation problem and causes collisions."),
                OutputField(field="Link detected", meaning="Whether there is a physical connection."),
            ],
            look_for=["In the example, gigabit hardware has fallen back to 100Mb/s half duplex: replace the cable or check the switch port."],
            healthy_looks_like="Full duplex at the speed both ends support.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Some details need root; without it ethtool may print a permission error and show the rest. Wi-Fi interfaces report little here."),
                EnvironmentNote(environment="wsl2", note="The virtual card reports a nominal speed (10000Mb/s, full duplex) that says nothing about the real network."),
            ],
        ),
        Command(
            id="ethtool-driver-stats",
            template="ethtool -S {interface}",
            purpose="Shows the driver's own detailed counters, which explain why packets were dropped or damaged.",
            example_output=(
                "NIC statistics:\n"
                "     rx_packets: 7741203\n"
                "     rx_crc_errors: 1197\n"
                "     rx_missed_errors: 0\n"
                "     rx_no_buffer_count: 318\n"
                "     tx_timeout_count: 0"
            ),
            output_fields=[
                OutputField(field="Counter names", meaning="Specific to each driver; they vary between network cards."),
                OutputField(field="*_crc_errors", meaning="Corrupted frames received.", look_for="Physical-layer problems."),
                OutputField(field="*no_buffer* / *missed*", meaning="Packets lost because receive buffers were full.", look_for="Overload: traffic arriving faster than it is processed."),
            ],
            look_for=["Counters with non-zero values that grow between runs; search the driver name with the counter to learn exactly what it means."],
            healthy_looks_like="Error and buffer counters at 0 or not increasing.",
            environment_notes=[
                EnvironmentNote(environment="wsl2", note="Shows Hyper-V virtual card counters (tx_no_space, rx_comp_busy, …) instead of physical ones."),
            ],
        ),
        Command(
            id="nstat-retransmits",
            template="nstat -a -s -z | grep -E 'TcpOutSegs|TcpRetransSegs|UdpInErrors|UdpRcvbufErrors'",
            purpose="Shows protocol counters since boot: how many TCP segments were sent and re-sent, and UDP packets lost because a program's receive buffer was full.",
            example_output=(
                "TcpOutSegs                      48213004           0.0\n"
                "TcpRetransSegs                  913552             0.0\n"
                "UdpInErrors                     1840               0.0\n"
                "UdpRcvbufErrors                 1840               0.0"
            ),
            output_fields=[
                OutputField(field="TcpRetransSegs", meaning="TCP segments sent again because they were lost or not acknowledged in time.", look_for="Compare with TcpOutSegs: above about 1% means noticeable packet loss."),
                OutputField(field="UdpRcvbufErrors", meaning="UDP packets dropped because the receiving program did not read them fast enough.", look_for="Increasing values: a program cannot keep up with incoming UDP traffic."),
            ],
            look_for=["In the example, about 1.9% of TCP segments were re-sent: packets are being lost somewhere on the path."],
            healthy_looks_like="Retransmissions well under 1% of sent segments, and no UDP buffer errors.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="-s stops nstat from saving a history file, so it only reads. The last column is a rate estimate that usually reads 0.0 here and can be ignored."),
            ],
        ),
    ],
    terms=[
        Term(term="CRC error", definition="A received frame whose checksum does not match its contents: it was damaged on the way."),
        Term(term="Duplex", definition="Whether a link can send and receive at the same time (full) or only one at a time (half)."),
        Term(term="Ring buffer", definition="Memory where the network card places incoming packets until the kernel collects them."),
        Term(term="Retransmission", definition="TCP sending a segment again because the first copy was lost or not acknowledged in time."),
    ],
    environment_notes=[
        WSL2_VIRTUAL_NIC,
        EnvironmentNote(environment="container", note="Inside a container the interface is one end of a virtual link (veth); errors there usually reflect the host's networking, not a cable."),
    ],
    related=["reading-findings"],
)

# Version 2 adds read-only commands to see every interface and its direction-by-direction
# counters, what kind of interface the measured one is, and per-connection latency and
# retransmissions. The explanation, terms and existing commands are unchanged.
PROC_NET_DEV = Command(
    id="proc-net-dev",
    template="cat /proc/net/dev",
    purpose="Lists every interface in this network namespace with its counters since boot, receive and transmit side by side.",
    example_output=(
        "Inter-|   Receive                                                |  Transmit\n"
        " face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed\n"
        "    lo: 52113   601    0    0    0     0          0         0    52113     601    0    0    0     0       0          0\n"
        "  eth0: 9182736451 7741203 1204 318 0  7          0     20114 1203948112 3301228    0    0    0     0       0          0\n"
        "docker0: 81230  1022    0   12    0     0          0         0   402116    1630    0    0    0     0       0          0"
    ),
    output_fields=[
        OutputField(field="Interface names", meaning="Every interface this shell can see: physical cards, loopback, bridges, VPN and tunnel interfaces, and container links.", look_for="Which of them Montra reports: the agent leaves out `lo` and `veth*`, and lists at most 16."),
        OutputField(field="Receive errs / drop", meaning="Receive errors as the driver reports them, such as damaged frames, and received packets discarded. The drop column also adds the packets the card missed (`rx_missed_errors`).", look_for="Receive problems point to the link, the sender or this machine not keeping up."),
        OutputField(field="Transmit errs / drop", meaning="Transmit errors as the driver reports them, and packets discarded before sending, for example because a queue was full.", look_for="Transmit problems point to this machine's side: driver, queue or link."),
        OutputField(field="frame / carrier", meaning="Sums of several kinds: frame adds length, overrun, CRC and frame errors; carrier adds carrier, aborted, window and heartbeat errors.", look_for="`ip -s -s link` shows each kind separately."),
        OutputField(field="bytes / packets", meaning="Traffic since boot in each direction.", look_for="Run it twice and subtract to get a rate; there is no rate here."),
    ],
    look_for=[
        "Montra adds receive and transmit together. This file shows which direction the errors or drops were in.",
        "Run it twice a minute apart: only counters that grow matter now.",
    ],
    healthy_looks_like="errs and drop at 0, or not growing, on the interfaces that carry traffic.",
    environment_notes=[
        EnvironmentNote(environment="container", note="Inside a container this shows the container's own network namespace, usually eth0 and lo. With host networking it shows the host's interfaces instead."),
        EnvironmentNote(environment="wsl2", note="In WSL2's default NAT mode this shows the virtual eth0, not Windows' adapters. Other networking modes can show different interfaces."),
    ],
)

IP_LINK_DETAILS = Command(
    id="ip-link-details",
    template="ip -d link show {interface}",
    purpose="Shows what kind of interface it is, such as a physical card, bridge, veth container link or tunnel, along with its state and MTU.",
    example_output=(
        "5: wg0: <POINTOPOINT,NOARP,UP,LOWER_UP> mtu 1420 qdisc noqueue state UNKNOWN mode DEFAULT group default qlen 1000\n"
        "    link/none  promiscuity 0 allmulti 0 minmtu 0 maxmtu 2147483552\n"
        "    wireguard addrgenmode none numtxqueues 1 numrxqueues 1"
    ),
    output_fields=[
        OutputField(field="Type on the third line", meaning="The kind of virtual interface, such as `bridge`, `veth`, `vlan`, `vxlan`, `tun` or `wireguard`. A physical card usually has no such word.", look_for="A virtual type: its counters describe software, not a cable."),
        OutputField(field="state", meaning="Whether the link is up. `UNKNOWN` is normal for loopback and many tunnels."),
        OutputField(field="mtu", meaning="The largest packet the interface sends.", look_for="A smaller MTU than the path needs can cause drops or stalls on tunnels."),
        OutputField(field="parentbus / parentdev", meaning="The bus a card hangs off. `vmbus` means a Hyper-V virtual card, as on WSL2."),
    ],
    look_for=[
        "In the example, wg0 is a WireGuard tunnel: its errors and drops come from the tunnel software and the path beneath it, not a cable.",
    ],
    healthy_looks_like="Not applicable: this identifies the interface.",
    environment_notes=[
        EnvironmentNote(environment="wsl2", note="WSL2's eth0 shows `parentbus vmbus`: a Hyper-V virtual card."),
    ],
)

SS_TCP_INFO = Command(
    id="ss-tcp-info",
    template="ss -tin",
    purpose="Shows each open TCP connection with its round-trip time and how many segments it had to send again. TCP only: UDP traffic is not shown.",
    example_output=(
        "State  Recv-Q Send-Q    Local Address:Port      Peer Address:Port\n"
        "ESTAB  0      0           192.0.2.10:52814    198.51.100.7:443\n"
        "\t cubic wscale:7,7 rto:248 rtt:44.1/9.8 mss:1448 cwnd:10 bytes_sent:812004 retrans:0/37 segs_out:1260 segs_in:930"
    ),
    output_fields=[
        OutputField(field="rtt", meaning="Smoothed round-trip time and its variation, in milliseconds.", look_for="Much higher than usual for the same peer: delay somewhere on the path."),
        OutputField(field="retrans", meaning="Segments being re-sent now / re-sent in total on this connection.", look_for="A total that is a noticeable share of segs_out: packets to or from that peer are being lost."),
        OutputField(field="Send-Q / Recv-Q", meaning="Data waiting to be acknowledged by the peer, or waiting for the program to read it.", look_for="A growing Send-Q: the path or the peer is not keeping up."),
    ],
    look_for=[
        "Retransmissions to one peer only: the problem is on the path to that peer or at its end, not this machine's interface.",
        "Retransmissions to every peer: look closer to this machine, at its interface, link or first router.",
    ],
    healthy_looks_like="rtt steady for each peer, and retrans small compared with segs_out.",
    environment_notes=[
        EnvironmentNote(environment="linux", note="Shows connections in this network namespace only. Without root, details of other users' connections may be missing."),
    ],
)

# Version 2 also qualifies errors and drops (what each counter includes depends on the kernel
# and driver) and describes nstat and ethtool -S more precisely.
CONCEPT_V2 = [
    "Every network interface keeps counters since boot. Two of them tell you about trouble, and "
    "they usually point to different causes.",
    "Errors count packets the interface could not receive or send correctly. Typical examples "
    "are failed checksums (CRC errors), frames of the wrong length, lost carrier signal and "
    "collisions, so errors most often point to the physical layer: a faulty cable or connector, "
    "a failing card or switch port, Wi-Fi interference, or mismatched speed or duplex.",
    "Drops count packets that were discarded, usually not because they were damaged. The most "
    "common reason is that packets arrived faster than the system took them from the card, so "
    "its receive buffer was full. Some kernels and drivers also count packets nobody wanted (for "
    "example a protocol nothing on the machine listens to) as drops, so a slow trickle can be "
    "harmless.",
    "Exactly what goes into each counter depends on the kernel and the driver. In "
    "`/proc/net/dev`, which Montra reads, the receive drop count also includes missed packets "
    "(`missed` or `rx_missed_errors`): packets the card itself had no room for, a sign the "
    "machine is not keeping up with incoming traffic.",
]


def _revised(command_id: str, **changes) -> Command:
    original = next(command for command in NETWORK_ERRORS.commands if command.id == command_id)
    return Command(**{**{field: getattr(original, field) for field in Command.model_fields}, **changes})


NETWORK_ERRORS_V2 = Lesson(
    **{
        **{field: getattr(NETWORK_ERRORS, field) for field in Lesson.model_fields},
        "version": 2,
        "concept": CONCEPT_V2,
        "commands": [
            *(
                _revised(
                    command.id,
                    purpose=(
                        "Shows statistics the network driver keeps itself, when it provides them. "
                        "Names and meanings vary between drivers; many virtual interfaces report few "
                        "or none."
                    ),
                )
                if command.id == "ethtool-driver-stats"
                else _revised(
                    command.id,
                    purpose=(
                        "`nstat` reports the kernel's network statistics: IP, TCP, UDP and other "
                        "protocol counters. This command keeps four of them, totals since boot for "
                        "this network namespace: TCP segments sent and re-sent, and UDP receive errors."
                    ),
                )
                if command.id == "nstat-retransmits"
                else _revised(
                    command.id,
                    output_fields=[
                        OutputField(
                            field="RX / TX errors",
                            meaning="Receive and transmit errors as the driver reports them, such as damaged frames or failed transmissions.",
                            look_for="Any value that keeps increasing.",
                        ),
                        *command.output_fields[1:],
                    ],
                )
                if command.id == "ip-link-stats"
                else command
                for command in NETWORK_ERRORS.commands
            ),
            PROC_NET_DEV,
            IP_LINK_DETAILS,
            SS_TCP_INFO,
        ],
    }
)

# Version 3 presents TCP retransmissions as a sign of possible packet loss rather than proof:
# some are spurious (a timer firing too early, reordering). Everything else is as in version 2;
# v1 and v2 stay as they were.
def _revised_v3(command: Command, **changes) -> Command:
    return Command(**{**{field: getattr(command, field) for field in Command.model_fields}, **changes})


def _commands_v3(command: Command) -> Command:
    if command.id == "nstat-retransmits":
        return _revised_v3(
            command,
            output_fields=[
                OutputField(
                    field=field.field,
                    meaning=field.meaning,
                    look_for="Compare with TcpOutSegs: above about 1% suggests packets are being lost, though some retransmissions are unnecessary (a timer firing too early, or packets reordered on the way).",
                )
                if field.field == "TcpRetransSegs"
                else field
                for field in command.output_fields
            ],
            look_for=[
                "In the example, about 1.9% of TCP segments were re-sent since boot: a sign that packets may be lost somewhere on the path. Check whether the count is still growing, and which peers it affects (`ss -tin`).",
            ],
        )
    if command.id == "ss-tcp-info":
        return _revised_v3(
            command,
            output_fields=[
                OutputField(
                    field=field.field,
                    meaning=field.meaning,
                    look_for="A total that is a noticeable share of segs_out: packets to or from that peer are probably being lost or badly delayed.",
                )
                if field.field == "retrans"
                else field
                for field in command.output_fields
            ],
            look_for=[
                "Retransmissions to one peer only: the problem is most likely on the path to that peer or at its end, not this machine's interface.",
                *command.look_for[1:],
            ],
        )
    return command


NETWORK_ERRORS_V3 = Lesson(
    **{
        **{field: getattr(NETWORK_ERRORS_V2, field) for field in Lesson.model_fields},
        "version": 3,
        "commands": [_commands_v3(command) for command in NETWORK_ERRORS_V2.commands],
    }
)

LESSONS = (NETWORK_ERRORS, NETWORK_ERRORS_V2, NETWORK_ERRORS_V3)
