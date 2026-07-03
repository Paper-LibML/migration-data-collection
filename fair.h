/* Minimal struct cfs_rq for BPF, correctly laid out for Linux 6.12 with:
 * CONFIG_SCHED_CORE=y, CONFIG_SMP=y, CONFIG_64BIT=y, CONFIG_FAIR_GROUP_SCHED=y
 *
 * Offsets verified against kernel/sched/sched.h:
 *
 *   +0    load              struct load_weight  (8)
 *   +8    nr_running        unsigned int        (4)
 *   +12   h_nr_running      unsigned int        (4)
 *   +16   idle_nr_running   unsigned int        (4)
 *   +20   idle_h_nr_running unsigned int        (4)
 *   +24   avg_vruntime      s64                 (8)
 *   +32   avg_load          u64                 (8)
 *   +40   min_vruntime      u64                 (8)
 *   +48   forceidle_seq     unsigned int        (4)  [SCHED_CORE=y]
 *   +52   __pad_fi          u32                 (4)  padding for u64 alignment
 *   +56   min_vruntime_fi   u64                 (8)  [SCHED_CORE=y]
 *   +64   tasks_timeline    rb_root_cached      (24)
 *            +64  rb_root.rb_node       ptr (8)
 *            +72  rb_root.rb_num_nodes  u32 (4)
 *            +76  rb_root.__pad         u32 (4)
 *            +80  rb_leftmost           ptr (8)
 *   +88   curr              sched_entity *      (8)
 *   +96   next              sched_entity *      (8)
 *   +104..+127  implicit padding (____cacheline_aligned on sched_avg)
 *   +128  avg               struct sched_avg    (64) [SMP=y, cacheline-aligned]
 */
struct cfs_rq {
	struct load_weight    load;
	unsigned int          nr_running;
	unsigned int          h_nr_running;
	unsigned int          idle_nr_running;
	unsigned int          idle_h_nr_running;
	s64                   avg_vruntime;
	u64                   avg_load;
	u64                   min_vruntime;
	/* CONFIG_SCHED_CORE=y */
	unsigned int          forceidle_seq;
	u32                   __pad_fi;
	u64                   min_vruntime_fi;
	/* tasks_timeline: struct rb_root_cached */
	struct rb_root_cached tasks_timeline;
	struct sched_entity  *curr;
	struct sched_entity  *next;
	/* struct sched_avg avg is ____cacheline_aligned → compiler inserts 24B
	 * padding here (offset 104→128) — do not add explicit padding */
	struct sched_avg      avg;  /* CONFIG_SMP=y, starts at +128 */
	char                  __padding[512];
};

/* Opaque: all cfs_rq access goes through se.cfs_rq, not rq->cfs */
struct rq {
	char __opaque[8];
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
