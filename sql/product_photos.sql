-- Photo recognition (already applied to the Supabase project as migration
-- "product_photos_recognition" on 2026-12-15). Kept here for reference.
create extension if not exists vector with schema extensions;

create table public.product_photos (
  id bigint generated always as identity primary key,
  product_id uuid not null references public.products(id) on delete cascade,
  path text not null unique,
  embedding extensions.vector(768) not null,
  source text not null default 'teach' check (source in ('teach','search')),
  by_email text default lower(auth.jwt() ->> 'email'),
  created_at timestamptz not null default now()
);
create index product_photos_product_idx on public.product_photos(product_id);
create index product_photos_embedding_idx on public.product_photos
  using hnsw (embedding extensions.vector_cosine_ops);

alter table public.product_photos enable row level security;
create policy "staff all photos" on public.product_photos for all to authenticated
  using (public.is_staff()) with check (public.is_staff());
grant select, insert, delete on public.product_photos to authenticated;

-- Closest products to a photo: best-matching saved photo per product
create or replace function public.match_photo(p_embedding extensions.vector(768), p_limit int default 5)
returns table (id uuid, barcode text, name text, part_no text, brand text, location text,
               qty int, min_qty int, similarity real, path text, photos bigint)
language sql stable security invoker
set search_path = ''
set hnsw.ef_search = 100
as $$
  with near as (
    select ph.product_id, ph.path,
           (1 - (ph.embedding operator(extensions.<=>) p_embedding))::real as sim
    from public.product_photos ph
    order by ph.embedding operator(extensions.<=>) p_embedding
    limit 80
  ), best as (
    select distinct on (product_id) product_id, path, sim from near order by product_id, sim desc
  )
  select p.id, p.barcode, p.name, p.part_no, p.brand, p.location, p.qty, p.min_qty, b.sim, b.path,
         (select count(*) from public.product_photos x where x.product_id = p.id)
  from best b join public.products p on p.id = b.product_id
  order by b.sim desc
  limit greatest(1, least(p_limit, 20));
$$;
grant execute on function public.match_photo(extensions.vector, int) to authenticated;

-- Private photo bucket, staff only
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('product-photos', 'product-photos', false, 2097152, array['image/jpeg'])
on conflict (id) do nothing;
create policy "staff read product photos" on storage.objects for select to authenticated
  using (bucket_id = 'product-photos' and public.is_staff());
create policy "staff add product photos" on storage.objects for insert to authenticated
  with check (bucket_id = 'product-photos' and public.is_staff());
create policy "staff delete product photos" on storage.objects for delete to authenticated
  using (bucket_id = 'product-photos' and public.is_staff());
