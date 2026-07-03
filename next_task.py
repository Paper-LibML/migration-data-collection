"""
EEVDF Scheduler Data Collection Script

Adapted for Linux 6.12 EEVDF (Earliest Eligible Virtual Deadline First) scheduler.
Collects task scheduling data including deadline, slice, and vlag metrics.
"""

import argparse
import csv
import glob
import itertools
import logging
import traceback
import random
import os
import subprocess
import time

try:
    from bcc import BPF
except ImportError:
    # Fall back to bpfcc if there's a package naming conflict
    from bpfcc import BPF

from file_io import open_file

parser = argparse.ArgumentParser(
    description="Collect data from \
                            pick_next_task_fair function (EEVDF scheduler)."
)
parser.add_argument(
    "-o", metavar="out_file", help="output file prefix (default=out)", default="out"
)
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
parser.add_argument(
    "--temp-globs",
    help="fallback globs for CPU temp sensors, comma-separated",
    default="/sys/class/thermal/thermal_zone*/temp,/sys/devices/platform/coretemp.*/hwmon/hwmon*/temp*_input",
)
parser.add_argument(
    "--save-stdout",
    metavar="FILE",
    help="file to save command stdout; default <o>.cmd.stdout",
)
parser.add_argument(
    "--save-stderr",
    metavar="FILE",
    help="file to save command stderr; default <o>.cmd.stderr",
)
parser.add_argument(
    "--merge-stderr", action="store_true", help="merge stderr into stdout file"
)
parser.add_argument(
    "cmd",
    nargs=argparse.REMAINDER,
    help="Command to run; prefix with -- to separate script options",
)
args = parser.parse_args()

if args.cmd and args.cmd[0] == '--':
    args.cmd = args.cmd[1:]

c_file = "next_task.c"

# TODO: Modify route for kernel
b = BPF(
    src_file=c_file,
    cflags=["-I/mnt/linux-for-tests/include", "-nostdinc"],
)

b.attach_kprobe(event="pick_next_task_fair", fn_name="pick_next_task_fair_entry")
b.attach_kretprobe(event="pick_next_task_fair", fn_name="pick_next_task_fair_ret")
b.attach_kprobe(event="enqueue_task_fair", fn_name="enqueue_task_fair_entry")
b.attach_kprobe(event="dequeue_task_fair", fn_name="dequeue_task_fair_entry")

print("Attached")

# Open output file for CSV
csv_file = args.o + ".csv"
ofile = open(csv_file, "w")
csvfile = csv.writer(ofile)

print("Opened")

# Energy / powercap setup: discover energy_uj files and pre-open fds
ENERGY_GLOB = args.energy_glob
ENERGY_PATHS = ["/sys/class/powercap/intel-rapl:0/energy_uj"]

print(ENERGY_GLOB, ENERGY_PATHS)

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

print(f"Energy paths: {ENERGY_PATHS}")

prev_energy = None
# Use wrap value based on user choice
WRAP_VAL = 1 << args.wrap_bits

# Temperature / thermal sensors setup: prefer package sensor by type, fallback to globs
PKG_TYPE = "x86_pkg_temp"

detected_paths = []
for zone in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
    try:
        with open(os.path.join(zone, "type"), "r") as f:
            t = f.read().strip()
        if t == PKG_TYPE:
            detected_paths.append(os.path.join(zone, "temp"))
    except Exception:
        continue

if detected_paths:
    TEMP_PATHS = detected_paths
else:
    TEMP_GLOBS = [g.strip() for g in args.temp_globs.split(",") if g.strip()]
    TEMP_PATHS = []
    for g in TEMP_GLOBS:
        TEMP_PATHS += sorted(glob.glob(g, recursive=True))
    # unique sorted
    TEMP_PATHS = sorted(dict.fromkeys(TEMP_PATHS))

print(f"TEMP_PATHS: {TEMP_PATHS}")

TFDS = []
for p in TEMP_PATHS:
    try:
        fd = os.open(p, os.O_RDONLY)
        TFDS.append(fd)
    except Exception:
        TFDS.append(None)

# Fall back if none discovered
if not TEMP_PATHS:
    TEMP_PATHS = []
    TFDS = []

# EEVDF-adapted attributes list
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
    # EEVDF-specific fields
    "task_vruntime",
    "task_deadline",
    "task_slice",
    "task_vlag",
    "task_min_vruntime",
    "task_nr_migrations",
    "start_runtime",
    "numa_preferred_nid",
    "delta",
    "src_cpu",
    "return_value",
    "next_pid",
    "next_vruntime",
    "next_deadline",
    "next_slice",
    # cfs_rq global state
    "cfs_min_vruntime",
    "cfs_rb_num_nodes",
]

TARGET = 80

# -- Full diagnostic CSV (rich EEVDF fields) --
csvfile.writerow(
    attrs + ["energy", "energy_j", "delta", "cpu_temp_mC", "cmd_elapsed_s"]
    + list(itertools.chain.from_iterable(
        [f'pid_{i}', f'vruntime_{i}', f'deadline_{i}'] for i in range(TARGET)
    ))
    + ["label"]
)

