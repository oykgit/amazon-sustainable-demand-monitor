-- DISARMED-only migration proposal. No production execution before separate approval.
BEGIN;
CREATE SCHEMA stage5g;
REVOKE ALL ON SCHEMA stage5g FROM PUBLIC;
CREATE TABLE stage5g.root_recovery (
 id integer PRIMARY KEY CHECK(id=1),
 state text NOT NULL CHECK(state IN ('DISARMED','ARMED','CLAIMED','DISPATCHED','COMPLETE','BLOCKED')),
 approved boolean NOT NULL DEFAULT false,
 prior_reviewed boolean NOT NULL DEFAULT false,
 terms_reference text,
 cost_reviewed boolean NOT NULL DEFAULT false,
 renewal_at timestamptz,
 expires_at timestamptz,
 balance_attested integer CHECK(balance_attested>=1),
 reserved integer NOT NULL DEFAULT 0 CHECK(reserved IN (0,1)),
 claimed_at timestamptz,
 dispatched_at timestamptz,
 finished_at timestamptz,
 reason text CHECK(reason IN ('BALANCE_UNKNOWN_OR_NEGATIVE','BLANK_CATEGORY_PLACEHOLDER_REVIEW','CONNECTION_RESET','CONNECT_TIMEOUT','DECOMPRESSED_BODY_LIMIT','DISPATCH_BLOCKED','DNS_FAILURE','DUPLICATE_JSON_KEY','ENVELOPE_ACCEPTED','EXPIRED_BEFORE_SEND','GZIP_DECODE_FAILURE','HTTP_ACCESS_NOT_GRANTED','HTTP_BAD_REQUEST','HTTP_FORBIDDEN','HTTP_GATEWAY_ERROR','HTTP_GATEWAY_TIMEOUT','HTTP_OTHER_NON_SUCCESS','HTTP_PARAMETER_OR_METHOD_REJECTED','HTTP_PROVIDER_ERROR','HTTP_TIMEOUT','HTTP_TOKENS_OR_RATE_LIMIT','HTTP_UNAUTHORIZED','HTTP_UNAVAILABLE','INSUFFICIENT_SECOND_REQUEST_BALANCE','INVALID_BROWSE_FLAG','INVALID_CATEGORY_IDENTITY','INVALID_CATEGORY_MAP','INVALID_CHILDREN','INVALID_HTTP_STATUS','INVALID_JSON','INVALID_NAME','INVALID_PARENT','INVALID_REQUEST_KIND','INVALID_RESPONSE','INVALID_RESPONSE_SIZE','INVALID_ROOT_RESPONSE','INVALID_SYNTHETIC_INPUT','INVALID_TEXT_ENCODING','LEDGER_GATE_UNCONFIRMED','NONFINITE_JSON','READ_TIMEOUT','TIME_LIMIT','TLS_FAILURE','TOKEN_ACCOUNTING_UNEXPECTED','TRANSPORT_UNCERTAIN','UNEXPECTED_CATEGORY','UNKNOWN_VALIDATION_FAILURE','UNSUPPORTED_ENCODING','WIRE_LIMIT_OR_INVALID_TYPE','WRONG_MARKET')),
 actual integer CHECK(actual BETWEEN 0 AND 1)
);
INSERT INTO stage5g.root_recovery(id,state) VALUES(1,'DISARMED');
REVOKE ALL ON TABLE stage5g.root_recovery FROM PUBLIC,monitor_ingestion,monitor_reader;
CREATE FUNCTION stage5g.ready() RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT 1 FROM stage5g.root_recovery r CROSS JOIN stage5d.control c
 CROSS JOIN stage5e.policy p WHERE r.id=1 AND c.id=1 AND p.id=1
 AND c.state='BLOCKED' AND c.reserved=2 AND c.claimed_at IS NOT NULL
 AND c.finished_at IS NOT NULL AND c.first_actual IS NULL AND c.second_actual IS NULL
 AND NOT EXISTS(SELECT 1 FROM stage5e.evidence)
 AND p.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND r.approved AND r.prior_reviewed AND r.cost_reviewed AND r.balance_attested>=1
 AND length(trim(r.terms_reference)) BETWEEN 1 AND 300
 AND r.expires_at>clock_timestamp() AND r.expires_at<=clock_timestamp()+interval '1 hour'
 AND r.expires_at<=r.renewal_at-interval '1 day');
