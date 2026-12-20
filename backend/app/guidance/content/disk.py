"""Guidance for disk findings: space, inodes, I/O activity and the iowait correlation.

Capacity and performance are different problems and the guides keep them apart. Space and inodes
are about how much the root filesystem can still hold; I/O activity and the correlation are about
how hard the device under it worked and whether the CPUs waited for it. Montra measures only the
filesystem holding `/` and the block device behind it, so each guide says what that leaves out:
other mounts, network and shared filesystems, container volumes and, on WSL2, the Windows drive.
"""

from app.guidance.content.evidence import (
    AGENT_RUNNING_STEP,
    COMMANDS_SHOW_NOW,
    COVERAGE,
    OLDER_AGENT,
    RUN_CURRENT_AGENT,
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

DF_SPACE = CommandRef(lesson="disk-space", command="df-space")
DU_LARGEST = CommandRef(lesson="disk-space", command="du-largest")
LSOF_DELETED = CommandRef(lesson="disk-space", command="lsof-deleted")
DF_INODES = CommandRef(lesson="inodes", command="df-inodes")
DU_INODES = CommandRef(lesson="inodes", command="du-inodes")
IOSTAT_DEVICE = CommandRef(lesson="disk-io", command="iostat-device")
LSBLK_DEVICES = CommandRef(lesson="disk-io", command="lsblk-devices")
IOSTAT_ALL = CommandRef(lesson="iowait-and-disk", command="iostat-all-devices")
FINDMNT_NETWORK = CommandRef(lesson="iowait-and-disk", command="findmnt-network")
LSBLK_MAPPING = CommandRef(lesson="iowait-and-disk", command="lsblk-mapping")
PIDSTAT_IO = CommandRef(lesson="iowait", command="pidstat-io")
PSI_IO = CommandRef(lesson="iowait", command="psi-io")

FILESYSTEM = TermRef(lesson="disk-space", term="Filesystem")
RESERVED = TermRef(lesson="disk-space", term="Reserved blocks")
INODE = TermRef(lesson="inodes", term="Inode")
IOPS = TermRef(lesson="disk-io", term="IOPS")
THROUGHPUT = TermRef(lesson="disk-io", term="Throughput")
LATENCY = TermRef(lesson="disk-io", term="Latency (await)")
CORRELATION = TermRef(lesson="iowait-and-disk", term="Correlation coefficient")
NETWORK_FS = TermRef(lesson="iowait-and-disk", term="Network filesystem")
IOWAIT = TermRef(lesson="iowait", term="iowait")
IO_PRESSURE = TermRef(lesson="iowait", term="I/O pressure")

# --- Shared explanations -------------------------------------------------------------------

ONLY_ROOT_FILESYSTEM = (
    "Montra watches only the filesystem holding `/`. Other mounts, such as /home or /var on their "
    "own partitions, a data disk, a container's volumes or, on WSL2, Windows drives under /mnt, "
    "can fill up without showing in this finding."
)
FILESYSTEM_IS_NOT_DISK = (
    "A filesystem's size is not the disk's size. A disk can hold several partitions, a partition "
    "or logical volume can be larger than the filesystem on it, and part of a disk can be left "
    "unallocated. `df` shows the filesystem; `lsblk` shows the devices beneath it."
)
WSL2_VIRTUAL_DISK = (
    "On WSL2, `/` lives in a virtual disk file on a Windows drive. `df` shows the virtual disk's "
    "maximum size, which can be far more than the Windows drive has free, so the Windows drive "
    "can fill up first. By default, deleting files inside Linux does not shrink that file on "
    "Windows."
)
CONTAINER_OVERLAY = (
    "Inside a container, `/` is usually an overlay filesystem, and what `df` reports for it "
    "depends on how container storage is set up. With the common overlay2 driver and no size "
    "limit, it usually shows the host filesystem holding the container's writable layer, shared "
    "with images and other containers. A per-container size quota, such as overlay2 on XFS with "
    "project quotas, another storage driver such as btrfs, ZFS or devicemapper, or a rootless "
    "setup can report a different size and free space. Volumes mounted into the container are "
    "separate filesystems and are not measured here."
)
SPACE_IS_NOT_PERFORMANCE = (
    "A full filesystem is a capacity problem, not a speed problem: it makes writes fail, not "
    "slow. Disk activity and latency are in the disk I/O and iowait findings."
)
ROOT_DEVICE_ONLY = (
    "Montra measures the block device holding `/`: often a partition such as `nvme0n1p2`, or a "
    "mapper device such as `dm-0` for LVM or encryption, rather than the whole disk. Other "
    "partitions and disks, network filesystems and container volumes are not included, even when "
    "they share the same physical disk."
)
UNKNOWN_CAPACITY = (
    "Montra does not know what the device can handle. The same numbers can be light for an NVMe "
    "SSD and the limit for a spinning disk or a cloud volume with provisioned limits, so latency "
    "and queueing, not volume, show whether the device was struggling."
)
UTIL_IS_NOT_SATURATION = (
    "High `%util` alone does not prove a bottleneck. It is the share of time at least one request "
    "was in progress: SSDs, NVMe drives and many virtual disks serve many requests at once, so "
    "they can show 100% with room to spare. Rising await and a growing queue are better signs."
)
WRITES_ARE_DELAYED = (
    "Writes usually land in the page cache first and reach the disk later, so write activity can "
    "appear after the program that caused it has finished."
)
NINE_P_NOT_IOWAIT = (
    "On WSL2, Windows drives such as `/mnt/c` are `9p` mounts. Waits on them do not touch the "
    "root disk, and on WSL2's 6.x kernels they are not counted as iowait either, so they explain "
    "slowness and a raised load average rather than iowait."
)
LISTS_ARE_NOW = (
    "`du`, `lsof` and process lists show the machine as it is now. Files deleted or processes "
    "ended since the window will not appear."
)

# --- Shared steps ----------------------------------------------------------------------------

CHECK_SPACE_NOW = Step(
    id="space-now",
    command=DF_SPACE,
    why="Shows how full the filesystem is now and what it is: the Filesystem column names the device, or `overlay` inside a container.",
    readings=[
        Reading(
            if_you_see="Use% about the same as the finding, or higher.",
            it_could_mean="Nothing has been freed since the window, and space is still running out.",
            next="Find what is using the space.",
        ),
        Reading(
            if_you_see="Use% much lower than the finding.",
            it_could_mean="Space was freed since the window, for example by a clean-up job or log rotation. Check that it does not refill.",
        ),
        Reading(
            if_you_see="`overlay` as the Filesystem.",
            it_could_mean="This is a container's layered filesystem. Its space is often shared with the host's images and other containers, unless the container has its own size quota or a different storage driver.",
        ),
    ],
)

LARGEST_DIRECTORIES = Step(
    id="largest-directories",
    command=DU_LARGEST,
    why="Shows which directories hold the space, so you know what grew before deciding what to remove.",
    readings=[
        Reading(
            if_you_see="One directory much larger than the rest, such as /var.",
            it_could_mean="That is where the space went. Run the command on that directory to narrow it down.",
            next="Repeat on the largest directory until you reach the files.",
        ),
        Reading(
            if_you_see="Directory sizes that add up to much less than `df` reports as used.",
            it_could_mean="Space is held by files that were deleted while still open, or hidden under another mount.",
            next="Look for deleted files still held open.",
        ),
    ],
)

DELETED_BUT_OPEN = Step(
    id="deleted-but-open",
    command=LSOF_DELETED,
    why="Finds space held by files that were deleted while a process still has them open, which `du` cannot see.",
    readings=[
        Reading(
            if_you_see="Large files marked `(deleted)`.",
            it_could_mean="That space only comes back when the process closes the file or restarts. A log deleted instead of rotated is a common case.",
        ),
        Reading(
            if_you_see="No output, or only small files.",
            it_could_mean="Deleted files are not what holds the space.",
        ),
    ],
)

FILESYSTEM_VS_DEVICE = Step(
    id="filesystem-vs-device",
    command=LSBLK_DEVICES,
    why="Shows the devices beneath the filesystem, to compare the filesystem's size with the disk or partition holding it.",
    readings=[
        Reading(
            if_you_see="The partition or volume under `/` is clearly larger than the Size `df` reports.",
            it_could_mean="The filesystem does not use all of its device, so it could be grown without a new disk.",
        ),
        Reading(
            if_you_see="The disk has more space than its partitions use.",
            it_could_mean="Part of the disk is unallocated. Using it means growing a partition or volume, then the filesystem.",
        ),
        Reading(
            if_you_see="On WSL2, a disk such as `sdd` with a very large SIZE.",
            it_could_mean="That is the virtual disk's maximum. The free space on the Windows drive that holds it is what limits you.",
        ),
    ],
)

DEVICE_NOW = Step(
    id="device-now",
    command=IOSTAT_DEVICE,
    why="Shows the root device's latency, queue and utilisation now, which tell busy from struggling. Montra's numbers only show how much it did.",
    readings=[
        Reading(
            if_you_see="`r_await` or `w_await` far above the device's usual level, and `aqu-sz` above 1.",
            it_could_mean="Requests are queuing: the device is a bottleneck now.",
            next="Find which processes do the I/O.",
        ),
        Reading(
            if_you_see="High `%util` with low await and a short queue.",
            it_could_mean="The device is busy but keeping up. On an SSD or NVMe drive that is usually fine.",
        ),
        Reading(
            if_you_see="High await with few operations.",
            it_could_mean="Each request is slow: a failing disk, a cloud volume at its limit, or on WSL2 a busy Windows drive.",
        ),
    ],
)

IO_PROCESSES = Step(
    id="io-processes",
    command=PIDSTAT_IO,
    why="Shows which processes read and write the most now, and which wait longest for their I/O.",
    readings=[
        Reading(
            if_you_see="One process with far more `kB_rd/s` or `kB_wr/s` than the rest.",
            it_could_mean="It does most of the I/O now. Check whether that is expected, such as a backup, copy, build or database.",
        ),
        Reading(
            if_you_see="High `iodelay` with little reading or writing.",
            it_could_mean="The process waits a long time for small amounts of I/O: the storage is slow rather than busy.",
        ),
    ],
)

DEVICE_KIND = Step(
    id="device-kind",
    command=LSBLK_DEVICES,
    why="Shows what kind of device holds `/`, which decides how much I/O it can take.",
    readings=[
        Reading(
            if_you_see="ROTA 1 for the root device on a physical machine.",
            it_could_mean="A spinning disk: a few hundred operations per second can already be its limit.",
        ),
        Reading(
            if_you_see="ROTA 0, such as an NVMe device.",
            it_could_mean="An SSD: it handles far more operations, so the same numbers mean much less load.",
        ),
        Reading(
            if_you_see="On WSL2 or a virtual machine, any ROTA value.",
            it_could_mean="A virtual disk. ROTA does not describe the storage beneath it, which is shared with the host.",
        ),
    ],
)

# --- disk.space ------------------------------------------------------------------------------

SPACE_MEASURED = [
    "disk_usage_percent.latest",
    "disk_free_gb.latest",
    "disk_used_gb.growth_per_hour",
    "disk_free_gb.hours_to_full",
]

GROWING_DATA = Hypothesis(
    statement="Data that grows with use filled it: logs, a database, caches, container images or backups kept on the same filesystem.",
    confirm=["`du` shows one directory, such as /var/log, /var/lib or a data directory, much larger than expected."],
    rule_out=["The largest directories are the size they normally are."],
)
DELETED_OPEN_FILES = Hypothesis(
    statement="Files were deleted while a process still had them open, so their space was never returned.",
    confirm=["`lsof +L1` lists large files marked `(deleted)`, and `du` totals are well below what `df` reports as used."],
    rule_out=["`lsof +L1` shows no large deleted files."],
)
ONE_OFF_FILES = Hypothesis(
    statement="A one-off large file was written: a database dump, a core dump, a download or a copy of a disk image.",
    confirm=["`du` leads to a few very large files that do not belong to the normal workload."],
    rule_out=["The space is spread over many files that grow steadily."],
)
SHARED_LAYER = Hypothesis(
    statement="The agent runs in a container, and the host's storage for images and container layers is what is filling up.",
    confirm=["`df` shows `overlay` for `/` inside the container, with the size of the host filesystem that holds container storage."],
    rule_out=[
        "`df` shows a real device, such as `/dev/sda1`, for `/`.",
        "The container has its own storage quota, so `df` shows the container's own size rather than the host's.",
    ],
)

FIND_WHAT_GREW = Action(
    id="find-what-grew",
    title="Find what used the space before removing anything",
    kind="advice",
    when="Before deleting or moving any files.",
    why_it_helps="Knowing whether the space went to logs, data, a one-off file or deleted-but-open files decides what is safe to remove and what would only refill.",
    verify_commands=[DU_LARGEST, LSOF_DELETED],
    verify=["You can name the directories or processes holding most of the space."],
)
RELEASE_DELETED_FILES = Action(
    id="release-deleted-files",
    title="Make a process let go of large deleted files",
    kind="disruptive",
    when="`lsof +L1` shows large deleted files held open, and you know which service owns the process.",
    why_it_helps="The space returns as soon as the process closes the files: when it reopens its logs or restarts.",
    prerequisites=[
        "Identify the service behind the process, and check whether it can reopen its log files without a restart.",
        "Agree the timing of any restart with whoever depends on the service.",
    ],
    risks=["A restart interrupts the service and can lose work that was in progress."],
    side_effects=["If the files were deleted by hand instead of rotated, the same problem returns unless log rotation is fixed."],
    verify_commands=[LSOF_DELETED, DF_SPACE],
    verify=["The deleted files no longer appear in `lsof +L1`, and `df` shows the space back."],
)
REMOVE_DATA = Action(
    id="remove-or-move-data",
    title="Remove, compress or move data you have identified",
    kind="disruptive",
    when="You have found specific files or directories that are safe to remove, compress or move, such as old logs, caches, dumps or unused images.",
    why_it_helps="It frees space directly. Deleted data cannot be recovered, so this is the last step, not the first.",
    prerequisites=[
        "Confirm with the owner of the data that it is no longer needed, or that a copy exists elsewhere.",
        "Prefer the tool that owns the data, such as log rotation, the package manager's clean-up or the container engine's prune, to deleting files by hand.",
        "Check that no running process still has the files open, or the space will not return.",
    ],
    risks=[
        "Deleting the wrong files can break a service or lose data permanently.",
        "Deleting a log file that is still open frees no space until the process closes it.",
    ],
    side_effects=["Removed caches are rebuilt when next needed, which costs time and I/O."],
    verify_commands=[DF_SPACE],
    verify=["`df` shows the space freed, and the next investigation shows usage below the warning level."],
)
GROW_FILESYSTEM = Action(
    id="grow-filesystem",
    title="Plan more space for this filesystem",
    kind="advice",
    when="The space is used by data that has to stay, and the growth rate will fill what is left.",
    why_it_helps="Growing the filesystem, adding a disk for the growing data, or moving that data to its own filesystem gives lasting room.",
    prerequisites=[
        "Check with `lsblk` whether the device already has unused space, or whether a new or larger disk is needed.",
        "Have a backup before resizing partitions or filesystems.",
    ],
    risks=["Resizing partitions and filesystems can lose data if interrupted or done on the wrong device."],
    side_effects=["On WSL2, a larger virtual disk still depends on free space on the Windows drive that holds it."],
    verify=["Later investigations show usage below the warning level, with a time until full that is comfortably long."],
)
LIMIT_GROWTH = Action(
    id="limit-growth",
    title="Put limits on what keeps growing",
    kind="advice",
    when="Logs, caches, backups or images grow without anything removing old ones.",
    why_it_helps="Rotation and retention settings, such as how many logs or backups to keep, stop the same data from filling the disk again.",
    verify=["Over the following days the growth rate falls, and usage stays level."],
)

ALMOST_FULL = Variant(
    id="almost-full",
    when=Condition(statuses=["critical"]),
    understand=Understand(
        meaning=[
            "The root filesystem was at or above the critical level in the latest sample: very little space is left.",
            "When it fills up, writes fail: logs stop, databases refuse changes and some services will not start. Freeing space is urgent.",
        ],
        measured=SPACE_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Use% is measured against the space ordinary programs can use. On ext4, a reserve "
            "for root means root processes can still write a little after others cannot.",
            FILESYSTEM_IS_NOT_DISK,
            SPACE_IS_NOT_PERFORMANCE,
        ],
        terms=[FILESYSTEM, RESERVED],
        lessons=["disk-space", "inodes"],
        related_findings=["disk.inodes"],
    ),
    investigate=[CHECK_SPACE_NOW, LARGEST_DIRECTORIES, DELETED_BUT_OPEN, FILESYSTEM_VS_DEVICE],
    interpret=Interpret(
        hypotheses=[GROWING_DATA, DELETED_OPEN_FILES, ONE_OFF_FILES, SHARED_LAYER],
        limitations=[
            "The status comes from the latest sample. The growth rate and time until full are a straight-line projection, shown only for windows of 30 minutes or more.",
            ONLY_ROOT_FILESYSTEM,
            WSL2_VIRTUAL_DISK,
            LISTS_ARE_NOW,
        ],
    ),
    resolve=Resolve(
        summary=(
            "Free space soon, but find what used it first: removing the wrong files is worse than "
            "a full disk, and data that keeps growing will refill whatever you free."
        ),
        actions=[FIND_WHAT_GREW, RELEASE_DELETED_FILES, REMOVE_DATA, GROW_FILESYSTEM],
    ),
)

