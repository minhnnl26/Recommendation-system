create table public.profiles (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  display_name text not null check (char_length(btrim(display_name)) between 1 and 80),
  updated_at timestamptz not null default now()
);

create table public.user_likes (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  song_id uuid not null references public.songs(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (user_id, song_id)
);

create table public.playlists (
  id uuid primary key default extensions.gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null check (char_length(btrim(name)) between 1 and 100),
  created_at timestamptz not null default now()
);

create index playlists_user_id_idx on public.playlists (user_id);

create table public.playlist_songs (
  playlist_id uuid not null references public.playlists(id) on delete cascade,
  song_id uuid not null references public.songs(id) on delete cascade,
  added_at timestamptz not null default now(),
  primary key (playlist_id, song_id)
);

create table public.listening_events (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  client_event_id uuid not null,
  session_id uuid not null,
  song_id uuid not null references public.songs(id) on delete cascade,
  event_type text not null check (event_type in ('select', 'play', 'pause', 'seek', 'skip', 'complete')),
  source text not null check (source in ('catalog', 'recommendation', 'playlist')),
  position_ms integer check (position_ms between 0 and 86400000),
  listened_ms integer check (listened_ms between 0 and 86400000),
  duration_ms integer check (duration_ms between 0 and 86400000),
  occurred_at timestamptz not null default now(),
  unique (user_id, client_event_id)
);

create index listening_events_user_session_idx
on public.listening_events (user_id, session_id, occurred_at desc);
create index listening_events_user_time_idx
on public.listening_events (user_id, occurred_at desc);

create trigger set_profiles_updated_at
before update on public.profiles
for each row execute function public.set_updated_at();

alter table public.profiles enable row level security;
alter table public.user_likes enable row level security;
alter table public.playlists enable row level security;
alter table public.playlist_songs enable row level security;
alter table public.listening_events enable row level security;

revoke all on public.profiles, public.user_likes, public.playlists,
  public.playlist_songs, public.listening_events from anon, authenticated;
grant select, insert on public.profiles to authenticated;
grant update (display_name) on public.profiles to authenticated;
grant select, insert, delete on public.user_likes, public.playlists, public.playlist_songs
  to authenticated;
grant select on public.listening_events to authenticated;
grant insert (client_event_id, session_id, song_id, event_type, source,
  position_ms, listened_ms, duration_ms) on public.listening_events to authenticated;

create policy profiles_owner on public.profiles for all to authenticated
using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy likes_owner on public.user_likes for all to authenticated
using (user_id = (select auth.uid())) with check (
  user_id = (select auth.uid()) and exists (
    select 1 from public.songs where songs.id = song_id and songs.status = 'ready'
  )
);
create policy playlists_owner on public.playlists for all to authenticated
using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy playlist_songs_owner on public.playlist_songs for all to authenticated
using (exists (select 1 from public.playlists where playlists.id = playlist_id))
with check (
  exists (select 1 from public.playlists where playlists.id = playlist_id)
  and exists (select 1 from public.songs where songs.id = song_id and songs.status = 'ready')
);
create policy listening_events_owner_read on public.listening_events for select to authenticated
using (user_id = (select auth.uid()));
create policy listening_events_owner_insert on public.listening_events for insert to authenticated
with check (
  user_id = (select auth.uid())
  and exists (select 1 from public.songs where songs.id = song_id and songs.status = 'ready')
);

create function public.listener_recommendations(
  p_session uuid, p_current_song uuid, p_limit integer
)
returns table(song_id uuid, score double precision, reason text)
language sql stable security invoker
set search_path = ''
as $$
  with recent as (
    select e.song_id, e.event_type, e.session_id = p_session as in_session, e.occurred_at
    from public.listening_events e
    where e.user_id = (select auth.uid())
      and e.occurred_at >= now() - interval '30 days'
    order by e.occurred_at desc, e.id desc
    limit 200
  ), session_tracks as (
    select r.song_id from (
      select distinct on (recent.song_id) recent.song_id, recent.occurred_at
      from recent where recent.in_session and recent.event_type in ('select', 'complete')
      order by recent.song_id, recent.occurred_at desc
    ) r order by r.occurred_at desc limit 5
  ), preferred as (
    select l.song_id from public.user_likes l where l.user_id = (select auth.uid())
    union
    select r.song_id from recent r where r.event_type = 'complete'
  ), affinity as (
    select a.artist_id, bool_or(a.session_match) as session_match,
      bool_or(a.history_match) as history_match
    from (
      select link.artist_id, true as session_match, false as history_match
      from public.song_artists link
      where link.song_id in (select st.song_id from session_tracks st)
         or link.song_id = p_current_song
      union all
      select link.artist_id, false, true
      from public.song_artists link where link.song_id in (select p.song_id from preferred p)
    ) a group by a.artist_id
  ), content as (
    select link.song_id, bool_or(a.session_match) as session_match,
      bool_or(a.history_match) as history_match
    from public.song_artists link join affinity a on a.artist_id = link.artist_id
    group by link.song_id
  ), candidates as (
    select s.id, coalesce(c.session_match, false) as session_match,
      coalesce(c.history_match, false) as history_match,
      coalesce(s.popularity_score::double precision, 0) as popularity,
      s.release_date
    from public.songs s left join content c on c.song_id = s.id
    where s.status = 'ready' and s.can_stream and (
      s.preview_url like 'https://%'
      or (s.source_provider = 'demo' and s.preview_url like '/api/v1/previews/%')
    )
      and s.id is distinct from p_current_song
      and not exists (select 1 from recent r where r.song_id = s.id
        and r.in_session and r.event_type in ('skip', 'complete'))
  )
  select c.id,
    0.6 * c.session_match::int + 0.3 * c.history_match::int + 0.1 * c.popularity as score,
    case when c.session_match then 'session_artist'
         when c.history_match then 'liked_artist'
         when c.popularity > 0 then 'popularity'
         else 'catalog' end as reason
  from candidates c
  order by score desc, c.release_date desc nulls last, c.id
  limit least(greatest(coalesce(p_limit, 10), 1), 20);
$$;

revoke all on function public.listener_recommendations(uuid, uuid, integer) from public;
grant execute on function public.listener_recommendations(uuid, uuid, integer) to authenticated;
