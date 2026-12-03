import logging

import pytest

from etl.data_quality import BatchValidationError, validate_page
from etl.tmdb import tmdb_get


def test_page_duplicate_is_rejected_as_a_batch():
    row = {"id": 10, "title": "Movie", "genre_ids": [35], "vote_average": 10}
    with pytest.raises(BatchValidationError, match="duplicate id 10"):
        validate_page({"results": [row, row]}, {35}, logging.getLogger(__name__))


def test_tmdb_without_token_fails_before_network(monkeypatch):
    monkeypatch.delenv("TMDB_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="TMDB_TOKEN"):
        tmdb_get("/genre/movie/list")