FILLING_UP = Variant(
    id="filling-up",
    when=Condition(statuses=["warning"]),
    understand=Understand(
        meaning=[
            "The root filesystem was above the warning level in the latest sample.",
            "Nothing fails yet. How urgent it is depends on how fast it is growing, shown as the growth rate and time until full when the window was long enough.",
        ],
        measured=SPACE_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Growth matters as much as the level. The time until full is free space divided by "
            "the window's growth rate: a projection, not a forecast, because real growth is rarely "
            "steady.",
            FILESYSTEM_IS_NOT_DISK,
            SPACE_IS_NOT_PERFORMANCE,
        ],
        terms=[FILESYSTEM, RESERVED],
        lessons=["disk-space"],
        related_findings=["disk.inodes"],
    ),
    investigate=[CHECK_SPACE_NOW, LARGEST_DIRECTORIES, DELETED_BUT_OPEN, FILESYSTEM_VS_DEVICE],
    interpret=Interpret(
        hypotheses=[GROWING_DATA, DELETED_OPEN_FILES, ONE_OFF_FILES, SHARED_LAYER],
        limitations=[ONLY_ROOT_FILESYSTEM, WSL2_VIRTUAL_DISK, CONTAINER_OVERLAY, LISTS_ARE_NOW],
    ),
    resolve=Resolve(
        summary="There is time to plan. Find what is growing and decide whether to limit it, clean it up or give it more room.",
        actions=[FIND_WHAT_GREW, LIMIT_GROWTH, REMOVE_DATA, GROW_FILESYSTEM],
    ),
)

