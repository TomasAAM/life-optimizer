-- Install once before the first approved publication. Keep service-role access only.
BEGIN;
CREATE TABLE public.training_plan_revisions (
    revision text PRIMARY KEY,
    week_start date NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now(),
    proposal jsonb NOT NULL,
    prior_header jsonb,
    prior_sessions jsonb
);
ALTER TABLE public.training_plan_revisions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.training_plan_revisions FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON public.training_plan_revisions TO service_role;

CREATE FUNCTION public.publish_training_week(proposal jsonb, revision text)
RETURNS void LANGUAGE plpgsql SECURITY INVOKER SET search_path = public, pg_temp AS $$
DECLARE
    h public.training_plan_weeks;
    prior public.training_plan_weeks;
    items jsonb := proposal->'sessions';
    current_rows jsonb;
BEGIN
    h := jsonb_populate_record(NULL::public.training_plan_weeks, proposal->'header');
    IF h.week_start IS NULL OR extract(isodow FROM h.week_start) <> 1
       OR h.week_start < (now() AT TIME ZONE 'America/Santiago')::date
       OR jsonb_array_length(items) IS DISTINCT FROM 7
       OR (SELECT count(DISTINCT s.session_date)
           FROM jsonb_populate_recordset(NULL::public.planned_sessions, items) s
           WHERE s.week_start = h.week_start
             AND s.session_date BETWEEN h.week_start AND h.week_start + 6) <> 7 THEN
        RAISE EXCEPTION 'Invalid dated week';
    END IF;
    PERFORM pg_advisory_xact_lock(1277, h.week_start - date '2000-01-01');
    SELECT * INTO prior FROM public.training_plan_weeks WHERE week_start = h.week_start FOR UPDATE;
    IF prior.generated_at IS DISTINCT FROM (proposal->>'previous')::timestamptz THEN
        RAISE EXCEPTION 'Week changed since preview';
    END IF;
    SELECT jsonb_agg(to_jsonb(p) ORDER BY session_date) INTO current_rows
      FROM public.planned_sessions p WHERE p.week_start = h.week_start;
    INSERT INTO public.training_plan_revisions
        (revision, week_start, proposal, prior_header, prior_sessions)
        VALUES (revision, h.week_start, proposal, to_jsonb(prior), current_rows);
    h.generated_at := clock_timestamp();
    INSERT INTO public.training_plan_weeks SELECT h.*
    ON CONFLICT (week_start) DO UPDATE SET
        target_race = excluded.target_race, race_date = excluded.race_date,
        phase = excluded.phase, weeks_to_race = excluded.weeks_to_race,
        model = excluded.model, rationale = excluded.rationale, methodology = excluded.methodology,
        load_target_low = NULL, load_target_high = NULL,
        input_summary = excluded.input_summary, generated_at = excluded.generated_at;
    MERGE INTO public.planned_sessions p
    USING jsonb_populate_recordset(NULL::public.planned_sessions, items) s
    ON p.session_date = s.session_date AND p.week_start = s.week_start
    WHEN MATCHED THEN UPDATE SET
        session_type = s.session_type, title = s.title, zone = s.zone,
        intensity = s.intensity, prescription = s.prescription, purpose = s.purpose,
        hyrox_focus = s.hyrox_focus
    WHEN NOT MATCHED THEN INSERT
        (week_start, session_date, session_type, title, zone, intensity, prescription, purpose, hyrox_focus)
        VALUES (s.week_start, s.session_date, s.session_type, s.title, s.zone,
                s.intensity, s.prescription, s.purpose, s.hyrox_focus);
    IF (SELECT count(*) FROM public.planned_sessions WHERE week_start = h.week_start) <> 7 THEN
        RAISE EXCEPTION 'Conflicting existing day records';
    END IF;
END;
$$;
REVOKE ALL ON FUNCTION public.publish_training_week(jsonb, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.publish_training_week(jsonb, text) TO service_role;
COMMIT;