# -- ML feature-vector CSV (matches kernel hook format exactly) --
# Format: label, hdr_0..hdr_19, pid_0, vruntime_0, deadline_0, pid_1, ...
HDR_SLOTS   = 20
TASK_FIELDS = 3   # pid, vruntime, deadline  — must match dtree.h DTREE_TASK_FIELDS

ml_csv_file = args.o + ".ml.csv"
ml_ofile    = open(ml_csv_file, "w")
ml_csvfile  = csv.writer(ml_ofile)
ml_csvfile.writerow(
    ["label"]
    + [f"hdr_{i}" for i in range(HDR_SLOTS)]
    + list(itertools.chain.from_iterable(
        [f'pid_{i}', f'vruntime_{i}', f'deadline_{i}'] for i in range(TARGET)
    ))
)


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


def read_temps_from_fds():
    temps = []
    for fd in TFDS:
        if fd is None:
            continue
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            data = os.read(fd, 32)
            temps.append(int(data.decode().strip()))  # millidegrees C
        except Exception:
            continue
    return temps


rows_written = 0
max_waiting = 0
cmd_start_mono = None

logging.basicConfig(level=logging.ERROR)


def dump(cpu, data, size):
    global prev_energy
    global cmd_start_mono
    event = b["events"].event(data)
    elapsed_s = 0.0 if cmd_start_mono is None else (time.monotonic() - cmd_start_mono)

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

    # sample temperatures (millidegrees Celsius)
    temps = read_temps_from_fds() if TFDS else []
    cpu_temp_mC = max(temps) if temps else 0
    cpu_temp_C = cpu_temp_mC / 1000.0 if cpu_temp_mC else 0.0

    row = []

    for a in attrs:
        row.append(getattr(event, a))

    row.append(energy)
    row.append(energy_j)
    row.append(delta)
    row.append(cpu_temp_mC)
    row.append(elapsed_s)

    global rows_written
    rows_written += 1

    if args.console:
        print("--- Entry")

        for a in attrs:
            print(f"{a}: {getattr(event, a)}")

        print(f"energy_uj: {energy}")
        print(f"energy_j: {energy_j:.6f}")
        print(f"delta_uj: {delta}")
        print(f"cpu_temp_mC: {cpu_temp_mC}")
        print(f"cpu_temp_C: {cpu_temp_C:.3f}")
        print(f"cmd_elapsed_s: {elapsed_s:.3f}")

        print()

    # Snapshot EEVDF waiting tasks for this CPU from rq_wait map
    # rq_wait now stores struct task_sched_info {vruntime, deadline}
    try:
        rq_wait_map = b.get_table("rq_wait")
        # waiting: list of (pid, vruntime, deadline)
        waiting = []
        for k, v in rq_wait_map.items():
            if k.cpu == cpu:
                waiting.append((k.pid, int(v.vruntime), int(v.deadline)))

        # Sort by deadline (EEVDF natural ordering)
        waiting.sort(key=lambda x: x[2])

        global max_waiting
        if len(waiting) > max_waiting:
            print(f'Max waiting so far: {len(waiting)}')
            max_waiting = len(waiting)

        if waiting:
            if event.next_deadline <= waiting[0][2]:
                logging.info("Earliest deadline chosen")
            else:
                logging.info("FUBAR - deadline ordering violated")
        else:
            logging.info("No waiting tasks tracked for CPU %d", cpu)

        # Include the chosen task in the pool (it was removed from the map on return)
        chosen = (event.next_pid, int(event.next_vruntime), int(event.next_deadline))
        all_waiting = list({t[0]: t for t in waiting + [chosen]}.values())  # dedup by pid

        random.shuffle(all_waiting)
        label = next(
            (i for i, (pid, vr, dl) in enumerate(all_waiting) if pid == event.next_pid),
            None
        )

        # -- Full diagnostic CSV row --
        csvfile.writerow(itertools.chain(
            row,
            list(itertools.chain.from_iterable(
                (pid, vr, dl) for pid, vr, dl in all_waiting
            )),
            [label]
        ))

        # -- ML feature-vector CSV row --
        # [label] + [0]*HDR_SLOTS + [pid, vruntime, deadline] * n_tasks
        # Pad to TARGET tasks with zeros
        ml_feats = [0] * HDR_SLOTS
        for pid, vr, dl in all_waiting[:TARGET]:
            ml_feats.extend([pid, vr, dl])
        # Pad remaining task slots with zeros
        filled = len(all_waiting[:TARGET])
        for _ in range(TARGET - filled):
            ml_feats.extend([0, 0, 0])

        ml_csvfile.writerow([label] + ml_feats)

        if args.console:
            if waiting:
                print(
                    "waiting (pid:vruntime:deadline):",
                    ", ".join(f"{pid}:{vr}:{dl}" for pid, vr, dl in waiting),
                )
            else:
                print("waiting: <none>")
            if label is not None:
                print(f"label (chosen position in shuffled list): {label}")
    except Exception as e:
        print(f"waiting_pids_deadline: <error> {e}")
        traceback.print_exc()


