"""Lessons: disk space, inodes and disk I/O."""

from app.learning.schemas import Command, EnvironmentNote, Lesson, OutputField, Term

UNKNOWN_NEEDS_DATA = (
    "Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less "
    "than half the window covered. This is not a healthy result. The finding's checks show which "
    "requirement failed."
)
SYSSTAT_ON_WSL2 = EnvironmentNote(
    environment="wsl2",
    note="sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`.",
)
WSL2_VIRTUAL_DISK = EnvironmentNote(
    environment="wsl2",
    note="WSL2's disks are virtual disk files on the Windows drive, named sda, sdb, sdc … Every one reports itself as rotational (ROTA 1) even when the Windows drive is an SSD, and its speed depends on the Windows drive and on what Windows is doing.",
)

DISK_SPACE = Lesson(
    key="disk-space",
    version=1,
    title="Disk space",
    category="disk",
    summary="How full the filesystem is, how fast it is filling, and why a full disk breaks so much.",
    visuals=[],
    concept=[
        "A filesystem's usage is the space used by files divided by the space available to them. "
        "ext4 reserves about 5% of the space for the root user by default, so ordinary programs hit "
        "100% while root still has a little room. `df` and Montra both report usage relative to the "
        "space ordinary programs can use.",
        "Space is only freed when a file is deleted and no process still has it open. A deleted log "
        "file that a running program keeps writing to still uses space until the program closes it "
        "or restarts. This is why `du` (which adds up files it can find) and `df` (which asks the "
        "filesystem) sometimes disagree.",
        "Growth rate matters as much as the current level. A disk at 70% growing by 5 GB an hour is "
        "more urgent than one at 85% that has not changed for months.",
    ],
    why_it_matters=[
        "When the root filesystem is full, almost everything that writes fails: logs stop, databases "
        "refuse writes or crash, package updates break halfway, and some services will not even start. "
        "Recovering is much harder than preventing it.",
    ],
    how_montra_measures=[
        "Each sample reads the usage of the filesystem holding `/` with psutil's `disk_usage`, the "
        "same calculation `df` uses. Montra watches only this one filesystem.",
        "The status comes from the latest sample, using the dashboard's thresholds: 80% is a warning "
        "and 90% is critical. For windows of 30 minutes or more, Montra also fits a straight line "
        "(least squares) to the used space over the window and reports the growth rate in GB per "
        "hour. If used space grew, it also reports the hours until full at that rate: free space "
        "divided by the growth rate. This is a straight-line projection from one window, and real "
        "growth is rarely steady. Neither number changes the status, because short windows are too "
        "noisy to rely on.",
    ],
    status_guidance={
        "critical": "The filesystem is 90% or more full. Free space soon, before writes start failing: find the largest directories and any deleted files still held open.",
        "warning": "The filesystem is 80% or more full. Check how fast it is growing and plan a clean-up or more space.",
        "ok": "There is enough free space. If a growth rate is shown, check that the time until full is comfortably long.",
        "unknown": UNKNOWN_NEEDS_DATA,
    },
    commands=[
        Command(
            id="df-space",
            template="df -h {mount}",
            purpose="Shows the size, used and available space of the filesystem holding the path.",
            example_output=(
                "Filesystem      Size  Used Avail Use% Mounted on\n"
                "/dev/nvme0n1p2  234G  201G   21G  91% /"
            ),
            output_fields=[
                OutputField(field="Size / Used / Avail", meaning="Filesystem size, space used, and space available to ordinary users (reserved blocks excluded)."),
                OutputField(field="Use%", meaning="Used as a share of Used + Avail.", look_for="80% and above deserves attention; 90% and above needs action."),
                OutputField(field="Mounted on", meaning="Where the filesystem appears in the directory tree."),
            ],
            look_for=["Used + Avail is less than Size: the difference is the space reserved for root."],
            healthy_looks_like="Use% comfortably below 80%.",
            environment_notes=[
                EnvironmentNote(environment="wsl2", note="Size is the virtual disk's maximum (often 1 TB), not the free space on the Windows drive that stores it. The Windows drive can fill up long before df shows the WSL disk as full."),
            ],
        ),
        Command(
            id="du-largest",
            template="du -xh -d 1 {mount} | sort -h | tail -10",
            purpose="Adds up the space used by each directory directly under the path, staying on the same filesystem, and shows the ten largest.",
            needs_root=True,
            example_output=(
                "1.2G\t/opt\n"
                "3.4G\t/home\n"
                "8.9G\t/usr\n"
                "174G\t/var\n"
                "201G\t/"
            ),
            output_fields=[
                OutputField(field="Size", meaning="Total space used by the directory and everything in it."),
                OutputField(field="Path", meaning="The directory; the last line is the total for the path itself."),
            ],
            look_for=[
                "One directory much larger than expected; repeat the command on it to drill down (in the example, /var).",
                "On a large filesystem this can take minutes and reads many files.",
            ],
            healthy_looks_like="Sizes that match what you expect the machine to store.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Run it as root (with sudo), otherwise unreadable directories are skipped and the totals are too low."),
            ],
        ),
        Command(
            id="lsof-deleted",
            template="lsof +L1",
            purpose="Lists files that have been deleted but are still held open by a process. Their space is not freed until the process closes them.",
            package="lsof",
            needs_root=True,
            example_output=(
                "COMMAND   PID   USER  FD   TYPE DEVICE    SIZE/OFF NLINK    NODE NAME\n"
                "java     4821    app   12w  REG  259,2 41875931136     0 1048601 /var/log/app/server.log (deleted)"
            ),
            output_fields=[
                OutputField(field="COMMAND / PID", meaning="The process holding the deleted file open."),
                OutputField(field="SIZE/OFF", meaning="Size of the file in bytes.", look_for="Large values: space that will only return when this process closes the file."),
                OutputField(field="NLINK", meaning="0 means the file no longer has a name on disk."),
            ],
            look_for=["In the example, a deleted 39 GB log is still open: restarting the process (or making it reopen its logs) frees the space."],
            healthy_looks_like="No large deleted files.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Run as root to see files held by every user's processes."),
            ],
        ),
    ],
    terms=[
        Term(term="Filesystem", definition="The structure that stores files on a device, e.g. ext4 or XFS."),
        Term(term="Reserved blocks", definition="Space ext4 keeps for the root user so the system can keep working when users fill the disk."),
    ],
    related=["inodes", "disk-io"],
)

