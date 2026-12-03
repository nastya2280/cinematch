"""Read-only catalog quality gate; raises on any violation."""
EXPECTED = {
 'movies': {'id':('integer','NO'),'title':('text','NO'),'vote_average':('numeric','YES'),'updated_at':('timestamp with time zone','NO'),'runtime':('integer','YES')},
 'genres': {'id':('integer','NO'),'name':('text','NO')},
 'people': {'id':('integer','NO'),'name':('text','NO')},
 'movie_genres': {'movie_id':('integer','NO'),'genre_id':('integer','NO')},
 'movie_cast': {'movie_id':('integer','NO'),'person_id':('integer','NO')},
 'movie_directors': {'movie_id':('integer','NO'),'person_id':('integer','NO')},
}

EXPECTED['movies'].update({
    **{key:('text','YES') for key in ('original_title','overview','original_language','poster_path','backdrop_path','tagline')},
    'release_date':('date','YES'),'vote_count':('integer','YES'),
    'popularity':('numeric','YES'),'details_loaded_at':('timestamp with time zone','YES')})
EXPECTED['people']['profile_path']=('text','YES')
EXPECTED['movie_cast'].update(character=('text','YES'),cast_order=('integer','YES'))

def check_catalog(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT table_name,column_name,data_type,is_nullable FROM information_schema.columns WHERE table_schema='public'")
        actual={(t,c):(d,n) for t,c,d,n in cur.fetchall()}
        for table, fields in EXPECTED.items():
            for field, expected in fields.items():
                if actual.get((table,field)) != expected:
                    raise ValueError(f'schema: {table}.{field}: expected {expected}')
        cur.execute("SELECT c.relname,p.conname,p.convalidated FROM pg_constraint p JOIN pg_class c ON c.oid=p.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'")
        constraints={(table,name):validated for table,name,validated in cur.fetchall()}
        required=[(table,table+'_pkey') for table in EXPECTED]
        required += [(table,table+'_'+column+'_fkey') for table,columns in (
            ('movie_genres',('movie_id','genre_id')),
            ('movie_cast',('movie_id','person_id')),
            ('movie_directors',('movie_id','person_id'))) for column in columns]
        for table,name in required:
            if not constraints.get((table,name)):
                raise ValueError(f'constraint missing or unvalidated: {table}.{name}')
        for table in EXPECTED:
            keys='movie_id,genre_id' if table=='movie_genres' else 'movie_id,person_id' if table in ('movie_cast','movie_directors') else 'id'
            cur.execute(f'SELECT 1 FROM {table} GROUP BY {keys} HAVING count(*)>1 LIMIT 1')
            if cur.fetchone():
                raise ValueError(f'uniqueness: {table}')
        cur.execute("SELECT 1 FROM movies WHERE id IS NULL OR id<=0 OR title IS NULL OR btrim(title)='' OR updated_at IS NULL OR vote_average NOT BETWEEN 0 AND 10 OR vote_average='NaN'::numeric LIMIT 1")
        if cur.fetchone():
            raise ValueError('movies: required fields or rating 0..10')
        for relation,target,key in (('movie_genres','genres','genre_id'),('movie_cast','people','person_id'),('movie_directors','people','person_id')):
            cur.execute(f'SELECT 1 FROM {relation} l LEFT JOIN movies m ON m.id=l.movie_id LEFT JOIN {target} t ON t.id=l.{key} WHERE m.id IS NULL OR t.id IS NULL LIMIT 1')
            if cur.fetchone():
                raise ValueError(f'referential integrity: {relation}')
    return True
