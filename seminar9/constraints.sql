-- Existing rows must satisfy these rules. Transaction rolls back on violation.
\set ON_ERROR_STOP on
BEGIN;
ALTER TABLE movies ADD CONSTRAINT s9_movie_quality CHECK
 (id > 0 AND btrim(title) <> ''
 AND (vote_average IS NULL OR (vote_average BETWEEN 0 AND 10 AND vote_average <> 'NaN'::numeric))
 AND (vote_count IS NULL OR vote_count >= 0)
 AND (popularity IS NULL OR (popularity >= 0 AND popularity NOT IN ('NaN'::numeric,'Infinity'::numeric)))
 AND (runtime IS NULL OR runtime > 0));
ALTER TABLE genres ADD CONSTRAINT s9_genre_quality CHECK (id > 0 AND btrim(name) <> '');
ALTER TABLE people ADD CONSTRAINT s9_people_quality CHECK (id > 0 AND btrim(name) <> '');
ALTER TABLE movie_cast ADD CONSTRAINT s9_cast_order CHECK (cast_order IS NULL OR cast_order >= 0);
COMMIT;
