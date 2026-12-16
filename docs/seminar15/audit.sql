SELECT count(*) AS movies,
 count(*) FILTER (WHERE id IS NOT NULL AND id>0 AND title IS NOT NULL AND btrim(title)<>'') AS valid_required,
 round(100.0*count(*) FILTER (WHERE id>0 AND btrim(title)<>'')/NULLIF(count(*),0),2) AS required_pct,
 count(*) FILTER (WHERE vote_average NOT BETWEEN 0 AND 10 OR vote_average='NaN'::numeric) AS invalid_rating,
 count(*) FILTER (WHERE vote_average IS NULL) AS missing_optional_rating,
 min(updated_at) AS loaded_from, max(updated_at) AS loaded_to
FROM movies;
SELECT count(*) AS duplicate_ids FROM (SELECT id FROM movies GROUP BY id HAVING count(*)>1) d;
SELECT count(*) AS broken_genre_links FROM movie_genres l LEFT JOIN movies m ON m.id=l.movie_id LEFT JOIN genres g ON g.id=l.genre_id WHERE m.id IS NULL OR g.id IS NULL;
SELECT column_name,data_type,is_nullable FROM information_schema.columns WHERE table_name='movies' AND table_schema='public' ORDER BY ordinal_position;
