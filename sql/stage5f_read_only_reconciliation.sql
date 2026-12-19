-- OWNER-ONLY READ-ONLY QUERY; do not execute transitions, reset or rearm.
-- Does not retrieve provider payload, token strings, credentials or message bodies.
SELECT c.state, c.reserved, c.first_actual, c.second_actual,
       c.claimed_at, c.finished_at, c.expires_at,
       stage5e.policy_ok() AS policy_ready,
       (SELECT count(*) FROM stage5e.evidence) AS private_evidence_count,
       CASE
         WHEN c.state='BLOCKED' AND c.first_actual IS NULL
           THEN 'FIRST_SETTLEMENT_NOT_RECORDED_COST_UNKNOWN'
         WHEN c.state IN ('BLOCKED','ROOT_OK','CLAIMED')
           THEN 'INCOMPLETE_OR_UNCERTAIN_NO_RETRY'
         WHEN c.state='COMPLETE' THEN 'ACCOUNTED_REVIEW_REQUIRED'
         ELSE 'REVIEW_CURRENT_CONTROL_STATE'
       END AS reconciliation_status,
       FALSE AS recovery_authorized
FROM stage5d.control c
WHERE c.id=1;