lost_events = 0


def on_lost_compat(lost_or_cpu, maybe_lost=None):
    global lost_events
    if maybe_lost is None:
        # BCC lost callback called with single argument: lost
        try:
            lost = int(lost_or_cpu)
        except Exception:
            lost = 0
    else:
        try:
            lost = int(maybe_lost)
        except Exception:
            lost = 0
    lost_events += lost


b["events"].open_perf_buffer(dump, lost_cb=on_lost_compat, page_cnt=256)

# No command given: run until CTRL-C (handled below)

# Prepare stdout/stderr capture files if running a command
cmd_stdout_f = None
cmd_stderr_f = None

if args.cmd:
    stdout_path = args.save_stdout or (args.o + ".cmd.stdout")
    stderr_path = (
        None if args.merge_stderr else (args.save_stderr or (args.o + ".cmd.stderr"))
    )

    try:
        cmd_stdout_f = open(stdout_path, "wb")
        if args.merge_stderr:
            cmd_stderr_f = subprocess.STDOUT
        else:
            cmd_stderr_f = open(stderr_path, "wb")
    except Exception as e:
        print(
            f"Failed to open command output files ({stdout_path}, {stderr_path}): {e}"
        )
        cmd_stdout_f = None
        cmd_stderr_f = None

    # Launch the target command
    proc = subprocess.Popen(
        args.cmd,
        stdout=cmd_stdout_f if cmd_stdout_f else None,
        stderr=cmd_stderr_f if cmd_stderr_f is not None else None,
    )
    cmd_start_mono = time.monotonic()

    print("Generating dumps. Measuring until command exits:", " ".join(args.cmd))
    if cmd_stdout_f:
        print(f"Command stdout -> {stdout_path}")
    if args.merge_stderr:
        if cmd_stdout_f:
            print(f"Command stderr merged into {stdout_path}")
    else:
        if cmd_stderr_f and cmd_stderr_f is not subprocess.STDOUT:
            print(f"Command stderr -> {stderr_path}")
    if ENERGY_PATHS:
        print("Discovered energy paths:", ENERGY_PATHS)
    else:
        print("No energy_uj paths discovered under", ENERGY_GLOB)

    try:
        while proc.poll() is None:
            b.perf_buffer_poll(timeout=25)
    except KeyboardInterrupt:
        print("Interrupted. Terminating command...")
        try:
            proc.terminate()
        except Exception:
            pass
    finally:
        print("\nGenerated %d dumps" % rows_written)
        print("Collected data written into %s" % csv_file)
        print(f"Lost events (perf buffer): {lost_events}")
        if cmd_start_mono is not None:
            print(f"Command runtime: {time.monotonic() - cmd_start_mono:.3f} s")
        print(f"ML feature-vector CSV written to: {ml_csv_file}")
        try:
            if not ml_ofile.closed:
                ml_ofile.close()
        except Exception:
            pass
        # close any opened fds
        for fd in FDS:
            if fd:
                try:
                    os.close(fd)
                except Exception:
                    pass
        for fd in TFDS:
            if fd:
                try:
                    os.close(fd)
                except Exception:
                    pass
        # close command output files
        try:
            if cmd_stdout_f and not cmd_stdout_f.closed:
                cmd_stdout_f.close()
        except Exception:
            pass
        try:
            if (
                cmd_stderr_f not in (None, subprocess.STDOUT)
                and not cmd_stderr_f.closed
            ):
                cmd_stderr_f.close()
        except Exception:
            pass
else:
    print("No command given. Running until CTRL-C.")
    if ENERGY_PATHS:
        print("Discovered energy paths:", ENERGY_PATHS)
    else:
        print("No energy_uj paths discovered under", ENERGY_GLOB)

    cmd_start_mono = time.monotonic()
    try:
        while True:
            b.perf_buffer_poll(timeout=25)
    except KeyboardInterrupt:
        print("Interrupted. Exiting...")
    finally:
        print("\nGenerated %d dumps" % rows_written)
        print("Collected data written into %s" % csv_file)
        print(f"Lost events (perf buffer): {lost_events}")
        if cmd_start_mono is not None:
            print(f"Runtime: {time.monotonic() - cmd_start_mono:.3f} s")
        # close any opened fds
        for fd in FDS:
            if fd:
                try:
                    os.close(fd)
                except Exception:
                    pass
        for fd in TFDS:
            if fd:
                try:
                    os.close(fd)
                except Exception:
                    pass
        # close command output files (guarded; typically none opened in this branch)
        try:
            if cmd_stdout_f and not cmd_stdout_f.closed:
                cmd_stdout_f.close()
        except Exception:
            pass
        try:
            if (
                cmd_stderr_f not in (None, subprocess.STDOUT)
                and not cmd_stderr_f.closed
            ):
                cmd_stderr_f.close()
        except Exception:
            pass
