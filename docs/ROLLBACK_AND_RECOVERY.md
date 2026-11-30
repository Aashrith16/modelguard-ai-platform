# Rollback and recovery

Rollback requires an explicit version and a reason. The target must appear in the local approval history and pass pinned MLflow loading, feature compatibility, threshold and representative inference checks. The new operation is journaled with its old alias and reference. Ordinary rollback cannot activate rejected or unverified versions.

SQLite and MLflow are separate systems. A separate SQLite writer lock serializes lifecycle operations within the configured workspace. A committed pending intent precedes the alias request. The active reference, approval history and terminal journal state commit together after the alias changes. A failure after alias mutation attempts compensation to the previous, loadable alias. If compensation also fails, the pending operation remains discoverable and a state/alias mismatch stops adaptive work.

Startup recovery reconciles pending operations. An alias still on the previous version records an interrupted operation. An alias on a loadable target finishes the existing intent. If that target is unreadable, recovery loads and restores the previous version. An unexpected alias requires operator review. All fault injection uses an isolated local registry. This design assumes cooperating callers use the same lock and excludes external alias mutations during transitions.

A second local writer lock serializes fitting. On the next batch-boundary request, an interrupted job is reconciled against the promotion journal. An applied promotion records the recovered outcome. Other incomplete jobs retain their evidence and become failed, releasing the resource slot.
