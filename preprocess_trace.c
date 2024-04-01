#include <uapi/linux/ptrace.h>
#include <linux/sched.h>
#include <linux/cpumask.h>
#include <linux/sched/idle.h> 
#include "/home/mauricio/Downloads/Packages/linux-5.15/kernel/sched/sched.h"
#include "fair.h"

/* Amount of bits assigned to fractional part */
const int scale = 16;
#define frac_mask (0xffffffff >> (32 - scale))
#define whole_mask (-1 ^ frac_mask)

#define DOUBLE_TO_FIXED(x) ((x) * (1 << scale))
#define FIXED_TO_DOUBLE(x) ((x) / (1 << scale))
#define INT_TO_FIXED(x) (x << scale)
#define FIXED_TO_INT(x) (x >> scale)
#define MULT(x, y) ((((x) >> 8) * ((y) >> 8)) >> 0)
#define DIV(x, y) (((x) << 8) / (y) << 8)
#define FRAC(x) ((x) & frac_mask)
#define WHOLE(x) ((x) & whole_mask)

#define I_ROWS 1
#define I_COLUMNS 19

struct data_t {
	u64 pid;
	u64 ts;
	unsigned long long task_load;
	unsigned long long task_load_avg;
	unsigned long long task_util_avg;
	unsigned long long dst_rq_load;
	unsigned long long dst_rq_load_avg;
	unsigned long long dst_rq_nr_running;
	unsigned long long dst_rq_util_avg;
	unsigned long long src_rq_load;
	unsigned long long src_rq_load_avg;
	unsigned long long src_rq_nr_running;
	unsigned long long src_rq_util_avg;
	u64 task_vruntime;
	u64 task_nr_migrations;
	u64 start_runtime;
	unsigned long long imbalance;
	unsigned long long sd_cache_nice_tries;
	s64 delta;
	unsigned long long src_cpu;
	unsigned long long dst_cpu;
	int return_value;
};

/* max() function for fixed-point numbers */
/*int fixed_max (int a, int b) {
	if (WHOLE(a) == WHOLE(b))
		return FRAC(b) > FRAC(a);
	else
		return WHOLE (b) > WHOLE(a);
}*/

/* Like strcpy but implemented by me because of lack of standard libraries */
static int copy (char *dst, char *src, u32 size) {
	for (int i = 0; i < size; ++i) {
		dst[i] = src[i];
	}
	return size;
}

/* Recollected (relevant) data encapsulated in a struct. */

BPF_PERF_OUTPUT(events);

BPF_HASH (data_hash, int, struct data_t);

/* Kprobe meant to be inserted on every call to can_migrate_task() */
int preprocess (struct pt_regs *ctx, struct task_struct *p, 
				 struct lb_env *env) {
	/* Task in question's data->loading */
	struct data_t data = {0, 0, 0, 0, 0, 0};
	int key = 1;
		
	/* Preprocess */
	unsigned long long pid = INT_TO_FIXED (p->pid);
	pid = DIV (pid, INT_TO_FIXED (100));
	unsigned long long task_load_avg = INT_TO_FIXED (p->se.avg.load_avg);
	task_load_avg = DIV(task_load_avg, INT_TO_FIXED (10));
	unsigned long long ts = INT_TO_FIXED (data.ts);
	ts = DIV (ts, INT_TO_FIXED(1000)); /*-9*/
	unsigned long long task_util_avg = INT_TO_FIXED (p->se.avg.util_avg);
	task_util_avg = DIV (task_util_avg, INT_TO_FIXED (10));
	unsigned long long task_vruntime = p->se.vruntime;
	task_vruntime = task_vruntime / 100000000000;
	unsigned long long task_nr_migrations = p->se.nr_migrations;
	task_nr_migrations = task_nr_migrations / 100000;
	unsigned long long imbalance = env->imbalance;
	imbalance = imbalance / 100;
	unsigned long long start_runtime = p->se.exec_start;
	start_runtime = start_runtime / 1000000000000;
	unsigned long long src_rq_load = env->src_rq->cfs.load.weight;
	src_rq_load = src_rq_load / 10000000;
	unsigned long long src_rq_load_avg = env->src_rq->cfs.avg.load_avg;
	src_rq_load_avg = src_rq_load_avg / 100;
	unsigned long long src_rq_nr_running = env->src_rq->cfs.nr_running;
	src_rq_nr_running = src_rq_nr_running / 1;
	unsigned long long src_rq_util_avg = env->src_rq->cfs.avg.util_avg;
	src_rq_util_avg = src_rq_util_avg / 1000;
	unsigned long long dst_rq_load = env->dst_rq->cfs.load.weight;
	dst_rq_load = dst_rq_load / 1000000;
	unsigned long long dst_rq_load_avg = env->dst_rq->cfs.avg.load_avg;
	dst_rq_load_avg = dst_rq_load_avg / 100;
	unsigned long long dst_rq_nr_running = env->dst_rq->cfs.nr_running;
	dst_rq_nr_running = dst_rq_nr_running / 1;
	unsigned long long dst_rq_util_avg = env->dst_rq->cfs.avg.util_avg;
	dst_rq_util_avg = dst_rq_util_avg / 100;
	unsigned long long sd_cache_nice_tries = env->sd->cache_nice_tries;
	sd_cache_nice_tries = sd_cache_nice_tries / 1;
	unsigned long long delta = env->src_rq->clock_task - p->se.exec_start;
	delta = delta / 1000000000000;
	unsigned long long src_cpu = env->src_cpu;
	src_cpu = src_cpu / 1;
	unsigned long long dst_cpu = env->dst_cpu;
	dst_cpu = dst_cpu / 1;

	/*data.pid = pid;
	data.task_load_avg = task_load_avg;
	data.ts = ts;
	data.task_util_avg = task_util_avg;*/
	data.task_vruntime = task_vruntime;
	data.task_nr_migrations = task_nr_migrations;
	data.imbalance = imbalance;
	data.start_runtime = start_runtime;
	data.src_rq_load = src_rq_load;
	data.src_rq_load_avg = src_rq_load_avg;
	data.src_rq_nr_running = src_rq_nr_running;
	data.src_rq_util_avg = src_rq_util_avg;
	data.dst_rq_load = dst_rq_load;
	data.dst_rq_load_avg = dst_rq_load_avg;
	data.dst_rq_nr_running = dst_rq_nr_running;
	data.dst_rq_util_avg = dst_rq_util_avg;
	data.sd_cache_nice_tries = sd_cache_nice_tries;
	data.delta = delta;
	data.src_cpu = src_cpu;
	data.dst_cpu = dst_cpu;

	data_hash.update (&key, &data);
	return 0;
}

/* Kretprobe meant to be inserted on every function return of
 * can_migrate_task() */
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