INODES = Lesson(
    key="inodes",
    version=1,
    title="Inodes",
    category="disk",
    summary="Why a disk can report \"No space left on device\" while it still has free space.",
    visuals=[],
    concept=[
        "Every file, directory and symbolic link needs an inode: a small record of its owner, "
        "permissions, timestamps and where its data is stored. The file's name lives in its "
        "directory; the inode holds everything else.",
        "On ext4 the number of inodes is fixed when the filesystem is created, by default one for "
        "every 16 KiB of space. Millions of tiny files can use up every inode while plenty of space "
        "remains. Creating a file then fails with the same \"No space left on device\" error as a "
        "full disk.",
        "Not every filesystem works this way. XFS creates inodes as needed, up to a limit. btrfs has "
        "no fixed count and reports 0 inodes, which means not reported rather than none left.",
    ],
    why_it_matters=[
        "Running out of inodes looks like a full disk to every program, but freeing large files does "
        "not help: only deleting files does. Typical culprits are session or cache directories, mail "
        "queues, build artefacts and package caches holding huge numbers of small files.",
    ],
    how_montra_measures=[
        "Each sample reads the inode counts of the filesystem holding `/` with `statvfs`, the same "
        "numbers `df -i` shows. A filesystem that reports 0 inodes is treated as not reported, so the "
        "finding is unknown rather than 0%.",
        "The status comes from the latest sample: 80% of inodes used is a warning and 90% is critical.",
    ],
    status_guidance={
        "critical": "90% or more of the inodes are used. Soon no new files can be created. Find the directories with the most files.",
        "warning": "80% or more of the inodes are used. Look for directories accumulating small files.",
        "ok": "Plenty of inodes remain for new files.",
        "unknown": "Montra had no inode data. Either the filesystem does not report inode counts (btrfs, many network and FUSE filesystems), or the samples came from an older agent. This is not a healthy result.",
    },
    commands=[
        Command(
            id="df-inodes",
            template="df -i {mount}",
            purpose="Shows the total, used and free inodes of the filesystem holding the path.",
            example_output=(
                "Filesystem      Inodes   IUsed  IFree IUse% Mounted on\n"
                "/dev/sda1      6553600 6291402 262198   96% /"
            ),
            output_fields=[
                OutputField(field="Inodes / IUsed / IFree", meaning="Total, used and free inodes."),
                OutputField(field="IUse%", meaning="Share of inodes in use.", look_for="Above 80%, especially if disk space Use% is much lower."),
            ],
            look_for=["IUse% far higher than the space Use% from `df -h`: many small files."],
            healthy_looks_like="IUse% well below 80%.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="btrfs shows 0 inodes; that means the count is not tracked, not that none are left."),
                EnvironmentNote(environment="wsl2", note="WSL2's root filesystem is ext4 and reports inodes normally. Windows drives under /mnt (such as /mnt/c) are 9p mounts whose inode numbers are meaningless."),
            ],
        ),
        Command(
            id="du-inodes",
            template="du --inodes -x -d 1 {mount} | sort -n | tail -10",
            purpose="Counts the files and directories under each directory directly below the path, staying on the same filesystem, and shows the ten with the most.",
            needs_root=True,
            example_output=(
                "8120\t/usr\n"
                "15377\t/home\n"
                "6201544\t/var\n"
                "6291402\t/"
            ),
            output_fields=[
                OutputField(field="Count", meaning="Number of inodes (files, directories, links) in the directory."),
                OutputField(field="Path", meaning="The directory; the last line is the total."),
            ],
            look_for=["One directory holding most of the inodes; repeat the command on it to drill down."],
            healthy_looks_like="No single directory holding millions of files unexpectedly.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Needs GNU du 8.22 or later for --inodes. Run as root for complete counts; it can take a while on large filesystems."),
            ],
        ),
    ],
    terms=[
        Term(term="Inode", definition="The record that describes one file or directory: owner, permissions, timestamps and data location."),
    ],
    related=["disk-space"],
)

