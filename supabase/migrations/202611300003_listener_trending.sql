alter table public.listening_events drop constraint listening_events_event_type_check;
alter table public.listening_events add constraint listening_events_event_type_check
check (event_type in ('select', 'play', 'pause', 'seek', 'skip', 'complete', 'like'));

alter table public.listening_events drop constraint listening_events_source_check;
alter table public.listening_events add constraint listening_events_source_check
check (source in ('catalog', 'search', 'recommendation', 'playlist'));

create index listening_events_recent_completions_idx
on public.listening_events (occurred_at desc, song_id)
where event_type = 'complete';

create function public.catalog_listener_trends()
returns table(song_id uuid, trend double precision)
language sql stable security definer
set search_path = ''
as $$
  select e.song_id, least(count(distinct e.user_id), 20)::double precision / 20
  from public.listening_events e
  join public.songs s on s.id = e.song_id
  where e.occurred_at >= now() - interval '7 days'
    and e.event_type = 'complete'
    and e.duration_ms > 0
    and e.listened_ms >= e.duration_ms * 0.8
    and s.status = 'ready'
  group by e.song_id
  having count(distinct e.user_id) >= 3;
$$;

revoke all on function public.catalog_listener_trends() from public, anon, authenticated;
grant execute on function public.catalog_listener_trends() to authenticated;

create function public.rank_listener_recommendations(
  p_session uuid, p_current_song uuid, p_limit integer
)
returns table(song_id uuid, score double precision, reason text)
language sql stable security invoker
set search_path = ''
as $$
  select r.song_id, r.score + 0.1 * coalesce(t.trend, 0) as score,
    case when t.trend > 0 and r.reason in ('popularity', 'catalog')
         then 'recent_trend' else r.reason end
  from public.listener_recommendations(p_session, p_current_song, 20) r
  left join public.catalog_listener_trends() t on r.song_id = t.song_id
  join public.songs s on s.id = r.song_id
  order by score desc, s.release_date desc nulls last, s.id
  limit least(greatest(coalesce(p_limit, 10), 1), 20);
$$;

revoke all on function public.rank_listener_recommendations(uuid, uuid, integer) from public, anon, authenticated;
grant execute on function public.rank_listener_recommendations(uuid, uuid, integer) to authenticated;
