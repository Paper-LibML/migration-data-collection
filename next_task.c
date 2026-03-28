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
	u64 task_vruntime;
	u64 task_nr_migrations;
	u64 start_runtime;
	int numa_preferred_nid;
	s64 delta;
	int src_cpu;
	u64 return_value;
	u32 next_pid;
	u64 next_vruntime;
};


BPF_PERF_OUTPUT(events);

BPF_HASH(data_hash, u32, struct data_t);

struct rqkey {
	u32 cpu;
	u32 pid;
};
BPF_HASH(rq_wait, struct rqkey, u64);


int enqueue_task_fair_entry (struct pt_regs *ctx, struct rq *rq, struct task_struct *p, int flags) {
	struct rqkey k = {};
	u64 vr = 0;

	bpf_probe_read_kernel(&k.cpu, sizeof(k.cpu), &rq->cpu);
	bpf_probe_read_kernel(&k.pid, sizeof(k.pid), &p->pid);
	bpf_probe_read_kernel(&vr, sizeof(vr), &p->se.vruntime);

	rq_wait.update(&k, &vr);
	return 0;
}

int dequeue_task_fair_entry (struct pt_regs *ctx, struct rq *rq, struct task_struct *p, int flags) {
	struct rqkey k = {};
	bpf_probe_read_kernel(&k.cpu, sizeof(k.cpu), &rq->cpu);
	bpf_probe_read_kernel(&k.pid, sizeof(k.pid), &p->pid);

    rq_wait.delete(&k);
    return 0;
}

int pick_next_task_fair_entry (struct pt_regs *ctx, struct rq *rq, struct task_struct *prev, struct rq_flags *rf) {
	/* Collect data at entry of __pick_next_task_fair */
	struct data_t data = {};
	u32 cpu = bpf_get_smp_processor_id();

	u64 pid_tgid = bpf_get_current_pid_tgid();
	data.pid = (u32)pid_tgid;
	data.ts = bpf_ktime_get_ns();
	bpf_get_current_comm(&data.comm, sizeof(data.comm));

	/* Current task (prev) inferred from context */
	struct task_struct *curr = prev;

	/* Refresh rq_wait entry for the task we just preempted, if it stays runnable */
	if (curr) {
		u32 prev_pid = 0;
		u32 rq_cpu = 0;
		unsigned int on_rq = 0;
		u64 prev_vruntime = 0;
		struct rqkey prev_key = {};

		bpf_probe_read_kernel(&prev_pid, sizeof(prev_pid), &curr->pid);
		bpf_probe_read_kernel(&rq_cpu, sizeof(rq_cpu), &rq->cpu);
		bpf_probe_read_kernel(&on_rq, sizeof(on_rq), &curr->se.on_rq);

		prev_key.cpu = rq_cpu;
		prev_key.pid = prev_pid;

		if (prev_pid && on_rq) {
			bpf_probe_read_kernel(&prev_vruntime, sizeof(prev_vruntime), &curr->se.vruntime);
			rq_wait.update(&prev_key, &prev_vruntime);
		} else if (prev_pid) {
			rq_wait.delete(&prev_key);
		}
	}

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

	data.numa_preferred_nid = curr->numa_preferred_nid;
	data.delta = rq->clock_task - curr->se.exec_start;

	data.src_cpu = bpf_get_smp_processor_id();

	data_hash.update(&cpu, &data);
	return 0;
}

int pick_next_task_fair_ret (struct pt_regs *ctx) {
	u32 cpu = bpf_get_smp_processor_id();
	struct data_t *data_ptr = (struct data_t *) data_hash.lookup (&cpu);

	if (!data_ptr)
		return 0;

	struct data_t data = *data_ptr;

	struct task_struct *next = (struct task_struct *)PT_REGS_RC (ctx);
	u32 next_pid = 0;
	u64 next_vruntime = 0;
	if (next) {
		bpf_probe_read_kernel(&next_pid, sizeof(next_pid), &next->pid);
		bpf_probe_read_kernel(&next_vruntime, sizeof(next_vruntime), &next->se.vruntime);
	}
	data.next_pid = next_pid;
	data.next_vruntime = next_vruntime;

	if (next_pid) {
		struct rqkey next_key = {};
		next_key.cpu = cpu;
		next_key.pid = next_pid;
		rq_wait.delete(&next_key);
	}
    
	data.return_value = (u64)PT_REGS_RC (ctx);
	events.perf_submit (ctx, &data, sizeof (struct data_t));
	data_hash.delete(&cpu);

	return 0;
}
