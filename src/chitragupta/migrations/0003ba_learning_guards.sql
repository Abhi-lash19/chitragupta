-- Phase 3A self-review repairs (additive; 0003/0003a/0003b stay byte-identical).
-- D1: INSERT OR REPLACE through a secondary unique key (the current-card index, a run's work identity,
--     a policy version or the active policy) silently deleted the protected row, even with foreign keys off.
-- D2: accounting rows could be rewritten to reset spend, caps, holds or prices.
-- D3: re-selecting a revision restores that revision's newest card (stale -> current) instead of leaving
--     completed work with no current card.
CREATE TRIGGER knowledge_cards_one_current BEFORE INSERT ON knowledge_cards
WHEN NEW.state='current' AND EXISTS (SELECT 1 FROM knowledge_cards WHERE owner_id=NEW.owner_id
                                     AND item_id=NEW.item_id AND state='current')
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER analysis_runs_no_identity_replace BEFORE INSERT ON analysis_runs
WHEN EXISTS (SELECT 1 FROM analysis_runs WHERE owner_id=NEW.owner_id AND item_id=NEW.item_id
             AND revision_id=NEW.revision_id AND task=NEW.task AND config_hash=NEW.config_hash
             AND generation=NEW.generation)
  OR (NEW.client_operation_id IS NOT NULL AND EXISTS (SELECT 1 FROM analysis_runs WHERE owner_id=NEW.owner_id
      AND client_operation_id=NEW.client_operation_id))
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
CREATE TRIGGER analysis_policies_no_replace BEFORE INSERT ON analysis_policies
WHEN EXISTS (SELECT 1 FROM analysis_policies WHERE id=NEW.id OR rowid=NEW.rowid
             OR (owner_id=NEW.owner_id AND version=NEW.version)
             OR (NEW.state='active' AND owner_id=NEW.owner_id AND state='active'))
BEGIN SELECT RAISE(ABORT, 'immutable_policy'); END;
-- A policy version is fixed; only active -> superseded/revoked may change.
CREATE TRIGGER analysis_policies_state_only BEFORE UPDATE ON analysis_policies
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.id IS NOT OLD.id OR NEW.version IS NOT OLD.version
  OR NEW.provider IS NOT OLD.provider OR NEW.fake IS NOT OLD.fake OR NEW.config_hash IS NOT OLD.config_hash
  OR NEW.disclose_source IS NOT OLD.disclose_source OR NEW.persist_cards IS NOT OLD.persist_cards
  OR NEW.persist_categories IS NOT OLD.persist_categories OR NEW.currency IS NOT OLD.currency
  OR NEW.price_in_mtok_micros IS NOT OLD.price_in_mtok_micros
  OR NEW.price_out_mtok_micros IS NOT OLD.price_out_mtok_micros OR NEW.margin_percent IS NOT OLD.margin_percent
  OR NEW.max_input_tokens IS NOT OLD.max_input_tokens OR NEW.max_output_tokens IS NOT OLD.max_output_tokens
  OR NEW.day_cap_micros IS NOT OLD.day_cap_micros OR NEW.batch_cap_micros IS NOT OLD.batch_cap_micros
  OR NEW.session_cap_micros IS NOT OLD.session_cap_micros OR NEW.day_request_cap IS NOT OLD.day_request_cap
  OR NEW.expires_at IS NOT OLD.expires_at OR NEW.created_at IS NOT OLD.created_at
  OR NOT (NEW.state=OLD.state OR (OLD.state='active' AND NEW.state IN ('superseded','revoked')))
