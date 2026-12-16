-- Only aggregate counts, hashes and synthetic control IDs enter the release log.
SELECT 'movies',count(*),md5(coalesce(string_agg(md5(row_to_json(t)::text),'' ORDER BY id),'')) FROM movies t
UNION ALL SELECT 'genres',count(*),md5(coalesce(string_agg(md5(row_to_json(t)::text),'' ORDER BY id),'')) FROM genres t
UNION ALL SELECT 'people',count(*),md5(coalesce(string_agg(md5(row_to_json(t)::text),'' ORDER BY id),'')) FROM people t
UNION ALL SELECT 'movie_genres',count(*),md5(coalesce(string_agg(md5(row_to_json(t)::text),'' ORDER BY movie_id,genre_id),'')) FROM movie_genres t
UNION ALL SELECT 'movie_cast',count(*),md5(coalesce(string_agg(md5(row_to_json(t)::text),'' ORDER BY movie_id,person_id),'')) FROM movie_cast t
UNION ALL SELECT 'movie_directors',count(*),md5(coalesce(string_agg(md5(row_to_json(t)::text),'' ORDER BY movie_id,person_id),'')) FROM movie_directors t;
SELECT 'control',id,md5(title) FROM movies WHERE id=6314;
SELECT 'orphan_genres',count(*) FROM movie_genres l LEFT JOIN movies m ON m.id=l.movie_id LEFT JOIN genres g ON g.id=l.genre_id WHERE m.id IS NULL OR g.id IS NULL
UNION ALL SELECT 'orphan_cast',count(*) FROM movie_cast l LEFT JOIN movies m ON m.id=l.movie_id LEFT JOIN people p ON p.id=l.person_id WHERE m.id IS NULL OR p.id IS NULL
UNION ALL SELECT 'orphan_directors',count(*) FROM movie_directors l LEFT JOIN movies m ON m.id=l.movie_id LEFT JOIN people p ON p.id=l.person_id WHERE m.id IS NULL OR p.id IS NULL;
