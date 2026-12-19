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

LESSONS = (NETWORK_ERRORS,)
