from bcc import BPF
import argparse
from file_io import open_file, write_csv, to_dict
import time

parser = argparse.ArgumentParser(description='Collect data from \
                                can_migrate_task function.')
#parser.add_argument ('ndump', type=int, help='number of \
#                     call instances collected')
parser.add_argument ('-o', help='output file (default=dump.out)', \
                     default='dump.out')
parser.add_argument ('--console', help="print on console", \
                     action='store_const', const=True, default=False)
args = parser.parse_args ()

c_file = 'can_migrate_trace.c'

b = BPF(src_file=c_file, cflags=['-I/home/mauricio/Downloads/Packages/linux-5.15/include', '-nostdinc'])

b.attach_kprobe(event="can_migrate_task", fn_name="can_migrate_task_entry")
b.attach_kretprobe(event="can_migrate_task", fn_name="can_migrate_task_ret")

#print ("GENERATING {} DUMPS".format(args.ndump))


ofile = open_file (args.o)

def dump (cpu, data, size):
    global cmd_start_mono

    elapsed_s = time.monotonic() - cmd_start_mono

    event = b["events"].event(data)
    event = to_dict (event)
    event['elapsed_s'] = elapsed_s

    write_csv (event, ofile)


b["events"].open_perf_buffer (dump)

print ("Generating dumps. Press CTRL+C to stop data collection.")

cmd_start_mono = time.monotonic()

while True:
    try:
        b.perf_buffer_poll ();

    except KeyboardInterrupt:
        from file_io import writes
        print ("\nGenerated %d dumps" % writes)
        print ("Collected data written into %s" % args.o)
        exit()