SPACE_SUFFICIENT = Variant(
    id="space-sufficient",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "The root filesystem had enough free space in the latest sample.",
            "If a growth rate is shown, the time until full says whether that will last.",
        ],
        measured=["disk_usage_percent.latest", "disk_free_gb.latest", "disk_used_gb.growth_per_hour", "disk_free_gb.hours_to_full"],
    ),
    learn=Learn(
        focus=[ONLY_ROOT_FILESYSTEM],
        terms=[FILESYSTEM],
        lessons=["disk-space"],
    ),
    interpret=Interpret(limitations=[WSL2_VIRTUAL_DISK, CONTAINER_OVERLAY]),
    resolve=Resolve(summary="Nothing to fix."),
)

DISK_SPACE = FindingGuide(
    rule_id="disk.space",
    rule_versions=[1],
    version=1,
    statuses=["critical", "warning", "ok", "unknown"],
    variants=[
        ALMOST_FULL,
        FILLING_UP,
        SPACE_SUFFICIENT,
        not_enough_data(
            what="disk usage",
            judge="how full the filesystem was",
            lesson="disk-space",
            source="every-snapshot",
        ),
    ],
)

# --- disk.inodes -----------------------------------------------------------------------------

INODES_MEASURED = ["disk_inodes_usage_percent.latest", "disk_inodes_used.latest", "disk_inodes_total.latest"]

