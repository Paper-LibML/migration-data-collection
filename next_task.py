from bcc import BPF

import argparse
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
args = parser.parse_args()

c_file = "next_task.c"

b = BPF(
    src_file=c_file,
    cflags=["-I/home/gic/Documents/Flank/LAKE-linux-6.0/include", "-nostdinc"],
)

b.attach_kprobe(event="__pick_next_task_fair", fn_name="__pick_next_task_fair_entry")
b.attach_kretprobe(event="__pick_next_task_fair", fn_name="__pick_next_task_fair_ret")

# print ("GENERATING {} DUMPS".format(args.ndump))


# ofile = open_file(args.o)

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


def dump(cpu, data, size):
    event = b["events"].event(data)

    for a in attrs:
        print(f'{a}: {getattr(event, a)}')

    # event = to_dict(event)
    # write_csv(event, ofile)


b["events"].open_perf_buffer(dump)

print("Generating dumps. Press CTRL+C to stop data collection.")

while True:
    try:
        b.perf_buffer_poll()

    except KeyboardInterrupt:
        from file_io import writes

        print("\nGenerated %d dumps" % writes)
        print("Collected data written into %s" % args.o)
        exit()
