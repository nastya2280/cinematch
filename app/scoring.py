from heapq import nlargest


def hard_match(movie, pref, relaxed=False):
    for key, field in (("actor_id", "_actor_ids"), ("director_id", "_director_ids")):
        person_id = pref.get(key)
        if person_id is not None and person_id not in movie.get(field, []):
            return False
    query = (pref.get("q") or "").strip().casefold()
    if query and not any(query in (movie.get(field) or "").casefold()
                         for field in ("title", "original_title")):
        return False
    for field, key, delta, lower in (
        ("rating", "min_rating", 0.5, True),
        ("year", "year_from", 5, True),
        ("year", "year_to", 5, False),
        ("runtime", "max_runtime", 15, False),
    ):
        bound = pref.get(key)
        if bound is None:
            continue
        value = movie.get(field)
        adjusted = float(bound) + ((-delta if lower else delta) if relaxed else 0)
        if value is None or (value < adjusted if lower else value > adjusted):
            return False
    return True


def rank_movies(movies, members, *, limit=20, mode="strict"):
    if not members:
        return []
    profiles = [(member["user_id"], member, set(member.get("genres") or [])) for member in members]

    def candidates():
        for movie in movies:
            actual = set(movie["genres"])
            breakdown = []
            for user_id, pref, desired in profiles:
                score = len(actual & desired) / len(desired) if desired else 1.0
                passes = hard_match(movie, pref)
                breakdown.append({
                    "user_id": user_id, "score": score,
                    "meets_constraints": passes,
                    "meets_relaxed_constraints": passes or hard_match(movie, pref, True),
                })
            passed = sum(person["meets_constraints"] for person in breakdown)
            relaxed = passed < len(breakdown)
            if mode == "strict" and relaxed:
                continue
            if mode == "relaxed" and not all(person["meets_relaxed_constraints"] for person in breakdown):
                continue
            scores = [p["score"] for p in breakdown]
            group_score = 0.6 * min(scores) + 0.4 * sum(scores) / len(scores)
            rank = (passed if mode == "compromise" else int(not relaxed), group_score,
                    movie.get("rating") or 0, movie.get("vote_count") or 0, -movie["id"])
            yield rank, {
                "movie": {k: v for k, v in movie.items() if not k.startswith("_")}, "group_score": round(group_score, 4),
                "match_per_user": breakdown,
                "relaxed": mode == "relaxed" and relaxed,
            }

    return [result for _, result in nlargest(limit, candidates(), key=lambda item: item[0])]