INODES_NOW = Step(
    id="inodes-now",
    command=DF_INODES,
    why="Shows inode use now, to compare with how full the space is.",
    readings=[
        Reading(
            if_you_see="IUse% high while Use% from `df -h` is much lower.",
            it_could_mean="Many small files: the filesystem runs out of file records before it runs out of space.",
            next="Find which directory holds the files.",
        ),
        Reading(
            if_you_see="IUse% much lower than the finding.",
            it_could_mean="Files were removed since the window, for example by a clean-up job. Check whether they come back.",
        ),
    ],
)

MOST_FILES = Step(
    id="most-files",
    command=DU_INODES,
    why="Counts files per directory, which points to whatever creates them.",
    readings=[
        Reading(
            if_you_see="One directory holding most of the inodes.",
            it_could_mean="That is where the files accumulate. Run the command on it to narrow it down to a cache, session, queue or build directory.",
        ),
        Reading(
            if_you_see="Counts spread evenly across directories.",
            it_could_mean="No single culprit: the filesystem was created with too few inodes for this kind of use.",
        ),
    ],
)

RUNNING_OUT_OF_INODES = Variant(
    id="running-out-of-inodes",
    when=Condition(statuses=["warning", "critical"]),
    understand=Understand(
        meaning=[
            "Most of the root filesystem's inodes were in use in the latest sample.",
            "Every file and directory needs one. When none are left, creating files fails with No space left on device, even if plenty of space remains.",
        ],
        measured=INODES_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Inodes and space run out independently. Freeing large files does nothing for inodes; "
            "only removing files does, and the fewer, larger files you remove, the less it helps.",
            "On ext4 the number of inodes is fixed when the filesystem is created, so it cannot be "
            "raised later without recreating the filesystem.",
        ],
        terms=[INODE, FILESYSTEM],
        lessons=["inodes", "disk-space"],
        related_findings=["disk.space"],
    ),
    investigate=[INODES_NOW, MOST_FILES],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="A program creates small files and never removes them: session files, cache entries, temporary files or a mail queue.",
                confirm=["`du --inodes` leads to one directory with millions of files of the same kind."],
                rule_out=["No directory holds an unusual number of files."],
            ),
            Hypothesis(
                statement="Build artefacts, package caches or container image layers have accumulated.",
                confirm=["Most inodes are under a build, cache or container storage directory such as /var/lib/docker."],
                rule_out=["Those directories hold few files."],
            ),
            Hypothesis(
                statement="The filesystem was created with fewer inodes than this use needs.",
                confirm=["Files are spread across many directories, all expected, and their count matches the workload."],
                rule_out=["One directory holds an unexpected pile of files."],
            ),
        ],
        limitations=[ONLY_ROOT_FILESYSTEM, LISTS_ARE_NOW],
    ),
    resolve=Resolve(
        summary="Find what creates the files and stop the pile growing; removing large files will not help.",
        actions=[
            Action(
                id="find-file-piles",
                title="Find the directory where files accumulate",
                kind="advice",
                when="Before removing anything.",
                why_it_helps="Inode exhaustion usually comes from one directory, and the program that writes there is what needs fixing.",
                verify_commands=[DU_INODES],
                verify=["You can name the directory and the program that creates its files."],
            ),
            Action(
                id="remove-small-files",
                title="Remove files you have confirmed are no longer needed",
                kind="disruptive",
                when="You have found a directory of stale files, such as expired sessions, old cache entries or temporary files, that is safe to clear.",
                why_it_helps="Each removed file returns an inode at once.",
                prerequisites=[
                    "Confirm with the program's owner that the files are no longer needed and that the program copes with them disappearing.",
                    "Prefer the program's own clean-up, such as a cache or queue command, to deleting files by hand.",
                ],
                risks=["Removing files a program still uses, such as active sessions or queued mail, loses that work."],
                side_effects=["Deleting millions of files takes time and adds a lot of disk I/O while it runs."],
                verify_commands=[DF_INODES],
                verify=["`df -i` shows IUse% well below the warning level."],
            ),
            Action(
                id="clean-up-regularly",
                title="Make whatever creates the files remove old ones",
                kind="advice",
                when="One program or job keeps creating small files without removing them.",
                why_it_helps="An expiry or retention setting, or a scheduled clean-up, stops the pile from coming back.",
                verify=["Later investigations show inode usage level or falling."],
            ),
            Action(
                id="plan-more-inodes",
                title="Plan a filesystem with more inodes for this use",
                kind="advice",
                when="The files are all needed and the filesystem simply has too few inodes for them.",
                why_it_helps="A filesystem created with more inodes, or one that allocates them as needed such as XFS, or moving the small files to their own filesystem, removes the limit.",
                prerequisites=["Recreating a filesystem erases it: the data has to be copied off and back, from a verified backup."],
                risks=["Moving or recreating filesystems can lose data if done on the wrong device or without a backup."],
                side_effects=["The services using the data are unavailable while it is moved."],
                verify=["The new filesystem shows inode usage well below the warning level."],
            ),
        ],
    ),
)

