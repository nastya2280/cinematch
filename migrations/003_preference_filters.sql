ALTER TABLE preferences
    ADD COLUMN actor_id INT REFERENCES people(id),
    ADD COLUMN director_id INT REFERENCES people(id),
    ADD COLUMN q VARCHAR(120);
