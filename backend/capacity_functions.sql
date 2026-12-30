-- Run once in Supabase SQL Editor. Event row locking serializes capacity checks and seats.
create or replace function public.reserve_event_seat(p_user_id uuid, p_event_id uuid) returns jsonb language plpgsql security definer set search_path = public as $$
declare e public.events%rowtype; n integer; r public.registrations%rowtype;
begin
  select * into e from public.events where id=p_event_id for update;
  if not found then raise exception 'Event not found' using errcode='P0001'; end if;
  if lower(coalesce(e.status,'')) in ('closed','cancelled','canceled','completed') then raise exception 'Event is not open for registration' using errcode='P0001'; end if;
  if exists(select 1 from public.registrations where user_id=p_user_id and event_id=p_event_id) then raise exception 'User is already registered for this event' using errcode='P0001'; end if;
  select count(*) into n from public.registrations where event_id=p_event_id;
  if e.capacity is not null and n >= e.capacity then raise exception 'Event is at capacity' using errcode='P0001'; end if;
  insert into public.registrations(id,user_id,event_id) values(gen_random_uuid(),p_user_id,p_event_id) returning * into r;
  return to_jsonb(r);
end; $$;
create or replace function public.cancel_event_seat(p_user_id uuid, p_event_id uuid) returns boolean language plpgsql security definer set search_path = public as $$
declare found_event boolean;
begin
  select true into found_event from public.events where id=p_event_id for update;
  if not coalesce(found_event,false) then raise exception 'Event not found' using errcode='P0001'; end if;
  delete from public.registrations where user_id=p_user_id and event_id=p_event_id;
  if not found then raise exception 'Registration not found' using errcode='P0001'; end if;
  return true;
end; $$;
revoke all on function public.reserve_event_seat(uuid,uuid) from public;
revoke all on function public.cancel_event_seat(uuid,uuid) from public;
grant execute on function public.reserve_event_seat(uuid,uuid) to anon, authenticated, service_role;
grant execute on function public.cancel_event_seat(uuid,uuid) to anon, authenticated, service_role;

create or replace function public.update_event_details(p_event_id uuid, p_organizer_id uuid, p_title text, p_capacity integer) returns jsonb language plpgsql security definer set search_path = public as $$
declare e public.events%rowtype; n integer;
begin
  select * into e from public.events where id=p_event_id for update;
  if not found then raise exception 'Event not found' using errcode='P0001'; end if;
  if e.organizer_id <> p_organizer_id then raise exception 'You do not own this event' using errcode='P0001'; end if;
  if p_title is null or length(trim(p_title))=0 or p_capacity is null or p_capacity < 0 then raise exception 'Title and non-negative capacity are required' using errcode='P0001'; end if;
  select count(*) into n from public.registrations where event_id=p_event_id;
  if p_capacity < n then raise exception 'Capacity cannot be lower than current registrations' using errcode='P0001'; end if;
  update public.events set title=trim(p_title),capacity=p_capacity where id=p_event_id returning * into e;
  return to_jsonb(e);
end; $$;
revoke all on function public.update_event_details(uuid,uuid,text,integer) from public;
grant execute on function public.update_event_details(uuid,uuid,text,integer) to anon, authenticated, service_role;
