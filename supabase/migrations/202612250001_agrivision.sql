begin;
create table public.profiles (
 id uuid primary key references auth.users(id) on delete cascade,
 name text not null, email text not null, phone text not null default '',
 created_at timestamptz not null default now()
);
create table public.predictions (
 id bigint generated always as identity primary key,
 owner uuid not null references public.profiles(id) on delete cascade,
 crop text not null, country text not null, year int not null,
 rain double precision not null, pesticides double precision not null, temp double precision not null,
 yield_hg double precision not null, model text not null, created timestamptz not null default now(),
 legacy_id bigint, unique(owner,legacy_id)
);
create table public.assistant_history (
 id bigint generated always as identity primary key,
 user_id uuid not null references public.profiles(id) on delete cascade,
 conversation text not null, question text not null, answer text not null,
 category text not null, source text not null, created timestamptz not null default now(),
 legacy_id bigint, unique(user_id,legacy_id)
);
create index predictions_by_owner on public.predictions(owner,id desc);
create index chats_by_user on public.assistant_history(user_id,id desc);
alter table public.profiles enable row level security;
alter table public.predictions enable row level security;
alter table public.assistant_history enable row level security;
revoke all on public.profiles, public.predictions, public.assistant_history from public, anon, authenticated;
grant select on public.profiles to authenticated;
grant select,insert,delete on public.predictions,public.assistant_history to authenticated;
create policy own_profile on public.profiles for select to authenticated using (id=(select auth.uid()));
create policy own_predictions on public.predictions for all to authenticated
 using (owner=(select auth.uid())) with check (owner=(select auth.uid()));
create policy own_chats on public.assistant_history for all to authenticated
 using (user_id=(select auth.uid())) with check (user_id=(select auth.uid()));

-- Only Auth writes identity fields. Metadata is display-only.
create schema if not exists agrivision_private;
revoke all on schema agrivision_private from public, anon, authenticated;
create function agrivision_private.sync_profile() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
 insert into public.profiles(id,name,email,phone,created_at)
 values(new.id,coalesce(new.raw_user_meta_data->>'name',''),coalesce(new.email,''),
        coalesce(new.raw_user_meta_data->>'phone',''),new.created_at)
 on conflict(id) do update set name=excluded.name,email=excluded.email,phone=excluded.phone;
 return new;
end;
$$;
revoke all on function agrivision_private.sync_profile() from public,anon,authenticated;
create trigger agrivision_sync after insert or update of email,raw_user_meta_data on auth.users
 for each row execute function agrivision_private.sync_profile();
insert into public.profiles(id,name,email,phone,created_at)
 select id,coalesce(raw_user_meta_data->>'name',''),coalesce(email,''),
 coalesce(raw_user_meta_data->>'phone',''),created_at from auth.users
 on conflict(id) do nothing;
commit;