INODES_SUFFICIENT = Variant(
    id="inodes-sufficient",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=["Plenty of inodes remained on the root filesystem for new files."],
        measured=INODES_MEASURED,
    ),
    learn=Learn(
        focus=["Inodes and space are separate limits: this finding says nothing about free space, which is in the disk space finding."],
        terms=[INODE],
        lessons=["inodes"],
        related_findings=["disk.space"],
    ),
    interpret=Interpret(limitations=[ONLY_ROOT_FILESYSTEM]),
    resolve=Resolve(summary="Nothing to fix."),
)

DISK_INODES = FindingGuide(
    rule_id="disk.inodes",
    rule_versions=[1],
    version=1,
    statuses=["critical", "warning", "ok", "unknown"],
    variants=[
        RUNNING_OUT_OF_INODES,
        INODES_SUFFICIENT,
        not_enough_data(
            what="inode",
            judge="how many files the filesystem could still hold",
            lesson="inodes",
            source="newer-metric",
            coverage_line="inode usage",
            cannot_provide=Hypothesis(
                statement="The filesystem does not report inode counts. That is common for btrfs and many network or FUSE filesystems, which allocate inodes as they go.",
                confirm=[
                    "The finding's summary says the filesystem does not report inode counts.",
                    "The agent's own report shows `N/A` for inodes while it reports disk space.",
                ],
                rule_out=["The agent's own report shows inode numbers for this filesystem."],
            ),
            focus=(
                "If the filesystem does not report inode counts, this finding stays unknown on this "
                "machine for good. That is expected, not a fault: such filesystems do not run out of "
                "inodes the way ext4 can."
            ),
        ),
    ],
)

# --- disk.io_activity ------------------------------------------------------------------------

IO_MEASURED = ["disk_mb_s.mean", "disk_mb_s.p95", "disk_iops.mean", "disk_io.read_share"]

EXPECTED_JOB = Hypothesis(
    statement="Expected work did the I/O: a backup, copy, package update, build, indexing or database maintenance.",
    confirm=["The activity on the chart lines up with when a known job runs, or `pidstat -d` shows that job doing the I/O when it runs again."],
    rule_out=["The activity continues outside any known job's times."],
)
SWAPPING_IO = Hypothesis(
    statement="Part of the I/O was swapping, if swap lives on the root device.",
    confirm=["The swap finding for the same window shows swap-in or swap-out, and `lsblk` shows swap on the same device as `/`."],
    rule_out=["The swap finding shows no swap activity."],
)
DATABASE_IO = Hypothesis(
    statement="A database or similar service read or wrote many small blocks scattered across the disk.",
    confirm=["`pidstat -d` shows the service doing most of the I/O, with many operations but modest throughput."],
    rule_out=["The I/O is mostly large sequential transfers."],
)

FIND_IO_SOURCE = Action(
    id="find-io-source",
    title="Find out which work does the I/O",
    kind="advice",
    when="The activity is not explained by a job you already know about.",
    why_it_helps="Knowing what does the I/O tells you whether it is expected, can be moved to a quieter time, or needs looking at.",
    verify_commands=[PIDSTAT_IO],
    verify=["You can name the processes or jobs behind the activity."],
)
CHECK_IT_HURT = Action(
    id="check-whether-it-hurt",
    title="Check whether the activity slowed anything down",
    kind="advice",
    when="Before treating heavy I/O as a problem.",
    why_it_helps="Volume alone is not harm. The iowait correlation finding and the device's latency show whether programs had to wait.",
    verify_commands=[IOSTAT_DEVICE, PSI_IO],
    verify=["The iowait correlation finding for the same window, and await in `iostat`, show whether the disk held work back."],
)

LARGE_TRANSFERS = Variant(
    id="large-transfers",
    when=Condition(statuses=["info"], checks={"disk_io.mean_mb_s": "met", "disk_io.mean_iops": "not_met"}),
    understand=Understand(
        meaning=[
            "The root device moved a lot of data, in relatively few, large requests.",
            "That pattern fits copies, backups, large file writes or streaming reads. Whether it was too much depends on the device, which Montra does not know.",
        ],
        measured=IO_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Throughput is how much data moves; IOPS is how many requests carry it. Large "
            "sequential transfers need bandwidth more than fast random access.",
            UNKNOWN_CAPACITY,
        ],
        terms=[THROUGHPUT, IOPS, LATENCY],
        lessons=["disk-io", "iowait-and-disk"],
        related_findings=["disk.iowait_correlation", "cpu.iowait", "memory.swap"],
    ),
    investigate=[IO_PROCESSES, DEVICE_NOW, DEVICE_KIND],
    interpret=Interpret(
        hypotheses=[EXPECTED_JOB, SWAPPING_IO],
        limitations=[ROOT_DEVICE_ONLY, WRITES_ARE_DELAYED, UTIL_IS_NOT_SATURATION, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Heavy I/O is not a fault by itself. Find what did it, and check whether it slowed anything down.",
        actions=[FIND_IO_SOURCE, CHECK_IT_HURT],
    ),
)