DISK_IO = Lesson(
    key="disk-io",
    version=1,
    title="Disk I/O",
    category="disk",
    summary="How much the root disk read and wrote, and why the same numbers can be light for one device and overwhelming for another.",
    visuals=["io-path", "io-queue"],
    concept=[
        "Disk work has two dimensions. Throughput (MB/s) is how much data moves. Operations per "
        "second (IOPS) is how many separate requests are made. Copying a large file needs high "
        "throughput but few operations; a database reading scattered rows needs many small operations "
        "but little throughput.",
        "Devices differ enormously. A spinning hard disk manages roughly 100 to 200 random "
        "operations per second; an NVMe SSD can manage hundreds of thousands. The same 500 IOPS is "
        "trivial for one and overwhelming for the other.",
        "When requests arrive faster than the device completes them, they queue. Each request then "
        "waits longer (higher latency, shown as await by iostat), tasks block in D state and iowait "
        "rises. The queue illustration is a simplified model: real devices serve several requests at "
        "once and reorder them.",
        "Writes usually go to the page cache first and are written to disk later in batches, so "
        "write activity can appear after the program that caused it has moved on.",
    ],
    why_it_matters=[
        "Storage is often the slowest part of a system. When it saturates, everything that touches "
        "the disk slows down: queries, logins, builds, even starting programs.",
        "Knowing whether the load is many small operations or large transfers tells you what would "
        "help: caching and faster random I/O for the first, more bandwidth for the second.",
    ],
    how_montra_measures=[
        "The agent finds the block device holding `/` and reads its cumulative read and write "
        "counters (psutil's per-disk counters, from `/proc/diskstats`). It sends MB/s and IOPS "
        "calculated between samples. Only this one device is measured.",
        "Average throughput of 50 MB/s or more, or 300 IOPS or more, is reported as info (heavy "
        "I/O); otherwise ok. This rule never gives a warning, because Montra does not know the "
        "device's capacity. The iowait correlation finding judges whether the activity hurt.",
    ],
    status_guidance={
        "info": "The root disk was busy. Whether that is a problem depends on the device: check its latency and utilisation with iostat, and the iowait correlation finding.",
        "ok": "Disk activity was light. If programs were still slow, the bottleneck is elsewhere or on a device Montra does not measure.",
        "unknown": UNKNOWN_NEEDS_DATA + " Disk I/O is also unknown when the root filesystem has no block device of its own (for example overlay or network filesystems).",
    },
    commands=[
        Command(
            id="iostat-device",
            template="iostat -d -x -y {device} 1 3",
            purpose="Shows extended statistics for one device every second, three times: operations, throughput, latency, queue size and utilisation. -y skips the first report, which would be an average since boot.",
            package="sysstat",
            example_output=(
                "Device            r/s     rkB/s   rrqm/s  %rrqm r_await rareq-sz     w/s     wkB/s   wrqm/s  %wrqm w_await wareq-sz  aqu-sz  %util\n"
                "sda             142.00   1136.00     0.00   0.00   18.42     8.00   61.00   9216.00    12.00  16.44   41.10   151.08    5.12  98.40"
            ),
            output_fields=[
                OutputField(field="r/s / w/s", meaning="Read and write operations per second (IOPS)."),
                OutputField(field="rkB/s / wkB/s", meaning="Kilobytes read and written per second."),
                OutputField(field="r_await / w_await", meaning="Average time in milliseconds a read or write took, including time queued.", look_for="Tens of milliseconds on an SSD, or sharply rising values, mean requests are waiting."),
                OutputField(field="aqu-sz", meaning="Average number of requests queued or in progress.", look_for="Persistently above 1 on a hard disk: requests are queuing."),
                OutputField(field="%util", meaning="Share of time the device had at least one request in progress.", look_for="Near 100% on a hard disk means saturated. SSDs and NVMe serve many requests in parallel, so 100% there does not necessarily mean full."),
            ],
            look_for=[
                "In the example, a hard disk doing only 200 operations per second is at 98% utilisation with 18 to 41 ms latency: it is saturated.",
                "High await with low r/s and w/s: each operation is slow (a failing disk, or a cloud disk at its provisioned limit).",
            ],
            healthy_looks_like="Low await for the device type (a few ms for SSDs) and aqu-sz near 0.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Column names vary between sysstat versions; older versions show await and svctm instead of r_await and w_await. Recent versions add discard and flush columns, left out of the example."),
                SYSSTAT_ON_WSL2,
                EnvironmentNote(environment="virtual-machine", note="Cloud disks often have provisioned IOPS and throughput limits. At the limit, latency rises even though the numbers look modest."),
            ],
        ),
        Command(
            id="diskstats-raw",
            template="grep -w {device} /proc/diskstats",
            purpose="Prints the kernel's raw counters for one device. No extra package is needed: run it twice and compare to see the rate.",
            example_output="   8       0 sda 26081 5782 3724658 57760 12716 15945 1600904 201595 0 54092 274704 819 124 1435968 309 3114 15038",
            output_fields=[
                OutputField(field="Field 4 (26081)", meaning="Reads completed since boot."),
                OutputField(field="Field 6 (3724658)", meaning="Sectors read (512 bytes each)."),
                OutputField(field="Field 8 (12716)", meaning="Writes completed since boot."),
                OutputField(field="Field 10 (1600904)", meaning="Sectors written."),
                OutputField(field="Field 12 (0)", meaning="Requests in progress right now.", look_for="Persistently above 0: requests are outstanding."),
                OutputField(field="Field 13 (54092)", meaning="Milliseconds spent doing I/O; its growth per second gives utilisation."),
            ],
            look_for=["Run it twice a few seconds apart: the change in fields 4 and 8 divided by the seconds elapsed is the IOPS."],
            healthy_looks_like="Requests in progress (field 12) usually 0 or small.",
            environment_notes=[WSL2_VIRTUAL_DISK],
        ),
        Command(
            id="lsblk-devices",
            template="lsblk -o NAME,TYPE,ROTA,SIZE,MOUNTPOINTS",
            purpose="Lists block devices with whether they are rotational (spinning disks) and where they are mounted.",
            example_output=(
                "NAME        TYPE ROTA   SIZE MOUNTPOINTS\n"
                "sda         disk    1   3.6T \n"
                "└─sda1      part    1   3.6T /srv/backup\n"
                "nvme0n1     disk    0 476.9G \n"
                "├─nvme0n1p1 part    0     1G /boot/efi\n"
                "└─nvme0n1p2 part    0 475.9G /"
            ),
            output_fields=[
                OutputField(field="ROTA", meaning="1 for a rotational (spinning) disk, 0 for an SSD or NVMe.", look_for="A busy filesystem on a ROTA 1 device has far less I/O capacity."),
                OutputField(field="MOUNTPOINTS", meaning="Where each partition is mounted."),
            ],
            look_for=["Which physical device holds the filesystem you care about, and what kind of device it is."],
            healthy_looks_like="Not applicable: this identifies the hardware.",
            environment_notes=[WSL2_VIRTUAL_DISK],
        ),
    ],
    terms=[
        Term(term="IOPS", definition="Input/output operations per second: how many separate read or write requests a device completes."),
        Term(term="Throughput", definition="How much data is read or written per second."),
        Term(term="Latency (await)", definition="How long a request takes to complete, including time waiting in the queue."),
    ],
    related=["iowait-and-disk", "iowait", "disk-space"],
)

