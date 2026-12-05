from app.scoring import rank_movies


def film(id, genres, rating=8, year=2015, runtime=110):
    return {"id": id, "genres": genres, "rating": rating, "year": year, "runtime": runtime}


def test_group_score_prioritises_satisfying_both_participants():
    movies = [film(1, [35]), film(2, [35, 878])]
    members = [{"user_id": 1, "genres": [35]}, {"user_id": 2, "genres": [878]}]
    results = rank_movies(movies, members)
    assert [row["movie"]["id"] for row in results] == [2, 1]
    assert [row["group_score"] for row in results] == [1, 0.2]


def test_relaxed_fills_without_displacing_exact_results():
    movies = [film(1, [35], rating=7.6), film(2, [878]), film(3, [35], rating=7.4)]
    members = [{"user_id": 1, "genres": [35], "min_rating": 8}]
    results = rank_movies(movies, members, mode="relaxed")
    assert [row["movie"]["id"] for row in results] == [2, 1]
    assert [row["relaxed"] for row in results] == [False, True]
    assert rank_movies(movies, members, limit=1)[0]["movie"]["id"] == 2


def test_compromise_ranks_hard_filters_before_genre_score_for_five_members():
    members = [{"user_id": i, "genres": [35], "min_rating": 8} for i in range(5)]
    movies = [film(1, [35], rating=6), film(2, [878], rating=9)]
    result = rank_movies(movies, members, mode="compromise")
    assert result[0]["movie"]["id"] == 2
    assert len(result[0]["match_per_user"]) == 5
    assert not result[1]["match_per_user"][0]["meets_constraints"]
    assert not result[1]["relaxed"]


def test_strict_does_not_return_candidates_with_missing_constrained_fields():
    assert not rank_movies([film(1, [], runtime=None)], [{"user_id": 1, "max_runtime": 100}])
    assert not rank_movies([film(1, [])], [])


def test_strict_never_weakens_any_constraint():
    member = {"user_id": 1, "min_rating": 8, "year_from": 2010,
              "year_to": 2020, "max_runtime": 110}
    movies = [film(1, []), film(2, [], rating=7.6), film(3, [], year=2009),
              film(4, [], year=2021), film(5, [], runtime=111)]
    assert [r["movie"]["id"] for r in rank_movies(iter(movies), [member])] == [1]
    assert len(rank_movies(iter(movies), [member], mode="relaxed")) == 5


def test_streamed_ranking_keeps_best_results_and_stable_ties():
    movies = (film(i, [], rating=8) for i in range(10000, 0, -1))
    result = rank_movies(movies, [{"user_id": 1}], limit=3)
    assert [r["movie"]["id"] for r in result] == [1, 2, 3]


def test_people_and_title_are_hard_constraints_in_strict_and_relaxed():
    movies = [dict(film(1, []), title="Film 100%", original_title="Movie",
                   _actor_ids=[10], _director_ids=[20]),
              dict(film(2, []), title="Film 100%", _actor_ids=[11], _director_ids=[20])]
    member = {"user_id": 1, "actor_id": 10, "director_id": 20, "q": "MOVIE"}
    for mode in ("strict", "relaxed"):
        result = rank_movies(movies, [member], mode=mode)
        assert [r["movie"]["id"] for r in result] == [1]
        assert "_actor_ids" not in result[0]["movie"]
    assert rank_movies(movies, [{**member, "q": "100_"}]) == []
    assert len(rank_movies(movies, [{**member, "q": "100%"}])) == 1


def test_conflicting_people_preferences_can_only_compromise():
    movies = [dict(film(1, []), _actor_ids=[10]), dict(film(2, []), _actor_ids=[11])]
    members = [{"user_id": 1, "actor_id": 10}, {"user_id": 2, "actor_id": 11}]
    assert rank_movies(movies, members) == []
    assert rank_movies(movies, members, mode="relaxed") == []
    results = rank_movies(movies, members, mode="compromise")
    assert len(results) == 2
    for result in results:
        assert sum(p["meets_constraints"] for p in result["match_per_user"]) == 1
