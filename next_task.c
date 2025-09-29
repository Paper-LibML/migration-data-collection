#define KERNEL_SRC_DIR /home/gic/Documents/Flank/linux-for-tests/
#define KERNEL_INCLUDE_DIR KERNEL_SRC_DIR##include/

#define STRINGIFY(str) #str
#define CONCAT(a,b) a##b
#define AS_INCLUDE(include,file) #include##file

#define PTRACE_H AS_INCLUDE(KERNEL_INCLUDE_DIR,uapi/linux/ptrace.h)
#define SCHED_H AS_INCLUDE(KERNEL_INCLUDE_DIR,linux/sched.h)
#define CPUMASK_H AS_INCLUDE(KERNEL_INCLUDE_DIR,linux/cpumask.h)
#define IDLE_H AS_INCLUDE(KERNEL_INCLUDE_DIR,linux/sched/idle.h)

// #include "/mnt/flank/linux-for-tests/include/uapi/linux/ptrace.h"
// #include "/mnt/flank/linux-for-tests/include/linux/sched.h"
// #include "/mnt/flank/linux-for-tests/include/linux/cpumask.h"
// #include "/mnt/flank/linux-for-tests/include/linux/sched/idle.h"

#include "/home/gic/Documents/Flank/LAKE-linux-6.0/include/uapi/linux/ptrace.h"
#include "/home/gic/Documents/Flank/LAKE-linux-6.0/include/linux/sched.h"
#include "/home/gic/Documents/Flank/LAKE-linux-6.0/include/linux/cpumask.h"
#include "/home/gic/Documents/Flank/LAKE-linux-6.0/include/linux/sched/idle.h"
#include "/home/gic/Documents/Flank/LAKE-linux-6.0/kernel/sched/sched.h"

#include "fair.h"


static int copy (char *dst, char *src, u32 size) {
	for (int i = 0; i < size; ++i) {
		dst[i] = src[i];
	}
	return size;
}

struct data_t {
	u32 pid;
	u64 ts;
	char comm[TASK_COMM_LEN];
	unsigned long task_load;
	unsigned long task_load_avg;
	unsigned long task_util_avg;
	unsigned long src_rq_load;
	unsigned long src_rq_load_avg;
	unsigned long src_rq_nr_running;
	unsigned long src_rq_util_avg;
	unsigned long dst_rq_load;
	unsigned long dst_rq_load_avg;
	unsigned int dst_rq_nr_running;
	unsigned long dst_rq_util_avg;
	//u64 task_failed_affine;
	//u64 task_failed_running;
	//u64 task_failed_hot;
	unsigned int sd_nr_balance_failed;
	u64 task_cache_hot;
	u64 task_vruntime;
	u64 task_nr_migrations;
	u64 start_runtime;
	long imbalance;
	unsigned sd_cache_nice_tries;
	int cpu_idle;
	int cpu_not_idle;
	int cpu_newly_idle;
	int numa_preferred_nid;
	s64 delta;
	int src_cpu;
	int dst_cpu;
	u64 return_value;
};


BPF_PERF_OUTPUT(events);

BPF_HASH (data_hash, int, struct data_t);


int __pick_next_task_fair_entry (struct pt_regs *ctx, struct rq *rq) {
	/* Collect data at entry of __pick_next_task_fair */
	struct data_t data = {};
	int key = 1;

	u64 pid_tgid = bpf_get_current_pid_tgid();
	data.pid = (u32)pid_tgid;
	data.ts = bpf_ktime_get_ns();
	bpf_get_current_comm(&data.comm, sizeof(data.comm));

	/* Current task (prev) inferred from context */
	struct task_struct *curr = (struct task_struct *)bpf_get_current_task();

	/* Task data */
	data.task_load = curr->se.load.weight;
	data.task_load_avg = curr->se.avg.load_avg;
	data.task_util_avg = curr->se.avg.util_avg;
	data.task_vruntime = curr->se.vruntime;
	data.task_nr_migrations = curr->se.nr_migrations;
	data.start_runtime = curr->se.exec_start;

	/* Runqueue data (treat as source rq) */
	data.src_rq_load = rq->cfs.load.weight;
	data.src_rq_load_avg = rq->cfs.avg.load_avg;
	data.src_rq_nr_running = rq->cfs.nr_running;
	data.src_rq_util_avg = rq->cfs.avg.util_avg;

	/* No destination rq in pick_next context */
	data.dst_rq_load = 0;
	data.dst_rq_load_avg = 0;
	data.dst_rq_nr_running = 0;
	data.dst_rq_util_avg = 0;

	/* Domain/idle-related fields not available here */
	data.sd_nr_balance_failed = 0;
	data.sd_cache_nice_tries = 0;
	data.cpu_idle = 0;
	data.cpu_not_idle = 0;
	data.cpu_newly_idle = 0;

	data.numa_preferred_nid = curr->numa_preferred_nid;
	data.delta = rq->clock_task - curr->se.exec_start;

	data.src_cpu = bpf_get_smp_processor_id();
	data.dst_cpu = -1;

	data_hash.update(&key, &data);
	return 0;
}

int __pick_next_task_fair_ret (struct pt_regs *ctx) {
	int key = 1;
	struct data_t *data_ptr = (struct data_t *) data_hash.lookup (&key);

	if (!data_ptr)
		return 0;

	struct data_t data = *data_ptr;
	data.return_value = (u64)PT_REGS_RC (ctx);
	events.perf_submit (ctx, &data, sizeof (struct data_t));
	return 0;
}