IOWAIT_AND_DISK = Lesson(
    key="iowait-and-disk",
    version=1,
    title="Linking iowait to the disk",
    category="disk",
    summary="Whether the root disk was busy at the moments the CPUs were waiting for storage.",
    visuals=["correlation-scatter", "io-path"],
    concept=[
        "iowait says the CPUs were waiting for storage, but not which storage. If the root disk's "
        "activity rose and fell together with iowait, the root disk is a likely cause.",
        "The correlation coefficient measures how closely two values move together, from -1 to 1. "
        "Near 1, high iowait and high disk activity happen at the same moments. Near 0, there is no "
        "consistent link. If one of the values never changes, the correlation cannot be calculated.",
        "Correlation is not proof. Both could be driven by something else, such as a backup that "
        "also uses the network. And iowait can come from storage Montra does not measure: another "
        "disk, a network filesystem (NFS, SMB) or swap on a different device. That is why Montra "
        "reports a likely bottleneck, never a confirmed cause.",
    ],
    why_it_matters=[
        "Knowing which device the system waits on decides the fix: a faster or less busy disk, moving "
        "data elsewhere, or finding the process that hammers it. If the root disk was quiet, look "
        "elsewhere before buying faster storage.",
    ],
    how_montra_measures=[
        "The rule only looks further when average iowait reached 10%; otherwise there is no "
        "bottleneck to explain (ok). It then pairs every sample that has both iowait and root-disk "
        "IOPS, and needs at least 10 pairs (otherwise unknown).",
        "It computes the correlation between iowait and IOPS, and compares the average IOPS in "
        "samples with iowait of 10% or more against the others. It reports a likely bottleneck "
        "(warning) if the disk was busy (300 IOPS or 50 MB/s on average), the correlation was 0.5 or "
        "more, or IOPS were at least 1.5 times higher while waiting. Otherwise it reports info: "
        "iowait without matching root-disk activity. Every number used is kept in the finding.",
    ],
    status_guidance={
        "warning": "The root disk was busy while the CPUs waited for storage, so it is a likely bottleneck. Confirm it with per-device statistics (iostat) before acting: this is a correlation, not proof.",
        "info": "The CPUs waited for storage, but the root disk stayed quiet. The waiting most likely comes from storage Montra does not measure: another disk, a network filesystem or swap on another device.",
        "ok": "iowait stayed low, so the CPUs were not held back waiting for storage.",
        "unknown": "There were not enough samples with both iowait and disk I/O to compare them (at least 10 are needed), or iowait itself was missing. This is not a healthy result.",
    },
    commands=[
        Command(
            id="iostat-all-devices",
            template="iostat -d -x -y 1 3",
            purpose="Shows extended statistics for every device at once, to see which one is busy while iowait is high.",
            package="sysstat",
            example_output=(
                "Device            r/s     rkB/s r_await     w/s     wkB/s w_await  aqu-sz  %util\n"
                "nvme0n1          12.00    192.00    0.21    8.00     64.00    0.35    0.00   0.80\n"
                "sda             188.00  24064.00   42.70    3.00     12.00   11.33    8.03  99.20"
            ),
            output_fields=[
                OutputField(field="Device", meaning="Each block device, including disks Montra does not measure."),
                OutputField(field="r_await / w_await", meaning="Average latency per read or write, in milliseconds.", look_for="The device with high latency and high %util is where the waiting happens."),
                OutputField(field="%util", meaning="Share of time the device was busy."),
            ],
            look_for=[
                "In the example, the root NVMe device is idle while sda (a backup disk) is saturated: the iowait comes from sda, which Montra does not measure.",
            ],
            healthy_looks_like="No device with sustained high latency while iowait is high.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="The real output has more columns; the example shows the most useful ones."),
                SYSSTAT_ON_WSL2,
            ],
        ),
        Command(
            id="findmnt-network",
            template="findmnt -t nfs,nfs4,cifs,smb3,9p",
            purpose="Lists mounted network filesystems. Waiting on them also counts as iowait, but no local disk shows it.",
            example_output=(
                "TARGET       SOURCE                  FSTYPE OPTIONS\n"
                "/mnt/shared  files01:/export/shared  nfs4   rw,relatime,vers=4.2,hard,proto=tcp"
            ),
            output_fields=[
                OutputField(field="TARGET", meaning="Where the network filesystem is mounted."),
                OutputField(field="SOURCE", meaning="The server and export it comes from."),
                OutputField(field="OPTIONS", meaning="Mount options. `hard` means programs wait indefinitely if the server stops responding."),
            ],
            look_for=["A network mount in use by the slow programs: a slow or unreachable server shows up as iowait and D-state processes."],
            healthy_looks_like="No output, or network mounts whose servers respond quickly.",
            environment_notes=[
                EnvironmentNote(environment="wsl2", note="Windows drives (/mnt/c and others) are 9p mounts. Programs working on files under /mnt/c are much slower than on the Linux filesystem, and that waiting does not appear on the root disk."),
            ],
        ),
        Command(
            id="lsblk-mapping",
            template="lsblk -o NAME,TYPE,ROTA,SIZE,MOUNTPOINTS",
            purpose="Maps device names from iostat to the filesystems mounted on them, including swap.",
            example_output=(
                "NAME        TYPE ROTA   SIZE MOUNTPOINTS\n"
                "sda         disk    1   3.6T \n"
                "└─sda1      part    1   3.6T /srv/backup\n"
                "nvme0n1     disk    0 476.9G \n"
                "└─nvme0n1p2 part    0 475.9G /"
            ),
            output_fields=[
                OutputField(field="NAME", meaning="Device and partition names, as iostat shows them."),
                OutputField(field="MOUNTPOINTS", meaning="Where each one is mounted; [SWAP] marks swap space."),
            ],
            look_for=["Which filesystem lives on the busy device from iostat."],
            healthy_looks_like="Not applicable: this identifies the layout.",
            environment_notes=[WSL2_VIRTUAL_DISK],
        ),
    ],
    terms=[
        Term(term="Correlation coefficient", definition="A number from -1 to 1 describing how consistently two measurements rise and fall together."),
        Term(term="Network filesystem", definition="Files stored on another machine and accessed over the network, such as NFS or SMB."),
    ],
    related=["iowait", "disk-io"],
)

