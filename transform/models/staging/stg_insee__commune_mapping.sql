-- Old commune codes still in use -> current commune, from the COG 2026.
-- Merged communes survive as "communes déléguées" (COMD) or "associées"
-- (COMA) whose parent (COMPARENT) is the current commune. Example: 93059
-- Pierrefitte-sur-Seine merged into 93066 Saint-Denis on 2025-01-01; 2 DVF
-- sales still carried 93059 despite Etalab's code update.
select distinct
    COM        as old_commune_code,
    COMPARENT  as commune_code
from {{ source('raw', 'insee_cog_communes') }}
where TYPECOM in ('COMD', 'COMA')
  and nullif(COMPARENT, '') is not null
