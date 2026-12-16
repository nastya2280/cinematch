-- Синтетический каталог для проверки обновления и отката. Не данные TMDB.
-- id 6314 — контрольная запись из docs/seminar14/catalog.sql.
BEGIN;
INSERT INTO genres(id, name) VALUES (35, 'Комедия'), (878, 'Фантастика');
INSERT INTO movies(id, title, original_title, release_date, vote_average, vote_count, runtime, popularity, poster_path) VALUES
    (6314, 'Контрольный фильм', 'Control Movie', '2005-03-11', 7.4, 1200, 104, 15, '/control.jpg'),
    (6315, 'Тестовая комедия', 'Test Comedy', '2015-01-01', 8.0, 300, 110, 20, NULL),
    (6316, 'Тестовая фантастика', 'Test Fiction', '1990-01-01', 6.9, 150, 130, 10, '/fiction.jpg');
INSERT INTO movie_genres(movie_id, genre_id) VALUES (6314, 35), (6315, 35), (6316, 878), (6314, 878);
INSERT INTO people(id, name) VALUES (900001, 'Тестовый актёр'), (900002, 'Тестовый режиссёр');
INSERT INTO movie_cast(movie_id, person_id, character, cast_order) VALUES (6314, 900001, 'Герой', 0);
INSERT INTO movie_directors(movie_id, person_id) VALUES (6314, 900002);
COMMIT;