MANY_OPERATIONS = Variant(
    id="many-operations",
    when=Condition(statuses=["info"], checks={"disk_io.mean_iops": "met", "disk_io.mean_mb_s": "not_met"}),
    understand=Understand(
        meaning=[
            "The root device handled many separate requests, each moving little data.",
            "That pattern fits databases, package installs, file indexing and anything touching many small files. It loads a spinning disk far more than an SSD.",
        ],
        measured=IO_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Many small requests stress a device's random access, not its bandwidth. A spinning "
            "disk manages a few hundred per second; an NVMe SSD manages hundreds of thousands.",
            UNKNOWN_CAPACITY,
        ],
        terms=[IOPS, THROUGHPUT, LATENCY],
        lessons=["disk-io", "iowait-and-disk"],
        related_findings=["disk.iowait_correlation", "cpu.iowait", "memory.swap"],
    ),
    investigate=[IO_PROCESSES, DEVICE_NOW, DEVICE_KIND],
    interpret=Interpret(
        hypotheses=[DATABASE_IO, EXPECTED_JOB, SWAPPING_IO],
        limitations=[ROOT_DEVICE_ONLY, UTIL_IS_NOT_SATURATION, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Heavy I/O is not a fault by itself. Find what did it, and check whether it slowed anything down.",
        actions=[FIND_IO_SOURCE, CHECK_IT_HURT],
    ),
)

HEAVY_IO = Variant(
    id="heavy-io",
    when=Condition(statuses=["info"]),
    understand=Understand(
        meaning=[
            "The root device was busy: on average it moved a lot of data, handled many requests, or both.",
            "Montra reports this as information, not a problem, because it does not know how much the device can take.",
        ],
        measured=IO_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Throughput, operations and latency are three different things. Montra measures the "
            "first two; latency and queueing, from `iostat`, show whether the device kept up.",
            UNKNOWN_CAPACITY,
        ],
        terms=[THROUGHPUT, IOPS, LATENCY],
        lessons=["disk-io", "iowait-and-disk"],
        related_findings=["disk.iowait_correlation", "cpu.iowait", "memory.swap"],
    ),
    investigate=[IO_PROCESSES, DEVICE_NOW, DEVICE_KIND],
    interpret=Interpret(
        hypotheses=[EXPECTED_JOB, DATABASE_IO, SWAPPING_IO],
        limitations=[ROOT_DEVICE_ONLY, WRITES_ARE_DELAYED, UTIL_IS_NOT_SATURATION, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Heavy I/O is not a fault by itself. Find what did it, and check whether it slowed anything down.",
        actions=[FIND_IO_SOURCE, CHECK_IT_HURT],
    ),
)

LIGHT_IO = Variant(
    id="light-io",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "The root device was lightly used.",
            "If programs were still slow, the bottleneck was elsewhere, or on storage Montra does not measure.",
        ],
        measured=["disk_mb_s.mean", "disk_mb_s.max", "disk_iops.mean", "disk_iops.max"],
    ),
    learn=Learn(
        focus=[
            ROOT_DEVICE_ONLY,
            "Light activity is not the same as fast storage: a slow device can show few requests "
            "and still make programs wait. The iowait and correlation findings cover that.",
        ],
        terms=[THROUGHPUT, IOPS],
        lessons=["disk-io"],
        related_findings=["disk.iowait_correlation"],
    ),
    resolve=Resolve(summary="Nothing to fix."),
)

DEVICE_NOT_FOUND = Hypothesis(
    statement="The agent could not identify the block device behind the root filesystem, for example inside a container or on an overlay filesystem.",
    confirm=["The agent's own report shows `Device: N/A` in its Disk section."],
    rule_out=["The agent's own report names a device, such as `sda` or `nvme0n1`, for the root filesystem."],
)

DISK_IO_ACTIVITY = FindingGuide(
    rule_id="disk.io_activity",
    rule_versions=[1],
    version=1,
    statuses=["info", "ok", "unknown"],
    variants=[
        LARGE_TRANSFERS,
        MANY_OPERATIONS,
        HEAVY_IO,
        LIGHT_IO,
        not_enough_data(
            what="disk I/O",
            judge="how busy the root disk was",
            lesson="disk-io",
            source="newer-metric",
            coverage_line="disk I/O",
            cannot_provide=DEVICE_NOT_FOUND,
        ),
    ],
)

# --- disk.iowait_correlation -----------------------------------------------------------------

CORRELATION_MEASURED = [
    "cpu_iowait_percent.mean",
    "correlation.coefficient",
    "disk_iops.mean_when_iowait_high",
    "disk_iops.mean_when_iowait_low",
]
CORRELATION_IS_NOT_CAUSE = (
    "Moving together is not proof. A backup that reads the root disk and also waits on a network "
    "share would raise both at once. Per-device latency is what confirms where tasks waited."
)

OTHER_DEVICES = Step(
    id="other-devices",
    command=IOSTAT_ALL,
    why="Shows every device side by side, including ones Montra does not measure, so you can see which one is slow when iowait is high.",
    readings=[
        Reading(
            if_you_see="The root device with the highest await and `%util`.",
            it_could_mean="The root device is where tasks wait now, which supports the finding.",
        ),
        Reading(
            if_you_see="Another device with high await while the root device is quiet.",
            it_could_mean="Tasks are waiting on that device, which Montra does not measure.",
            next="Find what is stored on it.",
        ),
        Reading(
            if_you_see="Every device quiet.",
            it_could_mean="Local disks are not busy now. Waiting may be on a network filesystem, or the episode has passed.",
        ),
    ],
)

WHAT_IS_ON_IT = Step(
    id="what-is-on-it",
    command=LSBLK_MAPPING,
    why="Maps a busy device from `iostat` to what is stored on it, including swap.",
    readings=[
        Reading(
            if_you_see="`[SWAP]` on the busy device.",
            it_could_mean="The waiting may be swapping. The swap finding for the same window shows whether pages were being read back.",
        ),
        Reading(
            if_you_see="A data or backup filesystem on the busy device.",
            it_could_mean="The work using that filesystem is the likely source of the waiting.",
        ),
    ],
)

NETWORK_MOUNTS = Step(
    id="network-mounts",
    command=FINDMNT_NETWORK,
    why="Lists network and shared filesystems, whose waits never show on a local disk.",
    readings=[
        Reading(
            if_you_see="NFS mounts.",
            it_could_mean="Programs using them depend on a server. NFS waits usually count as iowait, so a slow NFS server is a possible source.",
            next="Check whether the slow programs use files under those mounts.",
        ),
        Reading(
            if_you_see="SMB mounts (type `cifs` or `smb3`).",
            it_could_mean="Programs using them depend on a server and can block while waiting for it. Whether those waits are counted as iowait is not established, so a slow SMB server may explain slowness and a raised load average without explaining this finding.",
        ),
        Reading(
            if_you_see="Only `9p` mounts, on WSL2.",
            it_could_mean="These are the Windows drives. Waiting on them makes programs slow, but on WSL2's 6.x kernels it does not count as iowait, so it does not explain this finding.",
        ),
        Reading(
            if_you_see="No output.",
            it_could_mean="No network filesystems are mounted, so the waiting was on local storage.",
        ),
    ],
)