BEGIN SELECT RAISE(ABORT, 'immutable_policy'); END;
-- Spend and request counts only grow; the cap, currency and key of a period never change.
CREATE TRIGGER learning_budgets_monotonic BEFORE UPDATE ON learning_budgets
WHEN NEW.budget_account IS NOT OLD.budget_account OR NEW.kind IS NOT OLD.kind
  OR NEW.period_key IS NOT OLD.period_key OR NEW.currency IS NOT OLD.currency
  OR NEW.cap_micros IS NOT OLD.cap_micros OR NEW.cap_requests IS NOT OLD.cap_requests
  OR NEW.spent_micros < OLD.spent_micros OR NEW.used_requests < OLD.used_requests
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
-- A hold only closes once (held -> settled/released); its amount and binding never change.
CREATE TRIGGER budget_reservations_close_once BEFORE UPDATE ON budget_reservations
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.run_id IS NOT OLD.run_id OR NEW.ordinal IS NOT OLD.ordinal
  OR NEW.kind IS NOT OLD.kind OR NEW.budget_account IS NOT OLD.budget_account
  OR NEW.period_key IS NOT OLD.period_key OR NEW.amount_micros IS NOT OLD.amount_micros
  OR NOT (OLD.state='held' AND NEW.state IN ('held','settled','released'))
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER budget_reservations_no_replace BEFORE INSERT ON budget_reservations
WHEN EXISTS (SELECT 1 FROM budget_reservations WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id
             AND ordinal=NEW.ordinal AND kind=NEW.kind)
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER workflow_budget_links_close_once BEFORE UPDATE ON workflow_budget_links
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.run_id IS NOT OLD.run_id OR NEW.ordinal IS NOT OLD.ordinal
  OR NEW.kind IS NOT OLD.kind OR NEW.budget_account IS NOT OLD.budget_account
  OR NEW.period_key IS NOT OLD.period_key OR NEW.amount_micros IS NOT OLD.amount_micros
  OR NOT (OLD.state='held' AND NEW.state IN ('held','settled','released'))
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER workflow_budget_links_no_replace BEFORE INSERT ON workflow_budget_links
WHEN EXISTS (SELECT 1 FROM workflow_budget_links WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id
             AND ordinal=NEW.ordinal AND kind=NEW.kind)
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER learning_batches_no_replace BEFORE INSERT ON learning_batches
WHEN EXISTS (SELECT 1 FROM learning_batches WHERE id=NEW.id OR rowid=NEW.rowid
             OR (NEW.client_operation_id IS NOT NULL AND owner_id=NEW.owner_id
                 AND client_operation_id=NEW.client_operation_id))
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
CREATE TRIGGER learning_batch_items_no_replace BEFORE INSERT ON learning_batch_items
WHEN EXISTS (SELECT 1 FROM learning_batch_items WHERE owner_id=NEW.owner_id AND batch_id=NEW.batch_id
             AND item_id=NEW.item_id)
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
-- D3: stale -> current only for the item's currently selected revision; content still never changes.
DROP TRIGGER knowledge_cards_state_only;
CREATE TRIGGER knowledge_cards_state_only BEFORE UPDATE ON knowledge_cards
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.id IS NOT OLD.id OR NEW.item_id IS NOT OLD.item_id
  OR NEW.revision_id IS NOT OLD.revision_id OR NEW.run_id IS NOT OLD.run_id
  OR NEW.contract_version IS NOT OLD.contract_version OR NEW.title IS NOT OLD.title
  OR NEW.blocks_json IS NOT OLD.blocks_json OR NEW.limitations_json IS NOT OLD.limitations_json
  OR NEW.abstained IS NOT OLD.abstained OR NEW.outcome IS NOT OLD.outcome OR NEW.fake IS NOT OLD.fake
  OR NEW.created_at IS NOT OLD.created_at
  OR NOT ((OLD.state='current' AND NEW.state IN ('current','stale','superseded'))
          OR (OLD.state='stale' AND NEW.state IN ('stale','superseded'))
          OR (OLD.state='stale' AND NEW.state='current' AND EXISTS (SELECT 1 FROM items i WHERE
              i.owner_id=OLD.owner_id AND i.id=OLD.item_id AND i.current_revision_id=OLD.revision_id))
          OR (OLD.state='superseded' AND NEW.state='superseded'))
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
