import copy
import json
import logging
import os
from pathlib import Path
import traceback
import unittest
from unittest.mock import Mock

from data_quality import BatchValidationError, ingest_page

HERE = Path(__file__).resolve().parent
GOOD = json.loads((HERE / 'tmdb_correct.json').read_text())
BAD = json.loads((HERE / 'tmdb_missing_title.json').read_text())
LOGGER = logging.getLogger('seminar12')
TABLES = ('movies','genres','movie_genres','people','movie_cast','movie_directors')


def state(conn):
    with conn.cursor() as cur:
        result = {}
        for table in TABLES:
            # table names are fixed constants, not input.
            cur.execute(f'SELECT row_to_json(t)::text FROM {table} t ORDER BY 1')
            result[table] = [json.loads(row[0]) for row in cur.fetchall()]
    conn.rollback()
    return result


def legacy_projection(payload):
    """Historical m['title'] extraction, isolated; not the current loader."""
    return [(m['id'], m['title']) for m in payload['results']]


class PreflightTests(unittest.TestCase):
    def test_exact_fixture_difference(self):
        expected = copy.deepcopy(GOOD)
        del expected['results'][1]['title']
        self.assertEqual(BAD, expected)

    def test_missing_title_and_wrong_types_never_access_database(self):
        for payload in (BAD, {'results':{}}, {'results':[{'id':'1','title':'x'}]},
                        {'results':[{'id':1,'title':42}]}):
            conn = Mock()
            with self.subTest(payload=payload), self.assertRaises(BatchValidationError):
                ingest_page(conn,payload,{35},LOGGER)
            self.assertEqual(conn.mock_calls, [])


@unittest.skipUnless(os.getenv('CINEMATCH_S12_DSN'), 'CINEMATCH_S12_DSN is required')
class IncidentTests(unittest.TestCase):
    def setUp(self):
        import psycopg2
        self.conn = psycopg2.connect(os.environ['CINEMATCH_S12_DSN'])
        self.addCleanup(self.conn.close)
        with self.conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            if cur.fetchone()[0] != 'cinematch_s12_test':
                self.fail('Only cinematch_s12_test is allowed')
            cur.execute('TRUNCATE movie_cast,movie_directors,movie_genres,people,movies,genres')
            cur.execute("INSERT INTO genres VALUES (35,'Комедия')")
        self.conn.commit()

    def test_historical_failure_recovery_and_current_rejection(self):
        snapshots={'before':state(self.conn)}
        try:
            legacy_projection(BAD)
        except KeyError:
            failure=traceback.format_exc()
        else:
            self.fail('Historical missing-title failure was not reproduced')
        self.conn.rollback()
        snapshots['after_legacy_failure']=state(self.conn)
        self.assertEqual(snapshots['before'],snapshots['after_legacy_failure'])
        self.assertEqual(len(legacy_projection(GOOD)),2)
        result=ingest_page(self.conn,GOOD,{35},LOGGER)
        self.assertEqual(result,{'accepted':2,'rejected':0})
        snapshots['after_return_to_correct']=state(self.conn)
        with self.assertRaisesRegex(BatchValidationError, r'results\[1\].*title') as error:
            ingest_page(self.conn,BAD,{35},LOGGER)
        snapshots['after_current_rejection']=state(self.conn)
        self.assertEqual(snapshots['after_return_to_correct'],snapshots['after_current_rejection'])
        ingest_page(self.conn,GOOD,{35},LOGGER)
        snapshots['after_repeat']=state(self.conn)
        self.assertEqual(len(snapshots['after_repeat']['movies']),2)
        self.assertEqual(len(snapshots['after_repeat']['movie_genres']),1)
        output = os.getenv('CINEMATCH_S12_EVIDENCE')
        if output:
            folder=Path(output);folder.mkdir(parents=True,exist_ok=True)
            (folder/'states.json').write_text(json.dumps(snapshots,ensure_ascii=False,indent=2)+'\n')
            (folder/'legacy-failure.log').write_text(failure)
            (folder/'diagnostic.log').write_text(str(error.exception)+'\n')

    def test_valid_import_and_reimport_no_duplicates(self):
        for _ in range(2):
            self.assertEqual(ingest_page(self.conn,GOOD,{35},LOGGER), {'accepted':2,'rejected':0})
        snapshot=state(self.conn)
        self.assertEqual(len(snapshot['movies']),2)
        self.assertEqual(len(snapshot['movie_genres']),1)
        self.assertEqual({row['id']:row['title'] for row in snapshot['movies']},
                         {row['id']:row['title'] for row in GOOD['results']})

    def test_sql_failure_rolls_back_whole_page(self):
        import psycopg2
        # First record is written, second encounters an FK failure: both roll back.
        changed=copy.deepcopy(GOOD)
        changed['results'][1]['genre_ids']=[999]
        baseline=state(self.conn)
        with self.assertRaises(psycopg2.errors.ForeignKeyViolation):
            ingest_page(self.conn,changed,{35,999},LOGGER)
        self.assertEqual(state(self.conn),baseline)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    unittest.main()