# Version 2 corrects the findmnt-network command: waits on a network or shared filesystem do not
# always count as iowait (9p waits do not on 6.x and older kernels, which includes WSL2's
# kernels at the time of writing). Everything else is unchanged; v1 stays as it was.
_FINDMNT_V1 = next(command for command in IOWAIT_AND_DISK.commands if command.id == "findmnt-network")
FINDMNT_NETWORK_V2 = Command(
    **{
        **{field: getattr(_FINDMNT_V1, field) for field in Command.model_fields},
        "purpose": (
            "Lists mounted network and shared filesystems. No local disk shows waits on them, and "
            "whether those waits count as iowait depends on the filesystem and the kernel."
        ),
        "look_for": [
            "A network mount in use by the slow programs: a slow or unreachable server shows up as D-state processes, and for NFS usually as iowait too.",
            "`9p` mounts: on 6.x and older kernels their waits are not counted as iowait, so they can slow programs and raise the load average without raising iowait.",
        ],
        "environment_notes": [
            EnvironmentNote(environment="wsl2", note="Windows drives (/mnt/c and others) are 9p mounts. Programs working on files under /mnt/c are much slower than on the Linux filesystem. That waiting does not appear on the root disk, and on WSL2's 6.x kernels it is not counted as iowait either."),
        ],
    }
)
IOWAIT_AND_DISK_V2 = Lesson(
    **{
        **{field: getattr(IOWAIT_AND_DISK, field) for field in Lesson.model_fields},
        "version": 2,
        "commands": [
            FINDMNT_NETWORK_V2 if command.id == "findmnt-network" else command for command in IOWAIT_AND_DISK.commands
        ],
    }
)

# Version 3 stops listing SMB with NFS as a source of iowait: NFS waits usually count as iowait,
# but that is not established for SMB (cifs) waits. Everything else is as in version 2.
_SMB_CLAIM = "disk, a network filesystem (NFS, SMB) or swap on a different device. That is why Montra "
assert sum(_SMB_CLAIM in text for text in IOWAIT_AND_DISK_V2.concept) == 1
IOWAIT_AND_DISK_V3 = Lesson(
    **{
        **{field: getattr(IOWAIT_AND_DISK_V2, field) for field in Lesson.model_fields},
        "version": 3,
        "concept": [
            text.replace(
                "a network filesystem (NFS, SMB)",
                "a network filesystem such as NFS (SMB waits may not be counted as iowait)",
            )
            for text in IOWAIT_AND_DISK_V2.concept
        ],
    }
)

LESSONS = (DISK_SPACE, INODES, DISK_IO, IOWAIT_AND_DISK, IOWAIT_AND_DISK_V2, IOWAIT_AND_DISK_V3)
