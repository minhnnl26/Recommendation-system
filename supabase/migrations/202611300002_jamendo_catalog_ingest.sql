create function public.ingest_jamendo_track(p_track jsonb)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  artist uuid;
  album uuid;
  song uuid;
begin
  if nullif(p_track->>'external_id', '') is null
    or nullif(p_track->>'artist_external_id', '') is null
    or coalesce(p_track->>'license_url', '') !~ '^https://creativecommons\.org/(licenses/(by|by-sa|by-nc|by-nc-sa|by-nd|by-nc-nd)/(2\.0|2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/$'
    or coalesce(p_track->>'preview_url', '') !~ '^https://([a-z0-9-]+\.)*jamendo\.com/'
  then
    raise exception using errcode = '22023', message = 'Track is missing verified source metadata';
  end if;

  insert into public.artists (source_provider, external_id, name)
  values ('jamendo', p_track->>'artist_external_id', p_track->>'artist_name')
  on conflict (source_provider, external_id) do update set name = excluded.name
  returning id into artist;

  if nullif(p_track->>'album_external_id', '') is not null
     and nullif(p_track->>'album_name', '') is not null then
    insert into public.albums (source_provider, external_id, title)
    values ('jamendo', p_track->>'album_external_id', p_track->>'album_name')
    on conflict (source_provider, external_id) do update set title = excluded.title
    returning id into album;
  end if;

  insert into public.songs (
    source_provider, external_id, album_id, title, duration_ms, release_date,
    cover_url, external_url, preview_url, license_name, license_url,
    can_stream, can_download, status, last_synced_at
  ) values (
    'jamendo', p_track->>'external_id', album, p_track->>'title',
    (p_track->>'duration_ms')::integer, (p_track->>'release_date')::date,
    p_track->>'cover_url', p_track->>'external_url', p_track->>'preview_url',
    'Creative Commons', p_track->>'license_url', true, false, 'ready', now()
  ) on conflict (source_provider, external_id) do update set
    album_id = excluded.album_id, title = excluded.title,
    duration_ms = excluded.duration_ms, release_date = excluded.release_date,
    cover_url = excluded.cover_url, external_url = excluded.external_url,
    preview_url = excluded.preview_url, license_name = excluded.license_name,
    license_url = excluded.license_url, can_stream = excluded.can_stream,
    can_download = excluded.can_download, status = excluded.status,
    last_synced_at = excluded.last_synced_at
  returning id into song;

  delete from public.song_artists where song_id = song and role = 'primary'
    and artist_id <> artist;
  insert into public.song_artists (song_id, artist_id, role, artist_order)
  values (song, artist, 'primary', 0)
  on conflict (song_id, artist_id, role) do update set artist_order = 0;
  return song;
end;
$$;

revoke all on function public.ingest_jamendo_track(jsonb) from public, anon, authenticated;
grant execute on function public.ingest_jamendo_track(jsonb) to service_role;