ROOT_DEVICE_STEP = Step(
    id="root-device-now",
    command=IOSTAT_DEVICE,
    why="Shows whether the root device is queuing and how long its requests take, which is what confirms it as the bottleneck.",
    readings=[
        Reading(
            if_you_see="await rising and `aqu-sz` above 1 while iowait is high.",
            it_could_mean="Requests are queuing on the root device: it is holding work back.",
            next="Find which processes do the I/O.",
        ),
        Reading(
            if_you_see="High `%util` but low await.",
            it_could_mean="The device is busy but serving requests quickly. On an SSD that need not be a bottleneck.",
        ),
        Reading(
            if_you_see="Low await and little activity now.",
            it_could_mean="The device is not under strain at the moment. Run it again while iowait is high.",
        ),
    ],
)

CONFIRM_DEVICE = Action(
    id="confirm-the-device",
    title="Confirm the root device is where tasks wait",
    kind="advice",
    when="Before changing the workload or the storage.",
    why_it_helps="The finding is a correlation. Per-device latency while iowait is high shows whether the root device, or another one, holds work back.",
    verify_commands=[IOSTAT_DEVICE, IOSTAT_ALL],
    verify=["While iowait is high, the root device shows the highest await and a queue above 1."],
)
MOVE_IO_WORK = Action(
    id="move-io-work",
    title="Move heavy I/O work away from busy periods",
    kind="advice",
    when="A job you identified, such as a backup, copy or maintenance task, does most of the I/O while iowait is high.",
    why_it_helps="Less competing I/O on the same device means each request waits less.",
    verify_commands=[PSI_IO],
    verify=["Investigate the same time of day afterwards: iowait and the correlation finding are lower."],
)
SWAP_FIRST = Action(
    id="memory-before-storage",
    title="If the I/O is swapping, deal with memory first",
    kind="advice",
    when="The swap finding for the same window shows swap-in, and swap is on the root device.",
    why_it_helps="Swap traffic is a memory shortage showing up as disk I/O. Freeing memory removes it; faster storage would only shorten each wait.",
    verify=["A later investigation shows no swap-in, and iowait falls with it."],
)
FASTER_STORAGE = Action(
    id="plan-faster-storage",
    title="Plan faster or less shared storage",
    kind="advice",
    when="The root device is confirmed as the bottleneck during normal work, with no single job to move.",
    why_it_helps="An SSD instead of a spinning disk, a cloud volume with higher limits, or moving I/O-heavy data to its own device gives lasting headroom. On WSL2, the Windows drive holding the virtual disk is what sets the speed.",
    verify=["Investigate busy periods after the change: the correlation finding is no longer a warning."],
)

MOVES_TOGETHER = Variant(
    id="moves-together",
    when=Condition(statuses=["warning"], checks={"correlation.coefficient": "met"}),
    understand=Understand(
        meaning=[
            "iowait was raised, and it rose and fell together with the root device's activity.",
            "That makes the root device a likely place where tasks waited. It is a correlation over the window, so confirm it with per-device latency before acting.",
        ],
        measured=CORRELATION_MEASURED,
    ),
    learn=Learn(
        focus=[
            "The correlation coefficient compares the two across the paired samples: near 1, high "
            "iowait and high disk activity happened at the same moments.",
            CORRELATION_IS_NOT_CAUSE,
        ],
        terms=[CORRELATION, IOWAIT, LATENCY],
        lessons=["iowait-and-disk", "disk-io"],
        related_findings=["cpu.iowait", "disk.io_activity", "memory.swap"],
    ),
    investigate=[ROOT_DEVICE_STEP, IO_PROCESSES, OTHER_DEVICES, WHAT_IS_ON_IT],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Heavy work on the root device made requests queue, and tasks waited for them.",
                confirm=["`iostat` shows rising await and a queue on the root device while iowait is high."],
                rule_out=["The root device's await stays low while iowait is high."],
            ),
            SWAPPING_IO,
            Hypothesis(
                statement="The same job used the root disk and another resource at once, and the other resource is where tasks waited.",
                confirm=["`iostat` shows another device, or `findmnt` a network mount, busy at the same moments."],
                rule_out=["Only the root device is busy when iowait is high."],
            ),
        ],
        limitations=[ROOT_DEVICE_ONLY, UTIL_IS_NOT_SATURATION, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Confirm the root device is where tasks wait, then find out what loads it. The remedy depends on whether it is one job, swapping or the normal workload.",
        actions=[CONFIRM_DEVICE, MOVE_IO_WORK, SWAP_FIRST, FASTER_STORAGE],
    ),
)

LIKELY_BOTTLENECK = Variant(
    id="likely-bottleneck",
    when=Condition(statuses=["warning"]),
    understand=Understand(
        meaning=[
            "iowait was raised, and the root device was busy at the same time: on average, or noticeably busier in the samples with high iowait.",
            "That makes it a likely bottleneck, but the evidence is weaker than activity that rises and falls with iowait. Confirm it with per-device latency.",
        ],
        measured=["cpu_iowait_percent.mean", "disk_iops.mean", "disk_iops.mean_when_iowait_high", "disk_iops.mean_when_iowait_low"],
    ),
    learn=Learn(
        focus=[
            "A disk that is busy all the time can be the bottleneck without a strong correlation: "
            "if both iowait and activity stay high, neither rises and falls much.",
            CORRELATION_IS_NOT_CAUSE,
        ],
        terms=[CORRELATION, IOWAIT, LATENCY],
        lessons=["iowait-and-disk", "disk-io"],
        related_findings=["cpu.iowait", "disk.io_activity", "memory.swap"],
    ),
    investigate=[ROOT_DEVICE_STEP, IO_PROCESSES, OTHER_DEVICES, WHAT_IS_ON_IT],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="The root device was saturated for much of the window.",
                confirm=["`iostat` shows await well above normal and a queue above 1 on the root device."],
                rule_out=["The root device keeps await low even when busy."],
            ),
            SWAPPING_IO,
            Hypothesis(
                statement="The root device was busy, but tasks were waiting mostly on another device or a network filesystem.",
                confirm=["`iostat` shows another device with higher await, or a network mount is in use."],
                rule_out=["No other device or network filesystem is busy."],
            ),
        ],
        limitations=[ROOT_DEVICE_ONLY, UTIL_IS_NOT_SATURATION, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Confirm the root device is where tasks wait before changing anything.",
        actions=[CONFIRM_DEVICE, MOVE_IO_WORK, SWAP_FIRST, FASTER_STORAGE],
    ),
)

