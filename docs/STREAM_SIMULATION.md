# Stream simulation

The CLI runs in the foreground. Ctrl+C stops replay and retains committed batches. Python callers can supply a stop callback. Defaults use 500 records per batch, seed 42 and no pause. Set `pause_seconds` in TOML to pace processing or use `--batch-size` and `--delay` to override the default batch size and logical label delay. The last partial batch is included.

- **Stable** draws from initial training with replacement and suppresses labels. It estimates alert behavior under reference sampling. Independence from the reference is absent.
- **Natural** reads official replay records in source order, with observations unchanged. Historical targets become visible to performance queries after the logical delay.
- **Gradual** increases age everywhere starting at batch 4 by three years per elapsed batch, capped at 120.
- **Sudden** increases age by 25 years starting at batch 4, capped at 120.
- **Categorical** replaces job with `synthetic_role` for seeded 35% Bernoulli draws starting at batch 4.
- **Quality** replaces ages with NaN for seeded 35% Bernoulli draws starting at batch 4.
- **Delayed** uses natural observations with a four-batch delay, seeded 80% label availability and no end flush under default settings.

Feature mutation scenarios suppress labels across the run. Historical outcomes cannot establish performance for transformed records. Mutations are applied on top of evolving chronological replay, so pre-onset and companion-feature alerts can reflect real replay structure. With labels enabled, inference commits before release. Normal completion optionally advances logical sequence to deliver the last outstanding cohorts. Stopped runs leave pending labels unreleased. Pending counts cover scheduled labels only. Unavailable labels were withheld by scenario design. Concept drift is outside these scenarios because there is no validated changed label mechanism.
