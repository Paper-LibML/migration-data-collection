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
	int return_value;
};


BPF_PERF_OUTPUT(events);

BPF_HASH (data_hash, int, struct data_t);


int can_migrate_task_entry (struct pt_regs *ctx, struct task_struct *p, 
				 struct lb_env *env) {
	/* Task in question's data->loading */
	struct data_t data = {};
	int key = 1;
	int idle = env->idle;

	data.pid = p->pid;
	data.ts = bpf_ktime_get_ns();
	copy (data.comm, p->comm, TASK_COMM_LEN);
	data.task_load_avg = p->se.avg.load_avg;
	data.task_util_avg = p->se.avg.util_avg;
	//data.task_failed_affine = p->se.statistics.nr_failed_migrations_affine;
	//data.task_failed_running = p->se.statistics.nr_failed_migrations_running;
	//data.task_failed_hot = p->se.statistics.nr_failed_migrations_hot;
	data.task_vruntime = p->se.vruntime;
	data.task_nr_migrations = p->se.nr_migrations;
	data.start_runtime = p->se.exec_start;

	/* Source runqueue data loading */
	data.src_rq_load = env->src_rq->cfs.load.weight;
	data.src_rq_load_avg = env->src_rq->cfs.avg.load_avg;
	data.src_rq_nr_running = env->src_rq->cfs.nr_running;
	data.src_rq_util_avg = env->src_rq->cfs.avg.util_avg;

	/* Destiny runqueue data loading */
	data.dst_rq_load = env->dst_rq->cfs.load.weight;
	data.dst_rq_load_avg = env->dst_rq->cfs.avg.load_avg;
	data.dst_rq_nr_running = env->dst_rq->cfs.nr_running;
	data.dst_rq_util_avg = env->dst_rq->cfs.avg.util_avg;

	/* CPU domain context data loading */
	data.imbalance = env->imbalance;
	data.sd_nr_balance_failed = env->sd->nr_balance_failed;
	data.sd_cache_nice_tries = env->sd->cache_nice_tries;
	data.numa_preferred_nid = p->numa_preferred_nid;
	data.cpu_idle = idle == CPU_IDLE;
	data.cpu_not_idle = idle == CPU_NOT_IDLE;
	data.cpu_newly_idle = idle == CPU_NEWLY_IDLE;
	data.delta = env->src_rq->clock_task - p->se.exec_start;
	data.src_cpu = env->src_cpu;
	data.dst_cpu = env->dst_cpu;
	data_hash.update (&key, &data);
	return 0;
}

int can_migrate_task_ret (struct pt_regs *ctx) {
	int key = 1;
	struct data_t *data_ptr = (struct data_t *) data_hash.lookup (&key);
	
	if (!data_ptr)
		return 0;
	
	struct data_t data = *data_ptr;
	data.return_value = PT_REGS_RC (ctx);
	events.perf_submit (ctx, &data, sizeof (struct data_t));
	return 0;
}
