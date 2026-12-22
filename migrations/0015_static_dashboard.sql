-- Retire browser access, including sessions from previous dashboard builds.
REVOKE ALL ON public.athlete_entries, public.routine_log, public.training_drafts,
    public.training_owner FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.approve_training_draft(text),
    public.is_training_owner() FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON public.routine_log, public.athlete_entries TO service_role;
