-- Run once as the owner of the new, dedicated interopx database in a single transaction.
-- Provision the writer password separately. Never use the owner DSN in the app.
CREATE ROLE interopx_writer LOGIN NOINHERIT NOCREATEDB NOCREATEROLE CONNECTION LIMIT 8;
-- statement
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
-- statement
CREATE SCHEMA interopx;
-- statement
REVOKE ALL ON SCHEMA interopx FROM PUBLIC;
-- statement
CREATE TABLE interopx.records (
    account_id text NOT NULL,
    workspace_id text NOT NULL,
    target_id text NOT NULL,
    record_key text NOT NULL CHECK (octet_length(record_key) BETWEEN 1 AND 512),
    adapter_id text NOT NULL,
    batch_id text NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    inserted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, workspace_id, target_id, record_key)
);
-- statement
CREATE TABLE interopx.receipts (
    account_id text NOT NULL,
    workspace_id text NOT NULL,
    target_id text NOT NULL,
    adapter_id text NOT NULL,
    batch_id text NOT NULL,
    inserted integer NOT NULL,
    duplicates integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, workspace_id, batch_id)
);
-- statement
REVOKE ALL ON ALL TABLES IN SCHEMA interopx FROM PUBLIC, interopx_writer;
-- statement
CREATE FUNCTION interopx.publish(
    p_account text, p_workspace text, p_target text, p_adapter text, p_batch text, p_rows jsonb
) RETURNS TABLE(inserted integer, duplicates integer)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    n integer;
    added integer;
    previous interopx.receipts%ROWTYPE;
BEGIN
    IF p_account IS NULL OR p_account !~ '^[0-9a-f]{32}$'
        OR p_workspace IS NULL OR p_workspace !~ '^[0-9a-f]{32}$'
        OR p_target IS NULL OR p_target !~ '^[0-9a-f]{32}$'
        OR p_adapter IS NULL OR p_adapter !~ '^[0-9a-f]{32}$'
        OR p_batch IS NULL OR p_batch !~ '^[0-9a-f]{64}$'
        OR p_rows IS NULL OR jsonb_typeof(p_rows) <> 'object'
        OR octet_length(p_rows::text) > 524288 THEN
        RAISE EXCEPTION 'Invalid batch' USING ERRCODE = 'IX003';
    END IF;
    SELECT count(*) INTO n FROM jsonb_each(p_rows);
    IF n NOT BETWEEN 1 AND 200 OR EXISTS (
        SELECT 1 FROM jsonb_each(p_rows)
        WHERE jsonb_typeof(value) <> 'object' OR octet_length(key) NOT BETWEEN 1 AND 512
    ) THEN
        RAISE EXCEPTION 'Invalid rows' USING ERRCODE = 'IX003';
    END IF;

    -- One writer per account. Re-check all identities under the lock before acknowledging.
    PERFORM pg_advisory_xact_lock(hashtextextended(p_account, 0));
    SELECT * INTO previous FROM interopx.receipts
        WHERE account_id=p_account AND workspace_id=p_workspace AND batch_id=p_batch;
    IF FOUND THEN
        IF previous.target_id <> p_target OR previous.adapter_id <> p_adapter
           OR previous.inserted+previous.duplicates <> n OR EXISTS (
            SELECT 1 FROM jsonb_each(p_rows) r
            LEFT JOIN interopx.records t ON t.account_id=p_account
                AND t.workspace_id=p_workspace AND t.target_id=p_target AND t.record_key=r.key
            WHERE t.payload IS DISTINCT FROM r.value
        ) THEN
            RAISE EXCEPTION 'Batch conflict' USING ERRCODE = 'IX001';
        END IF;
        RETURN QUERY SELECT previous.inserted, previous.duplicates;
        RETURN;
    END IF;

    INSERT INTO interopx.records(account_id,workspace_id,target_id,record_key,adapter_id,batch_id,payload)
        SELECT p_account,p_workspace,p_target,key,p_adapter,p_batch,value FROM jsonb_each(p_rows)
        ON CONFLICT (account_id,workspace_id,target_id,record_key) DO NOTHING;
    GET DIAGNOSTICS added = ROW_COUNT;
    IF EXISTS (
        SELECT 1 FROM jsonb_each(p_rows) r
        JOIN interopx.records t ON t.account_id=p_account AND t.workspace_id=p_workspace
            AND t.target_id=p_target AND t.record_key=r.key
        WHERE t.payload IS DISTINCT FROM r.value
    ) THEN
        RAISE EXCEPTION 'Identity conflict' USING ERRCODE = 'IX001';
    END IF;
    IF (SELECT count(*) FROM interopx.records WHERE account_id=p_account) > 2000
        OR (SELECT count(*) FROM interopx.receipts WHERE account_id=p_account) >= 250
        OR (SELECT coalesce(sum(pg_column_size(payload)),0)
            FROM interopx.records WHERE account_id=p_account) > 4194304 THEN
        RAISE EXCEPTION 'Account limit' USING ERRCODE = 'IX002';
    END IF;
    INSERT INTO interopx.receipts(account_id,workspace_id,target_id,adapter_id,batch_id,inserted,duplicates)
        VALUES (p_account,p_workspace,p_target,p_adapter,p_batch,added,n-added);
    RETURN QUERY SELECT added, n-added;
END;
$$;
-- statement
REVOKE ALL ON FUNCTION interopx.publish(text,text,text,text,text,jsonb) FROM PUBLIC;
-- statement
GRANT USAGE ON SCHEMA interopx TO interopx_writer;
-- statement
GRANT EXECUTE ON FUNCTION interopx.publish(text,text,text,text,text,jsonb) TO interopx_writer;
-- statement
ALTER ROLE interopx_writer SET statement_timeout = '8s';
-- statement
ALTER ROLE interopx_writer SET idle_in_transaction_session_timeout = '10s';
