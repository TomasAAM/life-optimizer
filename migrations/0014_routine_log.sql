CREATE TABLE public.routine_log (
    day date PRIMARY KEY,
    completed text[] NOT NULL DEFAULT '{}' CHECK (cardinality(completed) <= 12),
    pain text NOT NULL DEFAULT '' CHECK (pain IN ('','none','mild','stopped')),
    next_day text NOT NULL DEFAULT '' CHECK (next_day IN ('','better','same','worse')),
    note text NOT NULL DEFAULT '' CHECK (char_length(note) <= 500)
);
ALTER TABLE public.routine_log ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.routine_log FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.routine_log TO service_role;
GRANT SELECT, INSERT, UPDATE ON public.routine_log TO authenticated;
CREATE POLICY owner_routines ON public.routine_log FOR ALL TO authenticated
    USING ((SELECT public.is_training_owner()))
    WITH CHECK ((SELECT public.is_training_owner()));
