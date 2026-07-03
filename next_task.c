/**
 * EEVDF Scheduler Data Collection BPF Program
 *
 * Adapted for Linux 6.12 EEVDF (Earliest Eligible Virtual Deadline First) scheduler.
 * Collects task scheduling data including deadline, slice, and vlag metrics.
 */

// TODO: Modify route for kernel
#include "/mnt/linux-for-tests/include/uapi/linux/ptrace.h"
#include "/mnt/linux-for-tests/include/linux/sched.h"
#include "/mnt/linux-for-tests/include/linux/cpumask.h"
#include "/mnt/linux-for-tests/include/linux/sched/idle.h"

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
	/* EEVDF-specific fields */
	u64 task_vruntime;       /* virtual runtime */
	u64 task_deadline;       /* task's virtual deadline */
	u64 task_slice;          /* task's time slice */
	s64 task_vlag;           /* virtual lag for eligibility */
	u64 task_min_vruntime;   /* min vruntime of RB subtree rooted at this se */
	u64 task_nr_migrations;
	u64 start_runtime;
	int numa_preferred_nid;
	s64 delta;
	int src_cpu;
	u64 return_value;
	u32 next_pid;
	u64 next_vruntime;
	u64 next_deadline;       /* chosen task's deadline */
	u64 next_slice;          /* chosen task's slice */
	/* cfs_rq global state (read from se.cfs_rq for correct offsets) */
	u64 cfs_min_vruntime;    /* cfs_rq->min_vruntime: global eligibility reference */
	u32 cfs_rb_num_nodes;    /* cfs_rq->tasks_timeline.rb_root.rb_num_nodes */
};


BPF_PERF_OUTPUT(events);

BPF_HASH(data_hash, u32, struct data_t);

/* Key for tracking waiting tasks: (cpu, pid) -> {vruntime, deadline} */
struct rqkey {
	u32 cpu;
	u32 pid;
};

/* Stores per-task scheduler fields needed for the ML feature vector */
struct task_sched_info {
	u64 vruntime;
	u64 deadline;
};

BPF_HASH(rq_wait, struct rqkey, struct task_sched_info);


int enqueue_task_fair_entry (struct pt_regs *ctx, struct rq *rq, struct task_struct *p, int flags) {
	struct rqkey k = {};
	struct task_sched_info info = {};

	k.cpu = bpf_get_smp_processor_id();
	bpf_probe_read_kernel(&k.pid,          sizeof(k.pid),          &p->pid);
	bpf_probe_read_kernel(&info.vruntime,  sizeof(info.vruntime),  &p->se.vruntime);
	bpf_probe_read_kernel(&info.deadline,  sizeof(info.deadline),  &p->se.deadline);

	rq_wait.update(&k, &info);
	return 0;
}

int dequeue_task_fair_entry (struct pt_regs *ctx, struct rq *rq, struct task_struct *p, int flags) {
	struct rqkey k = {};
	k.cpu = bpf_get_smp_processor_id();
	bpf_probe_read_kernel(&k.pid, sizeof(k.pid), &p->pid);

	rq_wait.delete(&k);
	return 0;
}

int pick_next_task_fair_entry (struct pt_regs *ctx, struct rq *rq, struct task_struct *prev, struct rq_flags *rf) {
	/* Collect data at entry of pick_next_task_fair */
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
		u64 prev_deadline = 0;
		struct rqkey prev_key = {};

		bpf_probe_read_kernel(&prev_pid, sizeof(prev_pid), &curr->pid);
		rq_cpu = bpf_get_smp_processor_id();
		bpf_probe_read_kernel(&on_rq, sizeof(on_rq), &curr->se.on_rq);

		prev_key.cpu = rq_cpu;
		prev_key.pid = prev_pid;

		if (prev_pid && on_rq) {
			struct task_sched_info prev_info = {};
			bpf_probe_read_kernel(&prev_deadline,        sizeof(prev_deadline),        &curr->se.deadline);
			bpf_probe_read_kernel(&prev_info.vruntime,   sizeof(prev_info.vruntime),   &curr->se.vruntime);
			prev_info.deadline = prev_deadline;
			rq_wait.update(&prev_key, &prev_info);
		} else if (prev_pid) {
			rq_wait.delete(&prev_key);
		}
	}

	/* Task data - load balancing metrics */
	data.task_load = curr->se.load.weight;
	data.task_load_avg = curr->se.avg.load_avg;
	data.task_util_avg = curr->se.avg.util_avg;

	/* EEVDF-specific task metrics */
	data.task_vruntime = curr->se.vruntime;
	data.task_deadline = curr->se.deadline;
	data.task_slice = curr->se.slice;
	data.task_vlag = curr->se.vlag;
	data.task_min_vruntime = curr->se.min_vruntime;

	data.task_nr_migrations = curr->se.nr_migrations;
	data.start_runtime = curr->se.exec_start;

	/* Runqueue data via se.cfs_rq (avoids broken rq->cfs offset) */
	struct cfs_rq *cfs = NULL;
	bpf_probe_read_kernel(&cfs, sizeof(cfs), &curr->se.cfs_rq);
	if (cfs) {
		bpf_probe_read_kernel(&data.src_rq_load,       sizeof(data.src_rq_load),       &cfs->load.weight);
		bpf_probe_read_kernel(&data.src_rq_load_avg,   sizeof(data.src_rq_load_avg),   &cfs->avg.load_avg);
		bpf_probe_read_kernel(&data.src_rq_nr_running, sizeof(data.src_rq_nr_running), &cfs->nr_running);
		bpf_probe_read_kernel(&data.src_rq_util_avg,   sizeof(data.src_rq_util_avg),   &cfs->avg.util_avg);
		bpf_probe_read_kernel(&data.cfs_min_vruntime,  sizeof(data.cfs_min_vruntime),  &cfs->min_vruntime);
		bpf_probe_read_kernel(&data.cfs_rb_num_nodes,  sizeof(data.cfs_rb_num_nodes),  &cfs->tasks_timeline.rb_root.rb_num_nodes);
	}

	data.numa_preferred_nid = curr->numa_preferred_nid;
	data.delta = bpf_ktime_get_ns() - curr->se.exec_start;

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
	u64 next_deadline = 0;
	u64 next_slice = 0;

	if (next) {
		bpf_probe_read_kernel(&next_pid, sizeof(next_pid), &next->pid);
		bpf_probe_read_kernel(&next_vruntime, sizeof(next_vruntime), &next->se.vruntime);
		bpf_probe_read_kernel(&next_deadline, sizeof(next_deadline), &next->se.deadline);
		bpf_probe_read_kernel(&next_slice, sizeof(next_slice), &next->se.slice);
	}
	data.next_pid = next_pid;
	data.next_vruntime = next_vruntime;
	data.next_deadline = next_deadline;
	data.next_slice = next_slice;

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
