-- 5000 выдуманных фильмов для замеров скорости. Не данные TMDB. Загружать после frontend/demo_catalog.sql.
BEGIN;
INSERT INTO movies(id, title, original_title, overview, release_date, vote_average, vote_count, popularity, runtime)
SELECT 1910000000 + n,
       (ARRAY['Большой фильм','Последняя ночь','Дом у моря','Матрос и луна','Город без имени','Тихий рейс'])[1 + n % 6] || ' ' || n,
       'Synthetic ' || n, repeat('Описание выдуманного фильма. ', 8),
       date '1950-01-01' + (n * 37 % 27700), round((3 + (n * 7919 % 650) / 100.0)::numeric, 1), n * 31 % 9000, n * 17 % 1000, 70 + n % 110
FROM generate_series(1, 5000) AS n;
INSERT INTO movie_genres(movie_id, genre_id)
SELECT DISTINCT 1910000000 + n, g.id FROM generate_series(1, 5000) AS n
JOIN (SELECT id, row_number() OVER (ORDER BY id) AS k FROM genres) g ON g.k IN (1 + n % 13, 1 + n * 5 % 13);
COMMIT;
ANALYZE;
