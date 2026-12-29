-- Saves one whole order in a single transaction: all of it saves, or none of it.
--
-- p_order_id is null for a new order, or the id of the order being edited.
-- p_payload:
--   {
--     "client_request_id": uuid,          new orders only
--     "customer_id": uuid or null,        null on a new order = create "customer"
--                                         null on an edit     = keep the same customer
--     "customer": {"name", "name_latin", "phone"},
--     "order_date": date, "delivery_date": date or null,
--     "items": [{
--       "id": uuid or null,               null = a new item
--       "garment", "garment_name", "size_group", "quantity", "design_note",
--       "fabric": null or {"type", "colour", "length", "length_unit", "price", "source"},
--       "measurements": [{"key", "label", "value", "unit"}]
--     }]
--   }
-- "items", and each item's "fabric" and "measurements", must always be present. An edit replaces
-- what was there, so a forgotten field must be an error and must never wipe saved sizes.
--
-- The status is not changed here. It has its own API call.
-- Errors starting PT become HTTP statuses: PT404 is 404, PT422 is 422.
-- On an edit, FastAPI must collect the photo paths of removed items first, to delete the files.
create function public.save_order(p_order_id uuid, p_payload jsonb)
returns uuid
language plpgsql volatile security invoker set search_path = ''
as $$
declare
  v_tailor   uuid := auth.uid();
  v_request  uuid := (p_payload ->> 'client_request_id')::uuid;
  v_customer uuid := (p_payload ->> 'customer_id')::uuid;
  v_items    jsonb := p_payload -> 'items';
  v_order    uuid;
  v_item_id  uuid;
  v_kept     uuid[] := '{}';
  v_item     jsonb;
  v_position smallint;
begin
  if v_tailor is null then
    raise sqlstate 'PT401' using message = 'not_logged_in', detail = 'not_logged_in';
  end if;

  -- Check the shape before touching anything.
  if v_items is null or jsonb_typeof(v_items) <> 'array' or jsonb_array_length(v_items) = 0 then
    raise sqlstate 'PT422' using message = 'items_missing', detail = 'items_missing';
  end if;
  if exists (
    select 1 from jsonb_array_elements(v_items) as i
    where jsonb_typeof(i) <> 'object'
       or coalesce(jsonb_typeof(i -> 'fabric'), '') not in ('object', 'null')
       or coalesce(jsonb_typeof(i -> 'measurements'), '') <> 'array'
  ) then
    raise sqlstate 'PT422' using message = 'item_incomplete', detail = 'item_incomplete';
  end if;

  if p_order_id is null then
    if v_request is null then
      raise sqlstate 'PT422' using message = 'client_request_id_missing',
        detail = 'client_request_id_missing';
    end if;
    -- Two identical requests arriving together: the second waits here for the first to finish.
    perform pg_advisory_xact_lock(hashtextextended(v_tailor::text || v_request::text, 0));
    select o.id into v_order from public.orders o
      where o.tailor_id = v_tailor and o.client_request_id = v_request;
    if found then
      return v_order;
    end if;
  else
    select o.id into v_order from public.orders o
      where o.id = p_order_id and o.tailor_id = v_tailor
      for update;
    if not found then
      raise sqlstate 'PT404' using message = 'order_not_found', detail = 'order_not_found';
    end if;
  end if;

  if v_customer is not null and not exists (
    select 1 from public.customers c where c.id = v_customer and c.tailor_id = v_tailor
  ) then
    raise sqlstate 'PT404' using message = 'customer_not_found', detail = 'customer_not_found';
  end if;

  if p_order_id is null then
    if v_customer is null then
      insert into public.customers (tailor_id, name, name_latin, phone)
      values (v_tailor,
              p_payload #>> '{customer,name}',
              coalesce(p_payload #>> '{customer,name_latin}', ''),
              p_payload #>> '{customer,phone}')
      returning id into v_customer;
    end if;
    insert into public.orders (tailor_id, customer_id, client_request_id, order_date, delivery_date)
    values (v_tailor, v_customer, v_request,
            (p_payload ->> 'order_date')::date, (p_payload ->> 'delivery_date')::date)
    returning id into v_order;
  else
    update public.orders o
      set customer_id   = coalesce(v_customer, o.customer_id),
          order_date    = (p_payload ->> 'order_date')::date,
          delivery_date = (p_payload ->> 'delivery_date')::date,
          updated_at    = now()
      where o.id = v_order;
  end if;

  for v_item, v_position in
    select i.value, i.ordinality from jsonb_array_elements(v_items) with ordinality as i
  loop
    v_item_id := (v_item ->> 'id')::uuid;
    if v_item_id is null then
      insert into public.order_items
        (tailor_id, order_id, position, garment, garment_name, size_group, quantity, design_note)
      values (v_tailor, v_order, v_position,
              v_item ->> 'garment',
              coalesce(v_item ->> 'garment_name', ''),
              coalesce(v_item ->> 'size_group', 'adult'),
              coalesce((v_item ->> 'quantity')::smallint, 1),
              coalesce(v_item ->> 'design_note', ''))
      returning id into v_item_id;
    else
      if v_item_id = any (v_kept) then
        raise sqlstate 'PT422' using message = 'item_repeated', detail = 'item_repeated';
      end if;
      update public.order_items oi
        set position     = v_position,
            garment      = v_item ->> 'garment',
            garment_name = coalesce(v_item ->> 'garment_name', ''),
            size_group   = coalesce(v_item ->> 'size_group', 'adult'),
            quantity     = coalesce((v_item ->> 'quantity')::smallint, 1),
            design_note  = coalesce(v_item ->> 'design_note', '')
        where oi.id = v_item_id and oi.order_id = v_order and oi.tailor_id = v_tailor;
      if not found then
        raise sqlstate 'PT404' using message = 'item_not_found', detail = 'item_not_found';
      end if;
      delete from public.fabrics f where f.item_id = v_item_id;
      delete from public.measurements m where m.item_id = v_item_id;
    end if;
    v_kept := v_kept || v_item_id;

    if jsonb_typeof(v_item -> 'fabric') = 'object' then
      insert into public.fabrics
        (item_id, tailor_id, type, colour, length, length_unit, price, source)
      values (v_item_id, v_tailor,
              coalesce(v_item #>> '{fabric,type}', ''),
              coalesce(v_item #>> '{fabric,colour}', ''),
              (v_item #>> '{fabric,length}')::numeric,
              coalesce(v_item #>> '{fabric,length_unit}', 'm'),
              (v_item #>> '{fabric,price}')::numeric,
              v_item #>> '{fabric,source}');
    end if;

    -- The unit has no default here: a size without a unit is an error, never a guess.
    insert into public.measurements (tailor_id, item_id, position, key, label, value, unit)
    select v_tailor, v_item_id, m.ordinality, m.value ->> 'key',
           coalesce(m.value ->> 'label', ''), (m.value ->> 'value')::numeric, m.value ->> 'unit'
    from jsonb_array_elements(v_item -> 'measurements') with ordinality as m;
  end loop;

  -- Garments the tailor removed from the order.
  delete from public.order_items oi where oi.order_id = v_order and oi.id <> all (v_kept);

  return v_order;
end
$$;

revoke execute on function public.save_order(uuid, jsonb) from public, anon;
grant execute on function public.save_order(uuid, jsonb) to authenticated;
