-- Insee 200 m population grid (Filosofi 2021), inhabited cells around IDF.
-- The INSPIRE id "CRS3035RES200mN<north>E<east>" gives the cell's south-west
-- corner in EPSG:3035 (metres); the cell centre is corner + 100 m.
-- lcog_geo lists the cell's commune(s) as of 2021 (several 5-char codes
-- concatenated for border cells). We keep cells touching an IDF département
-- here and assign each cell to a 2026 area by point-in-polygon downstream, so
-- border cells and communes merged since 2021 are handled.
with grid as (
    select
        idcar_200m,
        lcog_geo,
        {{ to_number('ind') }}                                              as residents,
        i_est_200 = '1'                                                     as is_imputed,
        try_cast(regexp_extract(idcar_200m, 'N(\d+)E', 1) as double) + 100  as centre_y_3035,
        try_cast(regexp_extract(idcar_200m, 'E(\d+)$', 1) as double) + 100  as centre_x_3035,
        regexp_extract_all(lcog_geo, '.{5}')                                as commune_codes_2021
    from {{ source('raw', 'insee_grid_200m') }}
)

select
    idcar_200m                                                              as cell_id,
    residents,
    is_imputed,
    centre_x_3035,
    centre_y_3035,
    commune_codes_2021
from grid
where list_bool_or(
    list_transform(commune_codes_2021, lambda code: left(code, 2) in ({{ idf_departements_sql() }}))
)