ROOT_DISK_QUIET = Variant(
    id="root-disk-quiet",
    when=Condition(statuses=["info"]),
    understand=Understand(
        meaning=[
            "iowait was raised, but the root device's activity did not rise with it.",
            "The waiting most likely involved storage Montra does not measure, or a root device that was slow rather than busy.",
        ],
        measured=["cpu_iowait_percent.mean", "correlation.coefficient", "disk_iops.mean", "correlation.paired_samples"],
    ),
    learn=Learn(
        focus=[
            "Montra counts how much the root device did, not how long each request took. A slow "
            "device, such as a failing disk, a cloud volume at its limit or a virtual disk on a busy "
            "host, can make tasks wait while doing very little.",
            "If the correlation is missing, one of the two values never changed in the window, so "
            "it could not be calculated.",
        ],
        terms=[IOWAIT, NETWORK_FS, LATENCY],
        lessons=["iowait-and-disk", "iowait"],
        related_findings=["cpu.iowait", "disk.io_activity", "memory.swap"],
    ),
    investigate=[OTHER_DEVICES, NETWORK_MOUNTS, WHAT_IS_ON_IT, ROOT_DEVICE_STEP],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Tasks waited on another local disk, such as a data or backup disk.",
                confirm=["`iostat` shows another device with high await while iowait is high."],
                rule_out=["Every other device is quiet when iowait is high."],
            ),
            Hypothesis(
                statement="Tasks waited on a network filesystem such as NFS.",
                confirm=["`findmnt` lists NFS mounts, and the slow programs use files there."],
                rule_out=["No NFS mounts exist. On WSL2, `9p` mounts alone cannot explain the iowait, and SMB mounts may not either."],
            ),
            Hypothesis(
                statement="Pages were read back from swap on a device other than the root device.",
                confirm=["The swap finding shows swap-in in the same window, and `lsblk` shows swap on another device."],
                rule_out=["The swap finding shows no swap-in."],
            ),
            Hypothesis(
                statement="The root device was slow rather than busy.",
                confirm=["`iostat` shows high await on the root device with few operations."],
                rule_out=["The root device's await stays low."],
            ),
        ],
        limitations=[ROOT_DEVICE_ONLY, NINE_P_NOT_IOWAIT, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Find the storage tasks waited on before changing anything; it is probably not the root device's workload.",
        actions=[
            Action(
                id="find-the-storage",
                title="Find which storage tasks are waiting on",
                kind="advice",
                when="iowait is raised while the root device stays quiet.",
                why_it_helps="The remedy belongs to whatever storage is slow: another disk, a network server, swap or the root device's own speed.",
                verify_commands=[IOSTAT_ALL, FINDMNT_NETWORK],
                verify=["You can name the device or mount that is slow when iowait is high."],
            ),
        ],
    ),
)

IOWAIT_LOW = Variant(
    id="iowait-low",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "iowait stayed low on average, so there was no raised iowait for the root device to explain.",
        ],
        measured=["cpu_iowait_percent.mean", "cpu_iowait_percent.p95"],
    ),
    learn=Learn(
        focus=[
            "Montra only compares the disk with iowait when iowait is raised. Low iowait does not "
            "rule out slow storage: busy CPUs can hide it, and so can waits that are not counted "
            "as iowait.",
        ],
        terms=[IOWAIT, IO_PRESSURE],
        lessons=["iowait-and-disk", "iowait"],
        related_findings=["cpu.iowait", "disk.io_activity"],
    ),
    resolve=Resolve(summary="Nothing to fix."),
)

TOO_FEW_PAIRS = Variant(
    id="too-few-pairs",
    when=Condition(statuses=UNKNOWN, checks={"correlation.paired_samples": "not_met"}),
    understand=Understand(
        meaning=[
            "The iowait finding shows raised iowait in this window, but too few samples also had disk I/O readings to compare the two.",
            "So Montra cannot say whether the root disk was behind the iowait. That is a gap in the evidence, not a result about the disk.",
        ],
    ),
    learn=Learn(
        focus=[
            "The comparison only uses samples that have both iowait and disk I/O readings, taken at "
            "the same moment. If disk I/O is missing, the iowait finding still stands on its own.",
        ],
        terms=[CORRELATION, COVERAGE],
        lessons=["iowait-and-disk", "evidence-coverage"],
        related_findings=["cpu.iowait", "disk.io_activity", "evidence.coverage"],
    ),
    investigate=[AGENT_RUNNING_STEP],
    interpret=Interpret(
        hypotheses=[DEVICE_NOT_FOUND, OLDER_AGENT],
        limitations=[COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary=(
            "Nothing to fix on the machine based on this finding. The iowait finding already shows "
            "raised iowait; follow it to find out which storage, if any, was involved."
        ),
        actions=[RUN_CURRENT_AGENT],
    ),
)

DISK_IOWAIT_CORRELATION = FindingGuide(
    rule_id="disk.iowait_correlation",
    rule_versions=[1],
    # Version 2: SMB mounts are no longer described as a source of iowait alongside NFS.
    version=2,
    statuses=["warning", "info", "ok", "unknown"],
    variants=[
        MOVES_TOGETHER,
        LIKELY_BOTTLENECK,
        ROOT_DISK_QUIET,
        IOWAIT_LOW,
        TOO_FEW_PAIRS,
        not_enough_data(
            what="iowait",
            judge="whether the root disk was behind any iowait",
            lesson="iowait-and-disk",
            source="newer-metric",
            coverage_line="CPU time breakdown",
            related=("cpu.iowait",),
        ),
    ],
)

GUIDES = [DISK_SPACE, DISK_INODES, DISK_IO_ACTIVITY, DISK_IOWAIT_CORRELATION]
