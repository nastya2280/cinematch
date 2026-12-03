CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    token_hash BYTEA NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS preferences (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    min_rating NUMERIC(5,3) CHECK (min_rating BETWEEN 0 AND 10),
    year_from INT CHECK (year_from >= 1900),
    year_to INT CHECK (year_to >= 1900),
    max_runtime INT CHECK (max_runtime > 0),
    CHECK (year_from <= year_to)
);

CREATE TABLE IF NOT EXISTS preference_genres (
    user_id UUID REFERENCES preferences(user_id) ON DELETE CASCADE,
    genre_id INT REFERENCES genres(id),
    PRIMARY KEY (user_id, genre_id)
);

CREATE TABLE IF NOT EXISTS groups (
    id UUID PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    created_by UUID NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS group_members (
    group_id UUID REFERENCES groups(id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (group_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_movies_release_date ON movies(release_date);
CREATE INDEX IF NOT EXISTS idx_movies_runtime ON movies(runtime);
CREATE INDEX IF NOT EXISTS idx_movie_genres_lookup ON movie_genres(genre_id, movie_id);
CREATE INDEX IF NOT EXISTS idx_movie_directors_person ON movie_directors(person_id, movie_id);
