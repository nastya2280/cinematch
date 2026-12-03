-- Run after schema.sql and enrich.sql. Read-only audit.
SELECT count(*) AS movies,
 count(*) FILTER (WHERE title IS NULL OR btrim(title) = '') AS missing_title,
 count(*) FILTER (WHERE vote_average NOT BETWEEN 0 AND 10 OR vote_count < 0 OR popularity < 0 OR runtime <= 0) AS invalid_ranges,
 count(*) FILTER (WHERE updated_at < now() - interval '1 day') AS older_than_one_day,
 count(*) FILTER (WHERE details_loaded_at IS NULL) AS not_enriched
FROM movies;

SELECT field, missing, round(100.0 * missing / NULLIF(total, 0), 2) AS missing_pct
FROM (
 SELECT count(*) AS total,
 count(*) FILTER (WHERE NULLIF(btrim(overview), '') IS NULL) AS overview,
 count(*) FILTER (WHERE NULLIF(btrim(poster_path), '') IS NULL) AS poster,
 count(*) FILTER (WHERE release_date IS NULL) AS release_date,
 count(*) FILTER (WHERE vote_average IS NULL) AS rating,
 count(*) FILTER (WHERE runtime IS NULL) AS runtime,
 count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM movie_genres g WHERE g.movie_id=m.id)) AS genres
 FROM movies m
) s CROSS JOIN LATERAL (VALUES
 ('overview', s.overview), ('poster_path', s.poster), ('release_date', s.release_date),
 ('vote_average', s.rating), ('runtime', s.runtime), ('genres', s.genres)
) v(field, missing);

-- Candidates only: identical title/date does not prove that movies are duplicates.
SELECT lower(regexp_replace(btrim(original_title), '\s+', ' ', 'g')) AS normalized_title,
 release_date, array_agg(id ORDER BY id) AS candidate_ids
FROM movies
WHERE NULLIF(btrim(original_title), '') IS NOT NULL AND release_date IS NOT NULL
GROUP BY 1, 2 HAVING count(*) > 1;

SELECT table_name, column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_schema='public' AND table_name IN
 ('movies','genres','movie_genres','people','movie_cast','movie_directors')
ORDER BY table_name, ordinal_position;

SELECT conrelid::regclass AS table_name, conname, pg_get_constraintdef(oid)
FROM pg_constraint WHERE conrelid IN
 ('movies'::regclass,'genres'::regclass,'movie_genres'::regclass,
 'people'::regclass,'movie_cast'::regclass,'movie_directors'::regclass);
