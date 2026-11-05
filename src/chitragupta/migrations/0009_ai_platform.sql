-- AI platform (Learn/Research/Ask plan S3). Additive; earlier migrations unchanged. Local backend only.
-- Every Sarvam call (105B or Prism) stays on the one ledger, learn_spend: reserved at its worst case before it
-- is sent, settled exactly once, never deleted. Rows now also say which feature spent it (learn, ask, research,
-- organize, connections), which run (a research run, an Ask answer) and which step (answer, plan, relevance,
-- claim_check, …), so per-feature and per-run caps can be enforced on top of the shared allowance.
ALTER TABLE learn_spend ADD COLUMN feature TEXT
    CHECK(feature IS NULL OR feature IN ('learn','ask','research','organize','connections'));
ALTER TABLE learn_spend ADD COLUMN run_id TEXT CHECK(run_id IS NULL OR length(run_id) BETWEEN 1 AND 64);
ALTER TABLE learn_spend ADD COLUMN step TEXT CHECK(step IS NULL OR length(step) BETWEEN 1 AND 40);
CREATE INDEX learn_spend_feature ON learn_spend(owner_id, feature, state);
CREATE INDEX learn_spend_run ON learn_spend(run_id);

-- Tag existing rows once (the settle-once guard is lifted only for this backfill, then restored, now also
-- freezing the new columns).
DROP TRIGGER learn_spend_settle_once;
UPDATE learn_spend SET feature='organize'
    WHERE id IN (SELECT spend_id FROM provider_spend_tags WHERE kind='organize_decide');
UPDATE learn_spend SET feature='research', run_id=(SELECT r.id FROM research_runs r WHERE r.spend_id=learn_spend.id)
    WHERE feature IS NULL AND id IN (SELECT spend_id FROM research_runs WHERE spend_id IS NOT NULL);
UPDATE learn_spend SET feature='learn' WHERE feature IS NULL AND answer_id IS NOT NULL;
CREATE TRIGGER learn_spend_settle_once BEFORE UPDATE ON learn_spend
WHEN OLD.state='settled' OR NEW.state<>'settled' OR NEW.id<>OLD.id OR NEW.reserved_micros<>OLD.reserved_micros
  OR NEW.owner_id<>OLD.owner_id OR NEW.created_at<>OLD.created_at
  OR NEW.answer_id IS NOT OLD.answer_id OR NEW.purpose IS NOT OLD.purpose
  OR NEW.feature IS NOT OLD.feature OR NEW.run_id IS NOT OLD.run_id OR NEW.step IS NOT OLD.step
BEGIN SELECT RAISE(ABORT, 'learn_spend_is_permanent'); END;

-- Owner-set limits inside the shared allowance. NULL means "no limit beyond the shared allowance".
-- run_cap_micros is the default limit for one run of the feature (a research run, an Ask answer).
CREATE TABLE ai_budgets (
    owner_id TEXT NOT NULL,
    feature TEXT NOT NULL CHECK(feature IN ('learn','ask','research','organize','connections')),
    cap_micros INTEGER CHECK(cap_micros IS NULL OR (typeof(cap_micros)='integer' AND cap_micros>=0)),
    request_cap INTEGER CHECK(request_cap IS NULL OR (typeof(request_cap)='integer' AND request_cap>=0)),
    run_cap_micros INTEGER CHECK(run_cap_micros IS NULL OR (typeof(run_cap_micros)='integer' AND run_cap_micros>=0)),
    version INTEGER NOT NULL CHECK(version>=1),
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, feature)
) WITHOUT ROWID;