$$;
CREATE FUNCTION stage5g.claim() RETURNS timestamptz
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE deadline timestamptz;
BEGIN
 UPDATE stage5g.root_recovery SET state='CLAIMED',reserved=1,claimed_at=clock_timestamp()
 WHERE id=1 AND state='ARMED' AND reserved=0 AND claimed_at IS NULL
 AND dispatched_at IS NULL AND finished_at IS NULL AND reason IS NULL AND actual IS NULL
 AND expires_at>clock_timestamp()+interval '60 seconds' AND stage5g.ready()
 RETURNING expires_at INTO deadline;
 RETURN deadline;
END $$;
CREATE FUNCTION stage5g.authorize_send() RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 UPDATE stage5g.root_recovery SET state='DISPATCHED',dispatched_at=clock_timestamp()
 WHERE id=1 AND state='CLAIMED' AND reserved=1 AND dispatched_at IS NULL
 AND expires_at>clock_timestamp()+interval '20 seconds' AND stage5g.ready();
 RETURN FOUND;
END $$;
CREATE FUNCTION stage5g.finish(outcome text,reported_actual integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF outcome IS NULL OR outcome NOT IN ('BALANCE_UNKNOWN_OR_NEGATIVE','BLANK_CATEGORY_PLACEHOLDER_REVIEW','CONNECTION_RESET','CONNECT_TIMEOUT','DECOMPRESSED_BODY_LIMIT','DISPATCH_BLOCKED','DNS_FAILURE','DUPLICATE_JSON_KEY','ENVELOPE_ACCEPTED','EXPIRED_BEFORE_SEND','GZIP_DECODE_FAILURE','HTTP_ACCESS_NOT_GRANTED','HTTP_BAD_REQUEST','HTTP_FORBIDDEN','HTTP_GATEWAY_ERROR','HTTP_GATEWAY_TIMEOUT','HTTP_OTHER_NON_SUCCESS','HTTP_PARAMETER_OR_METHOD_REJECTED','HTTP_PROVIDER_ERROR','HTTP_TIMEOUT','HTTP_TOKENS_OR_RATE_LIMIT','HTTP_UNAUTHORIZED','HTTP_UNAVAILABLE','INSUFFICIENT_SECOND_REQUEST_BALANCE','INVALID_BROWSE_FLAG','INVALID_CATEGORY_IDENTITY','INVALID_CATEGORY_MAP','INVALID_CHILDREN','INVALID_HTTP_STATUS','INVALID_JSON','INVALID_NAME','INVALID_PARENT','INVALID_REQUEST_KIND','INVALID_RESPONSE','INVALID_RESPONSE_SIZE','INVALID_ROOT_RESPONSE','INVALID_SYNTHETIC_INPUT','INVALID_TEXT_ENCODING','LEDGER_GATE_UNCONFIRMED','NONFINITE_JSON','READ_TIMEOUT','TIME_LIMIT','TLS_FAILURE','TOKEN_ACCOUNTING_UNEXPECTED','TRANSPORT_UNCERTAIN','UNEXPECTED_CATEGORY','UNKNOWN_VALIDATION_FAILURE','UNSUPPORTED_ENCODING','WIRE_LIMIT_OR_INVALID_TYPE','WRONG_MARKET')
 OR (reported_actual IS NOT NULL AND reported_actual NOT BETWEEN 0 AND 1)
 OR (outcome='ENVELOPE_ACCEPTED' AND reported_actual IS NULL)
 THEN RETURN false; END IF;
 UPDATE stage5g.root_recovery
 SET state=CASE WHEN outcome='ENVELOPE_ACCEPTED' THEN 'COMPLETE' ELSE 'BLOCKED' END,
     reason=outcome,actual=reported_actual,finished_at=clock_timestamp()
 WHERE id=1 AND reserved=1 AND finished_at IS NULL
 AND ((state='DISPATCHED' AND dispatched_at IS NOT NULL)
   OR (state='CLAIMED' AND dispatched_at IS NULL AND outcome<>'ENVELOPE_ACCEPTED'
       AND reported_actual IS NULL));
 RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION stage5g.ready(),stage5g.claim(),stage5g.authorize_send(),stage5g.finish(text,integer) FROM PUBLIC;
GRANT USAGE ON SCHEMA stage5g TO monitor_ingestion;
GRANT EXECUTE ON FUNCTION stage5g.claim(),stage5g.authorize_send(),stage5g.finish(text,integer) TO monitor_ingestion;
COMMIT;
