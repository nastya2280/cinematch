"""One offline command: disposable PostgreSQL + all data tests. No .env/TMDB."""
import argparse
import getpass
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from etl.data_quality import validate_page


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--fixture',type=Path,help='Validate one JSON page; exit 1 if invalid; no DB needed')
    args=parser.parse_args()
    if args.fixture:
        try:
            validate_page(json.loads(args.fixture.read_text()),{35},logging.getLogger(__name__))
        except (ValueError,OSError) as exc:
            print(f'QUALITY FAIL: {exc}',file=sys.stderr)
            return 1
        print('QUALITY PASS')
        return 0
    try:
        import psycopg
    except ImportError:
        print('Install psycopg[binary] in the selected Python environment',file=sys.stderr)
        return 2
    pg_bin=os.getenv('PG_BIN')
    if not pg_bin:
        found=shutil.which('initdb')
        pg_bin=str(Path(found).parent) if found else '/Applications/Postgres.app/Contents/Versions/18/bin'
    pg_bin=Path(pg_bin)
    if not (pg_bin/'initdb').exists():
        print('Set PG_BIN to PostgreSQL bin directory',file=sys.stderr)
        return 2
    evidence=ROOT/'coursework'/'seminar13'/'evidence';evidence.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cm13-',dir='/private/tmp' if sys.platform=='darwin' else '/tmp') as tmp:
        cluster=Path(tmp)/'data';socket=Path(tmp)/'s';socket.mkdir(mode=0o700)
        env={k:v for k,v in os.environ.items() if not k.startswith('PG')}
        env.update(PGHOST=str(socket),PGPORT='55447',PGUSER=getpass.getuser(),PGDATABASE='postgres',PYTHONDONTWRITEBYTECODE='1')
        for var,db in [('CINEMATCH_S9_DSN','cinematch_test'),('CINEMATCH_S12_DSN','cinematch_s12_test'),('CINEMATCH_S13_DSN','cinematch_s13_test')]:
            env[var]=f'host={socket} port=55447 dbname={db} user={getpass.getuser()}'
        env.pop('CINEMATCH_S12_EVIDENCE',None)
        started=False
        code=0
        with (evidence/'run.log').open('w') as log:
            def run(args):
                result=subprocess.run([str(x) for x in args],cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
                log.write(result.stdout);log.flush();print(result.stdout,end='')
                result.check_returncode()
            try:
                run([pg_bin/'initdb','-D',cluster,'-A','trust','--no-locale','-E','UTF8'])
                run([pg_bin/'pg_ctl','-D',cluster,'-l',evidence/'postgres.log','-o',f"-k {socket} -p 55447 -c listen_addresses=''",'start'])
                started=True
                for db in ('cinematch_test','cinematch_s12_test','cinematch_s13_test'):
                    run([pg_bin/'createdb',db])
                    for schema in ('schema.sql','enrich.sql','coursework/seminar9/constraints.sql'):
                        run([pg_bin/'psql','-X','-v','ON_ERROR_STOP=1','-d',db,'-f',ROOT/schema])
                for suite in ('seminar9','seminar12','seminar13'):
                    run([sys.executable,'-B','-m','unittest','discover','-s',str(ROOT/'coursework'/suite),'-p','test_*.py','-v'])
            except (subprocess.CalledProcessError,OSError) as exc:
                code=1;log.write(f'QUALITY FAIL: {exc}\n');print(f'QUALITY FAIL: {exc}',file=sys.stderr)
            finally:
                if started:
                    try: run([pg_bin/'pg_ctl','-D',cluster,'stop','-m','fast'])
                    except (subprocess.CalledProcessError,OSError): code=1
        (evidence/'exit-code.json').write_text(json.dumps({'exit_code':code,'network_tmdb_used':False,'mode':'temporary isolated PostgreSQL; three suites'},indent=2)+'\n')
        return code

if __name__=='__main__':
    sys.exit(main())
