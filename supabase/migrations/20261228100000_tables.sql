create extension if not exists pg_trgm with schema extensions;

-- One row per login. id is the Supabase Auth user id.
create table public.tailors (
  id              uuid primary key default auth.uid() references auth.users (id) on delete cascade,
  name            text not null check (length(trim(name)) between 1 and 100),
  shop_name       text not null default '',
  default_unit    text not null default 'in' check (default_unit in ('in', 'cm')),
  ui_language     text not null default 'en',
  speech_language text not null default 'auto',
  timezone        text not null default 'Asia/Kolkata',
  created_at      timestamptz not null default now()
);

create table public.customers (
  id          uuid primary key default gen_random_uuid(),
  tailor_id   uuid not null default auth.uid() references public.tailors (id) on delete cascade,
  name        text not null check (length(trim(name)) between 1 and 100),
  name_latin  text not null default '',  -- lower case, English letters, used only for search
  phone       text check (phone ~ '^\+?[0-9]{6,15}$'),  -- normalised by FastAPI, optional
  created_at  timestamptz not null default now(),
  unique (id, tailor_id)
);
create index customers_tailor_idx on public.customers (tailor_id, name_latin);

create table public.orders (
  id                uuid primary key default gen_random_uuid(),
  tailor_id         uuid not null default auth.uid(),
  customer_id       uuid not null,
  client_request_id uuid not null,  -- made by the page, stops double saving
  order_date        date not null,
  delivery_date     date,
  status            text not null default 'pending'
                    check (status in ('pending', 'ready', 'delivered', 'cancelled')),
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  unique (id, tailor_id),
  unique (tailor_id, client_request_id),
  foreign key (customer_id, tailor_id) references public.customers (id, tailor_id) on delete cascade
);
create index orders_customer_idx on public.orders (customer_id, order_date desc);
create index orders_delivery_idx on public.orders (tailor_id, status, delivery_date);

create table public.order_items (
  id           uuid primary key default gen_random_uuid(),
  tailor_id    uuid not null default auth.uid(),
  order_id     uuid not null,
  position     smallint not null,
  garment      text not null,             -- key from garments.json, or 'other'
  garment_name text not null default '',  -- the spoken name when garment = 'other'
  size_group   text not null default 'adult' check (size_group in ('adult', 'child')),
  quantity     smallint not null default 1 check (quantity between 1 and 100),
  design_note  text not null default '',
  check (garment <> 'other' or length(trim(garment_name)) > 0),
  unique (id, tailor_id),
  foreign key (order_id, tailor_id) references public.orders (id, tailor_id) on delete cascade
);
create index order_items_order_idx on public.order_items (order_id, position);

-- At most one fabric per item in version 1.
create table public.fabrics (
  item_id     uuid primary key,
  tailor_id   uuid not null default auth.uid(),
  type        text not null default '',
  colour      text not null default '',
  length      numeric(6, 2) check (length > 0),
  length_unit text not null default 'm' check (length_unit in ('m', 'yd')),
  price       numeric(10, 2) check (price >= 0),  -- total price of this fabric
  source      text check (source in ('shop', 'customer')),  -- null means not known
  foreign key (item_id, tailor_id) references public.order_items (id, tailor_id) on delete cascade
);

create table public.measurements (
  id        uuid primary key default gen_random_uuid(),
  tailor_id uuid not null default auth.uid(),
  item_id   uuid not null,
  position  smallint not null,
  key       text not null,             -- key from garments.json, or 'custom'
  label     text not null default '',  -- the name when key = 'custom'
  value     numeric(6, 2) not null check (value > 0),
  unit      text not null check (unit in ('in', 'cm')),
  check (key <> 'custom' or length(trim(label)) > 0),
  foreign key (item_id, tailor_id) references public.order_items (id, tailor_id) on delete cascade
);
create unique index measurements_key_idx on public.measurements (item_id, key) where key <> 'custom';
create index measurements_item_idx on public.measurements (item_id, position);

create table public.photos (
  id         uuid primary key default gen_random_uuid(),
  tailor_id  uuid not null default auth.uid(),
  item_id    uuid not null,
  path       text not null unique,
  type       text not null default 'design' check (type in ('design', 'fabric', 'reference')),
  created_at timestamptz not null default now(),
  foreign key (item_id, tailor_id) references public.order_items (id, tailor_id) on delete cascade
);
create index photos_item_idx on public.photos (item_id);

-- Row Level Security: a tailor can only ever touch their own rows.
do $$
declare t text;
begin
  foreach t in array array['customers','orders','order_items','fabrics','measurements','photos'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format(
      'create policy own_rows on public.%I for all to authenticated
         using (tailor_id = (select auth.uid()))
         with check (tailor_id = (select auth.uid()))', t);
  end loop;
end $$;

alter table public.tailors enable row level security;
create policy own_profile on public.tailors for all to authenticated
  using (id = (select auth.uid())) with check (id = (select auth.uid()));

revoke all on public.tailors, public.customers, public.orders, public.order_items,
  public.fabrics, public.measurements, public.photos from anon;
grant select, insert, update, delete on public.tailors, public.customers, public.orders,
  public.order_items, public.fabrics, public.measurements, public.photos to authenticated;

-- Search by name (any script, small spelling differences) or by phone digits.
-- p_latin is the search text after FastAPI has turned it into lower case English letters.
create function public.search_customers(p_text text, p_latin text, p_digits text)
returns setof public.customers
language sql stable security invoker set search_path = ''
as $$
  select c.* from public.customers c
  where (p_text <> '' and strpos(lower(c.name), lower(p_text)) > 0)
     or (p_latin <> '' and strpos(c.name_latin, p_latin) > 0)
     or (length(p_latin) >= 3 and extensions.similarity(c.name_latin, p_latin) >= 0.4)
     or (length(p_digits) >= 3 and strpos(c.phone, p_digits) > 0)
  order by extensions.similarity(c.name_latin, p_latin) desc, c.created_at desc
  limit 20
$$;
revoke execute on function public.search_customers(text, text, text) from public, anon;
grant execute on function public.search_customers(text, text, text) to authenticated;

-- Private photo bucket. The first folder of every path is the tailor's id.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('order-photos', 'order-photos', false, 5242880, array['image/jpeg']);

create policy own_photo_files on storage.objects for all to authenticated
  using (bucket_id = 'order-photos'
         and (storage.foldername(name))[1] = (select auth.uid())::text)
  with check (bucket_id = 'order-photos'
         and (storage.foldername(name))[1] = (select auth.uid())::text);
