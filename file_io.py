import os
import pandas as pd

writes = 0

headers = [
    'pid',
    'ts',
    'task_load_avg',
    'task_util_avg',
    'task_failed_affine',
    'task_failed_running',
    'task_failed_hot',
    'sd_nr_balance_failed',
    'task_cache_hot',
    'task_vruntime',
    'task_nr_migrations',
    'start_runtime',
    'src_rq_load',
    'src_rq_load_avg',
    'src_rq_nr_running',
    'src_rq_util_avg',
    'dst_rq_load',
    'dst_rq_load_avg',
    'dst_rq_nr_running',
    'dst_rq_util_avg',
    'imbalance',
    'sd_cache_nice_tries',
    'cpu_idle',
    'cpu_not_idle',
    'cpu_newly_idle',
    'numa_preferred_nid',
    'delta',
    'src_cpu',
    'dst_cpu',
    'migration'
]



def open_file (ofile_path):
    if not os.path.isfile(ofile_path):
        with open (ofile_path, 'w+') as out:
            for header in headers:
                out.write ("%s," % header)
            out.write ("\n")
    
    return open (ofile_path, 'a')


def to_dict (event):
    event_dict = {}
    event_dict['pid'] = event.pid
    event_dict['ts'] = event.ts
    event_dict['task_load_avg'] = event.task_load_avg
    event_dict['task_util_avg'] = event.task_util_avg
    event_dict['task_failed_affine'] = event.task_failed_affine
    event_dict['task_failed_running'] = event.task_failed_running
    event_dict['task_failed_hot'] = event.task_failed_hot
    event_dict['sd_nr_balance_failed'] = event.sd_nr_balance_failed
    event_dict['task_cache_hot'] = event.task_cache_hot
    event_dict['task_vruntime'] = event.task_vruntime
    event_dict['task_nr_migrations'] = event.task_nr_migrations
    event_dict['start_runtime'] = event.start_runtime
    event_dict['src_rq_load'] = event.src_rq_load
    event_dict['src_rq_load_avg'] = event.src_rq_load_avg
    event_dict['src_rq_nr_running'] = event.src_rq_nr_running
    event_dict['src_rq_util_avg'] = event.src_rq_util_avg
    event_dict['dst_rq_load'] = event.dst_rq_load
    event_dict['dst_rq_load_avg'] = event.dst_rq_load_avg
    event_dict['dst_rq_nr_running'] = event.dst_rq_nr_running
    event_dict['dst_rq_util_avg'] = event.dst_rq_util_avg
    event_dict['src_rq_load'] = event.src_rq_load
    event_dict['src_rq_load_avg'] = event.src_rq_load_avg
    event_dict['src_rq_nr_running'] = event.src_rq_nr_running
    event_dict['src_rq_util_avg'] = event.src_rq_util_avg
    event_dict['imbalance'] = event.imbalance
    event_dict['sd_cache_nice_tries'] = event.sd_cache_nice_tries
    event_dict['cpu_idle'] = event.cpu_idle
    event_dict['cpu_not_idle'] = event.cpu_not_idle
    event_dict['cpu_newly_idle'] = event.cpu_newly_idle
    event_dict['numa_preferred_nid'] = event.numa_preferred_nid
    event_dict['delta'] = event.delta
    event_dict['src_cpu'] = event.src_cpu
    event_dict['dst_cpu'] = event.dst_cpu
    event_dict['migration'] = event.return_value
    return event_dict

def write_csv(data, ofile):
    global writes
    for key in data.keys():
        #print ("{}: {}".format(key, data[key]))
        ofile.write ("%s," % str(data[key]))
    ofile.write ("\n")
    writes += 1
