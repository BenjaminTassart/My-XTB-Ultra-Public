-- Installation sur la base de l'application, une fois pg_cron et pg_net disponibles.
-- Le rôle propriétaire exécute la fonction. Aucun droit applicatif supplémentaire.
create schema xtb_scheduler;
revoke all on schema xtb_scheduler from public, anon, authenticated;

create function xtb_scheduler.dispatch_alerts(probe boolean default false)
returns text language plpgsql security invoker set search_path = ''
as $job$
declare
    instant timestamptz := clock_timestamp();
    utc_now timestamp := instant at time zone 'UTC';
    stamp double precision := extract(epoch from instant);
    code text;
    reference text;
    delivery_key text := 'scheduler:alerts:delivery';
begin
    if not probe then
        -- Dix minutes après les créneaux GitHub, avec cinq minutes de tolérance.
        if extract(isodow from utc_now) > 5 or extract(hour from utc_now) not between 7 and 21
           or floor(extract(minute from utc_now))::integer % 30 not between 17 and 21 then
            return 'outside';
        end if;
        if not pg_catalog.pg_try_advisory_xact_lock(1440292021, 41) then
            return 'busy';
        end if;
        if not exists (select 1 from public.alerts where triggered_at is null or recurring) then
            code := 'idle';
        elsif exists (select 1 from public.cache where key = 'task:alerts'
                      and fetched_at between stamp - 1200 and stamp and payload in ('"ok"', '"warning"')) then
            code := 'recent';
        elsif exists (select 1 from public.cache where key = delivery_key
                      and fetched_at between stamp - 300 and stamp) then
            return 'pending';
        else
            code := 'pending';
        end if;
        insert into public.cache as c (key, payload, fetched_at)
        values ('scheduler:alerts:status', code, stamp)
        on conflict (key) do update set payload = excluded.payload, fetched_at = excluded.fetched_at;
        if code <> 'pending' then
            return code;
        end if;
    else
        delivery_key := 'scheduler:alerts:probe';
    end if;
    -- Référence éphémère valable pour une seule réception. Aucun secret permanent.
    reference := replace(gen_random_uuid()::text, '-', '');
    insert into public.cache (key, payload, fetched_at)
    values (delivery_key, encode(sha256(convert_to(reference, 'UTF8')), 'hex'), stamp)
    on conflict (key) do update set payload = excluded.payload, fetched_at = excluded.fetched_at;
    perform net.http_post(
        url := 'https://my-xtb-ultra.onrender.com/api/tasks/fallback-alerts',
        headers := jsonb_build_object('Content-Type', 'application/json', 'X-XTB-Delivery', reference),
        body := '{}'::jsonb,
        timeout_milliseconds := 240000);
    return case when probe then 'probe' else 'pending' end;
end;
$job$;
revoke all on function xtb_scheduler.dispatch_alerts(boolean) from public, anon, authenticated;
