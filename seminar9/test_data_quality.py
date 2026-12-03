import json
import logging
import os
from pathlib import Path
import unittest
from data_quality import validate_movie, ingest_movies

DATA = json.loads(Path(__file__).with_name('test_data.json').read_text())

class ValidationTests(unittest.TestCase):
    def test_fixture_accepts_partial_and_rejects_bad_records(self):
        for field in ('id', 'title'):
            for value in (None, '', '   ', False):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    validate_movie(dict(DATA['movies'][0], **{field:value}), {35})
            missing = dict(DATA['movies'][0])
            del missing[field]
            with self.assertRaises(ValueError):
                validate_movie(missing, {35})
        for index in (0, 1, 4):
            validate_movie(DATA['movies'][index], {35})
        for index in (2, 3):
            with self.assertRaises(ValueError):
                validate_movie(DATA['movies'][index], {35})
        self.assertEqual(validate_movie(dict(DATA['movies'][0], popularity=10**400), {35})['popularity'], 10**400)
        self.assertIsNone(validate_movie(DATA['movies'][1], {35})['release_date'])

    def test_boundaries_and_malformed_values(self):
        for rating in (0, 10):
            validate_movie(dict(DATA['movies'][0], vote_average=rating), {35})
        for patch in ({'title':'  '}, {'vote_average':float('nan')}, {'id':True},
                      {'genre_ids':[999]}, {'release_date':'2020-02-30'},
                      {'vote_count':-1}, {'vote_count':10**400}, {'vote_average':10**400}, {'vote_average':-0.1}, {'vote_average':10.1}, {'popularity':float('inf')}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate_movie(dict(DATA['movies'][0], **patch), {35})

@unittest.skipUnless(os.getenv('CINEMATCH_TEST_DSN'), 'CINEMATCH_TEST_DSN is not configured')
class DatabaseTests(unittest.TestCase):
    def setUp(self):
        import psycopg2
        self.conn = psycopg2.connect(os.environ['CINEMATCH_TEST_DSN'])
        with self.conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            if cur.fetchone()[0] != 'cinematch_test':
                self.conn.close()
                self.fail('Only cinematch_test is allowed')
            cur.execute('TRUNCATE movie_cast, movie_directors, movie_genres, people, movies, genres')
            cur.execute("INSERT INTO genres VALUES (35, 'Комедия')")
        self.conn.commit()
        self.addCleanup(self.conn.close)

    def test_tc01_load_and_reload(self):
        row = dict(DATA['movies'][0])
        ingest_movies(self.conn, [row], {35}, logging.getLogger(__name__))
        with self.conn.cursor() as cur:
            cur.execute('SELECT title, release_date::text, vote_average, vote_count FROM movies WHERE id=%s', (row['id'],))
            saved = cur.fetchone()
            self.assertEqual(saved[0], row['title'])
            self.assertEqual(saved[1], row['release_date'])
            self.assertEqual(float(saved[2]), row['vote_average'])
            self.assertEqual(saved[3], row['vote_count'])
            cur.execute('SELECT movie_id, genre_id FROM movie_genres')
            self.assertEqual(cur.fetchall(), [(row['id'], 35)])
        row.update(title='Обновлённое название', vote_average=8, genre_ids=[])
        ingest_movies(self.conn, [row], {35}, logging.getLogger(__name__))
        with self.conn.cursor() as cur:
            cur.execute('SELECT title, vote_average FROM movies')
            rows=cur.fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][0], row['title'])
            self.assertEqual(float(rows[0][1]), 8)
            cur.execute('SELECT count(*) FROM movie_genres')
            self.assertEqual(cur.fetchone()[0], 0)

    def test_tc02_reject_missing_title_and_continue(self):
        result=ingest_movies(self.conn, [DATA['movies'][2], dict(DATA['movies'][0], vote_count=10**400), DATA['movies'][0]], {35}, logging.getLogger(__name__))
        self.assertEqual(result, {'accepted':1, 'rejected':2})
        with self.conn.cursor() as cur:
            cur.execute('SELECT id FROM movies')
            self.assertEqual(cur.fetchall(), [(1900000001,)])

@unittest.skipUnless(os.getenv('CINEMATCH_TEST_DSN'), 'CINEMATCH_TEST_DSN is not configured')
class IntegrityTests(DatabaseTests):
    # Reuse setup only; inherited integration tests are suppressed below.
    test_tc01_load_and_reload = None
    test_tc02_reject_missing_title_and_continue = None

    def test_foreign_keys_and_postgresql_types(self):
        import psycopg2
        ingest_movies(self.conn, [DATA['movies'][0]], {35}, logging.getLogger(__name__))
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO people (id,name) VALUES (10,'Test Person')")
        self.conn.commit()
        for sql in (
            "INSERT INTO movie_genres VALUES (999,35)",
            "INSERT INTO movie_genres VALUES (1900000001,999)",
            "INSERT INTO movie_cast (movie_id,person_id) VALUES (999,10)",
            "INSERT INTO movie_cast (movie_id,person_id) VALUES (1900000001,999)",
            "INSERT INTO movie_directors VALUES (999,10)",
            "INSERT INTO movie_directors VALUES (1900000001,999)",
        ):
            with self.subTest(sql=sql):
                with self.assertRaises(psycopg2.errors.ForeignKeyViolation):
                    with self.conn.cursor() as cur:
                        cur.execute(sql)
                self.conn.rollback()
        for sql in (
            "INSERT INTO movies (id,title) VALUES ('abc','bad')",
            "INSERT INTO movies (id,title,release_date) VALUES (1,'bad','2020-02-30')",
        ):
            with self.subTest(sql=sql):
                with self.assertRaises(psycopg2.DataError):
                    with self.conn.cursor() as cur:
                        cur.execute(sql)
                self.conn.rollback()
        with self.conn.cursor() as cur:
            cur.execute("SELECT column_name,data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='movies'")
            types=dict(cur.fetchall())
            for field, expected in {'id':'integer','title':'text','release_date':'date','vote_average':'numeric','updated_at':'timestamp with time zone'}.items():
                self.assertEqual(types[field], expected)

if __name__ == '__main__':
    unittest.main()
