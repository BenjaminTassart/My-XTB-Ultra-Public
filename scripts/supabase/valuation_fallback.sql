-- Même schéma privé et mêmes extensions que pour le secours des alertes.
create schema if not exists xtb_scheduler;
revoke all on schema xtb_scheduler from public, anon, authenticated;

create or replace function xtb_scheduler.dispatch_valuation(probe boolean default false)
returns text language plpgsql security invoker set search_path = ''
as $job$
declare
    instant timestamptz := clock_timestamp();
    utc_now timestamp := instant at time zone 'UTC';
    stamp double precision := extract(epoch from instant);
    delivery_key text := 'scheduler:valuation:delivery';
    reference text;
    last_run jsonb;
begin
    if not probe then
        if extract(hour from utc_now) not in (22, 23)
           or extract(minute from utc_now) not between 37 and 41 then
            return 'outside';
        end if;
        if not pg_catalog.pg_try_advisory_xact_lock(1440292021, 42) then
            return 'busy';
        end if;
        if not exists (select 1 from public.positions) and not exists (select 1 from public.cash) then
            return 'idle';
        end if;
        select payload::jsonb into last_run from public.cache where key = 'task:auto:valuation';
        if last_run ->> 'day' = to_char(utc_now, 'YYYY-MM-DD')
           and last_run ->> 'status' = 'ok'
           and last_run #>> '{counts,updated}' = '2' then
            return 'covered';
        end if;
        if exists (select 1 from public.cache where key = delivery_key
                   and fetched_at between stamp - 300 and stamp) then
            return 'pending';
        end if;
    else
        delivery_key := 'scheduler:valuation:probe';
    end if;
    reference := replace(gen_random_uuid()::text, '-', '');
    insert into public.cache (key, payload, fetched_at)
    values (delivery_key, encode(sha256(convert_to(reference, 'UTF8')), 'hex'), stamp)
    on conflict (key) do update set payload = excluded.payload, fetched_at = excluded.fetched_at;
    perform net.http_post(
        url := 'https://my-xtb-ultra.onrender.com/api/tasks/fallback-valuation',
        headers := jsonb_build_object('Content-Type', 'application/json', 'X-XTB-Delivery', reference),
        body := '{}'::jsonb, timeout_milliseconds := 240000);
    return case when probe then 'probe' else 'pending' end;
end;
$job$;
revoke all on function xtb_scheduler.dispatch_valuation(boolean) from public, anon, authenticated;
