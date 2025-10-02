from bcc import BPF

import argparse
import os
import glob
from file_io import open_file, write_csv, to_dict

parser = argparse.ArgumentParser(
    description="Collect data from \
                                __pick_next_task_fair function."
)
# parser.add_argument ('ndump', type=int, help='number of \
#                     call instances collected')
parser.add_argument("-o", help="output file (default=dump.out)", default="dump.out")
parser.add_argument(
    "--console",
    help="print on console",
    action="store_const",
    const=True,
    default=False,
)
parser.add_argument(
    "--energy-glob",
    help="glob pattern to discover energy_uj sysfs files (default=/sys/class/powercap/**/energy_uj)",
    default="/sys/class/powercap/**/energy_uj",
)
parser.add_argument(
    "--wrap-bits",
    help="bit width of energy counter (32 or 64). Default 64.",
    type=int,
    choices=(32, 64),
    default=64,
)
args = parser.parse_args()

c_file = "next_task.c"

b = BPF(
    src_file=c_file,
    cflags=["-I/home/gic/Documents/Flank/LAKE-linux-6.0/include", "-nostdinc"],
)

b.attach_kprobe(event="__pick_next_task_fair", fn_name="__pick_next_task_fair_entry")
b.attach_kretprobe(event="__pick_next_task_fair", fn_name="__pick_next_task_fair_ret")

# print ("GENERATING {} DUMPS".format(args.ndump))


# Open output file for CSV
ofile = open_file(args.o)

# Energy / powercap setup: discover energy_uj files and pre-open fds
ENERGY_GLOB = args.energy_glob
ENERGY_PATHS = sorted(glob.glob(ENERGY_GLOB, recursive=True))
FDS = []
for p in ENERGY_PATHS:
    try:
        fd = os.open(p, os.O_RDONLY)
        FDS.append(fd)
    except Exception:
        FDS.append(None)

# Fall back if none discovered
if not ENERGY_PATHS:
    ENERGY_PATHS = []
    FDS = []

prev_energy = None
# Use wrap value based on user choice
WRAP_VAL = (1 << args.wrap_bits)

attrs = [
    "pid",
    "ts",
    "comm",
    "task_load",
    "task_load_avg",
    "task_util_avg",
    "src_rq_load",
    "src_rq_load_avg",
    "src_rq_nr_running",
    "src_rq_util_avg",
    "task_vruntime",
    "task_nr_migrations",
    "start_runtime",
    "numa_preferred_nid",
    "delta",
    "src_cpu",
    "return_value",
    "next_pid",
    "next_vruntime",
]


def read_energy_uj_from_fds():
    total = 0
    for fd in FDS:
        if fd is None:
            continue
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            data = os.read(fd, 32)
            total += int(data.decode().strip())
        except Exception:
            continue
    return total


def dump(cpu, data, size):
    global prev_energy
    event = b["events"].event(data)

    # sample energy (microjoules)
    energy = read_energy_uj_from_fds() if FDS else 0
    if prev_energy is None:
        delta = 0
    else:
        if energy >= prev_energy:
            delta = energy - prev_energy
        else:
            # wrap happened
            delta = energy + (WRAP_VAL - prev_energy)
    prev_energy = energy
    energy_j = energy / 1e6 if energy else 0.0

    # convert BPF event to dict and append energy fields
    ev = to_dict(event)
    ev["energy_uj"] = energy
    ev["energy_j"] = energy_j
    ev["delta_uj"] = delta

    # Print to console if requested
    if args.console:
        for a in attrs:
            print(f'{a}: {getattr(event, a)}')
        print(f'energy_uj: {energy}')
        print(f'energy_j: {energy_j:.6f}')
        print(f'delta_uj: {delta}')

    # write to CSV
    write_csv(ev, ofile)


b["events"].open_perf_buffer(dump)

print("Generating dumps. Press CTRL+C to stop data collection.")
if ENERGY_PATHS:
    print("Discovered energy paths:", ENERGY_PATHS)
else:
    print("No energy_uj paths discovered under", ENERGY_GLOB)

while True:
    try:
        b.perf_buffer_poll()

    except KeyboardInterrupt:
        from file_io import writes

        print("\nGenerated %d dumps" % writes)
        print("Collected data written into %s" % args.o)
        # close any opened fds
        for fd in FDS:
            if fd:
                try:
                    os.close(fd)
                except Exception:
                    pass
        exit()
