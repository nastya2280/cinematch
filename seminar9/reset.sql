\set ON_ERROR_STOP on
BEGIN;
DO $$ BEGIN
 IF current_database() <> 'cinematch_test' THEN
   RAISE EXCEPTION 'Reset is allowed only in cinematch_test';
 END IF;
END $$;
TRUNCATE movie_cast, movie_directors, movie_genres, people, movies, genres;
COMMIT;
