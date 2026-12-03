import json
import logging
import os
import subprocess
import sys
from pathlib import Path
import unittest
from etl.data_quality import validate_page, ingest_page, BatchValidationError
from coursework.seminar13.catalog import check_catalog

FIXTURES=Path(__file__).with_name('fixtures')
LOG=logging.getLogger(__name__)
def fixture(name):
    return json.loads((FIXTURES/(name+'.json')).read_text())

class FixtureTests(unittest.TestCase):
    def test_isolated_rules(self):
        manifest=json.loads((FIXTURES/'manifest.json').read_text())
        for name, rule in manifest.items():
            with self.subTest(fixture=name):
                if rule is None:
                    movies=validate_page(fixture(name),{35},LOG)
                    self.assertIsNone(movies[1]['overview'])
                    self.assertIsNone(movies[1]['release_date'])
                else:
                    with self.assertRaisesRegex(BatchValidationError,rule):
                        validate_page(fixture(name),{35},LOG)

class CommandTests(unittest.TestCase):
    def test_command_exit_codes(self):
        for name,rule in json.loads((FIXTURES/'manifest.json').read_text()).items():
            with self.subTest(fixture=name):
                result=subprocess.run([sys.executable,'-B',str(FIXTURES.parent/'run_quality.py'),'--fixture',str(FIXTURES/(name+'.json'))],capture_output=True,text=True)
                self.assertEqual(result.returncode,0 if rule is None else 1,result.stdout+result.stderr)

@unittest.skipUnless(os.getenv('CINEMATCH_S13_DSN'),'Use coursework/seminar13/run_quality.py')
class CatalogTests(unittest.TestCase):
    def setUp(self):
        import psycopg
        self.conn=psycopg.connect(os.environ['CINEMATCH_S13_DSN'])
        self.addCleanup(self.conn.close)
        with self.conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            self.assertEqual(cur.fetchone()[0],'cinematch_s13_test')
            cur.execute('TRUNCATE movie_cast,movie_directors,movie_genres,people,movies,genres')
            cur.execute("INSERT INTO genres VALUES (35,'Комедия')")
        self.conn.commit()

    def test_rejected_sets_leave_catalog_unchanged(self):
        ingest_page(self.conn,fixture('correct'),{35},LOG)
        with self.conn.cursor() as cur:
            cur.execute('SELECT row_to_json(m)::text FROM movies m ORDER BY id')
            before=cur.fetchall()
        self.conn.rollback()
        for name, rule in json.loads((FIXTURES/'manifest.json').read_text()).items():
            if rule is None: continue
            with self.subTest(fixture=name), self.assertRaises(BatchValidationError):
                ingest_page(self.conn,fixture(name),{35},LOG)
            with self.conn.cursor() as cur:
                cur.execute('SELECT row_to_json(m)::text FROM movies m ORDER BY id')
                self.assertEqual(cur.fetchall(),before)
            self.conn.rollback()
        self.assertTrue(check_catalog(self.conn))

    def test_catalog_gate_detects_schema_rating_and_broken_link(self):
        ingest_page(self.conn,fixture('correct'),{35},LOG)
        self.assertTrue(check_catalog(self.conn));self.conn.rollback()
        mutations=(
            'ALTER TABLE movies ALTER COLUMN title TYPE varchar(200)',
            'ALTER TABLE movies ALTER COLUMN title DROP NOT NULL',
            'ALTER TABLE movies DROP CONSTRAINT s9_movie_quality; UPDATE movies SET vote_average=15',
            'ALTER TABLE movie_genres DROP CONSTRAINT movie_genres_genre_id_fkey; UPDATE movie_genres SET genre_id=999',
            'ALTER TABLE movie_genres DROP CONSTRAINT movie_genres_pkey; INSERT INTO movie_genres SELECT * FROM movie_genres',
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                try:
                    with self.conn.cursor() as cur: cur.execute(mutation)
                    with self.assertRaises(ValueError): check_catalog(self.conn)
                finally: self.conn.rollback()
        self.assertTrue(check_catalog(self.conn))
