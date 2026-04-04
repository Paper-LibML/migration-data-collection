/* Minimal struct cfs_rq for BPF - only fields we access */
struct cfs_rq {
    struct load_weight load;
    unsigned int nr_running;
    struct sched_avg avg;
    char __padding[512];
};

/* Minimal struct rq for BPF - only fields we access */
struct rq {
    unsigned int nr_running;
    unsigned int cpu;
    struct cfs_rq cfs;
    u64 clock_task;
    char __padding[1024];
};

struct rq_flags {
    unsigned long flags;
};

enum group_type {
    group_other = 0,
    group_misfit_task,
    group_imbalanced,
    group_overloaded,
};

enum fbq_type { regular, remote, all };
