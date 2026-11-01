-- Learn continuation: an answer may span several provider calls (automatic continuation after the per-call
-- output limit, or the owner's "Continue"). Every call keeps its own reserved/settled spend row, now linked to
-- its answer so the answer's total cost is exact. Additive only; earlier rows keep NULL links.

ALTER TABLE learn_spend ADD COLUMN answer_id TEXT;
ALTER TABLE learn_spend ADD COLUMN purpose TEXT CHECK(purpose IS NULL OR purpose IN ('answer','continuation'));
ALTER TABLE learn_spend ADD COLUMN reasoning_tokens INTEGER CHECK(reasoning_tokens IS NULL OR reasoning_tokens>=0);
ALTER TABLE learn_messages ADD COLUMN calls INTEGER CHECK(calls IS NULL OR (typeof(calls)='integer' AND calls>=0));
CREATE INDEX learn_spend_answer ON learn_spend(answer_id);

-- The settle-once guard now also freezes the new link columns.
DROP TRIGGER learn_spend_settle_once;
CREATE TRIGGER learn_spend_settle_once BEFORE UPDATE ON learn_spend
WHEN OLD.state='settled' OR NEW.state<>'settled' OR NEW.id<>OLD.id OR NEW.reserved_micros<>OLD.reserved_micros
  OR NEW.owner_id<>OLD.owner_id OR NEW.created_at<>OLD.created_at
  OR NEW.answer_id IS NOT OLD.answer_id OR NEW.purpose IS NOT OLD.purpose
BEGIN SELECT RAISE(ABORT, 'learn_spend_is_permanent'); END;
