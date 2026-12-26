-- DormMonitor: latest status only. No audio or transcript is stored.
-- Run through tools/setup_cloud.py; each STEP is sent as an individual SQL command.

-- STEP 01
CREATE TABLE IF NOT EXISTS public.dm_status (
    id SMALLINT PRIMARY KEY CHECK (id = 1),
    state TEXT NOT NULL CHECK (state IN ('quiet', 'speech', 'loud', 'noise', 'unavailable')),
    quiet_seconds INTEGER NOT NULL DEFAULT 0 CHECK (quiet_seconds BETWEEN 0 AND 86400),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    client_time TEXT
);

-- STEP 02
CREATE TABLE IF NOT EXISTS public.dm_secret (
    id SMALLINT PRIMARY KEY CHECK (id = 1),
    write_key TEXT NOT NULL,
    read_key TEXT NOT NULL
);

-- STEP 03
ALTER TABLE public.dm_status ENABLE ROW LEVEL SECURITY;

-- STEP 04
ALTER TABLE public.dm_secret ENABLE ROW LEVEL SECURITY;

-- STEP 05
REVOKE ALL ON TABLE public.dm_status FROM PUBLIC, anon, authenticated;

-- STEP 06
REVOKE ALL ON TABLE public.dm_secret FROM PUBLIC, anon, authenticated;

-- STEP 07
INSERT INTO public.dm_secret (id, write_key, read_key)
VALUES (1, '__WRITE_KEY__', '__READ_KEY__')
ON CONFLICT (id) DO UPDATE
SET write_key = EXCLUDED.write_key,
    read_key = EXCLUDED.read_key;

-- STEP 08
CREATE OR REPLACE FUNCTION public.dm_push(
    p_key TEXT,
    p_state TEXT,
    p_quiet_seconds INTEGER,
    p_client_time TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $function$
DECLARE
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    IF p_key IS NULL OR NOT EXISTS (
        SELECT 1 FROM public.dm_secret
        WHERE id = 1 AND write_key = p_key
    ) THEN
        RAISE EXCEPTION 'Unauthorized' USING ERRCODE = '42501';
    END IF;

    IF p_state IS NULL OR p_state NOT IN (
        'quiet', 'speech', 'loud', 'noise', 'unavailable'
    ) THEN
        RAISE EXCEPTION 'Invalid state' USING ERRCODE = '22023';
    END IF;

    IF p_quiet_seconds IS NULL OR p_quiet_seconds < 0 OR p_quiet_seconds > 86400 THEN
        RAISE EXCEPTION 'Invalid quiet_seconds' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.dm_status (
        id, state, quiet_seconds, updated_at, client_time
    )
    VALUES (
        1,
        p_state,
        CASE WHEN p_state = 'quiet' THEN p_quiet_seconds ELSE 0 END,
        v_now,
        left(coalesce(p_client_time, ''), 40)
    )
    ON CONFLICT (id) DO UPDATE SET
        state = EXCLUDED.state,
        quiet_seconds = EXCLUDED.quiet_seconds,
        updated_at = EXCLUDED.updated_at,
        client_time = EXCLUDED.client_time;

    RETURN jsonb_build_object('ok', TRUE, 'updated_at', v_now);
END;
$function$;

-- STEP 09
CREATE OR REPLACE FUNCTION public.dm_get(p_key TEXT)
RETURNS JSONB
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $function$
DECLARE
    v_status JSONB;
BEGIN
    IF p_key IS NULL OR NOT EXISTS (
        SELECT 1 FROM public.dm_secret
        WHERE id = 1 AND read_key = p_key
    ) THEN
        RAISE EXCEPTION 'Unauthorized' USING ERRCODE = '42501';
    END IF;

    SELECT jsonb_build_object(
        'state', state,
        'quiet_seconds', quiet_seconds,
        'updated_at', updated_at,
        'client_time', client_time
    )
    INTO v_status
    FROM public.dm_status
    WHERE id = 1;

    RETURN jsonb_build_object('ok', TRUE, 'status', v_status);
END;
$function$;

-- STEP 10
REVOKE ALL ON FUNCTION public.dm_push(TEXT, TEXT, INTEGER, TEXT) FROM PUBLIC;

-- STEP 11
REVOKE ALL ON FUNCTION public.dm_get(TEXT) FROM PUBLIC;

-- STEP 12
GRANT EXECUTE ON FUNCTION public.dm_push(TEXT, TEXT, INTEGER, TEXT) TO anon, authenticated;

-- STEP 13
GRANT EXECUTE ON FUNCTION public.dm_get(TEXT) TO anon, authenticated;

-- STEP 14
GRANT USAGE ON SCHEMA public TO anon, authenticated;

-- STEP 15
NOTIFY pgrst, 'reload schema';
