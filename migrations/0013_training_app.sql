-- Requires 0012. No account is authorized until the owner is bound explicitly.
BEGIN;
CREATE TABLE public.training_owner (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    account uuid UNIQUE NOT NULL REFERENCES auth.users(id)
);
CREATE TABLE public.athlete_entries (
    kind text NOT NULL CHECK (kind IN ('checkout','availability','benchmark','adjustment','objective')),
    day date NOT NULL,
    body jsonb NOT NULL CHECK (jsonb_typeof(body) = 'object' AND octet_length(body::text) <= 64000),
    PRIMARY KEY (kind, day)
);
CREATE TABLE public.training_drafts (
    week_start date PRIMARY KEY,
    digest text NOT NULL UNIQUE,
    proposal jsonb NOT NULL,
    published_at timestamptz
);
ALTER TABLE public.training_owner ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.athlete_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.training_drafts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.training_owner, public.athlete_entries, public.training_drafts
    FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON public.training_owner, public.athlete_entries,
    public.training_drafts TO service_role;

CREATE FUNCTION public.is_training_owner() RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
    SELECT EXISTS (SELECT 1 FROM public.training_owner WHERE account = auth.uid());
$$;
REVOKE ALL ON FUNCTION public.is_training_owner() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.is_training_owner() TO authenticated;

GRANT SELECT ON public.athlete_entries TO anon, authenticated;
GRANT INSERT, UPDATE ON public.athlete_entries TO authenticated;
CREATE POLICY read_training ON public.athlete_entries FOR SELECT TO anon, authenticated
    USING (true);
CREATE POLICY log_training ON public.athlete_entries FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_training_owner()));
CREATE POLICY edit_training ON public.athlete_entries FOR UPDATE TO authenticated
    USING ((SELECT public.is_training_owner()))
    WITH CHECK ((SELECT public.is_training_owner()));

GRANT SELECT ON public.training_drafts TO authenticated;
CREATE POLICY review_training ON public.training_drafts FOR SELECT TO authenticated
    USING ((SELECT public.is_training_owner()));

CREATE FUNCTION public.approve_training_draft(reviewed_digest text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    draft public.training_drafts;
BEGIN
    IF NOT public.is_training_owner() THEN
        RAISE EXCEPTION 'Owner required';
    END IF;
    SELECT * INTO STRICT draft FROM public.training_drafts
        WHERE digest = reviewed_digest AND published_at IS NULL FOR UPDATE;
    IF draft.week_start IS DISTINCT FROM (draft.proposal->'header'->>'week_start')::date THEN
        RAISE EXCEPTION 'Invalid draft date';
    END IF;
    PERFORM public.publish_training_week(draft.proposal, draft.digest);
    UPDATE public.training_drafts SET published_at = now() WHERE digest = reviewed_digest;
END;
$$;
REVOKE ALL ON FUNCTION public.approve_training_draft(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.approve_training_draft(text) TO authenticated;
COMMIT;
