from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
DbId = Annotated[int, Field(ge=1, le=2147483647)]
Sort = Literal["popular", "rating", "newest", "oldest", "title"]
Mode = Literal["strict", "relaxed", "compromise"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Filters(Input):
    min_rating: float | None = Field(default=None, ge=0, le=10)
    year_from: int | None = Field(default=None, ge=1900)
    year_to: int | None = Field(default=None, ge=1900)
    max_runtime: int | None = Field(default=None, gt=0, le=1440)

    @model_validator(mode="after")
    def check_years(self):
        if any(year is not None and year > date.today().year for year in (self.year_from, self.year_to)):
            raise ValueError("the year cannot exceed the current year")
        if self.year_from is not None and self.year_to is not None and self.year_from > self.year_to:
            raise ValueError("year_from cannot exceed year_to")
        return self


class Preferences(Filters):
    genres: list[DbId] = Field(default_factory=list, max_length=30)
    actor_id: DbId | None = None
    director_id: DbId | None = None
    q: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def clean_query(self):
        if self.q is not None:
            if chr(0) in self.q:
                raise ValueError("q must not contain a null character")
            self.q = self.q.strip() or None
        return self


class CreateUser(Input):
    name: Name

    @model_validator(mode="after")
    def no_nul(self):
        if chr(0) in self.name:
            raise ValueError("name cannot contain a null character")
        return self


class CreateGroup(CreateUser):
    created_by: UUID | None = None


class JoinGroup(Input):
    user_id: UUID | None = None


class Genre(BaseModel):
    id: int
    name: str


class Movie(BaseModel):
    id: int
    title: str
    original_title: str | None
    overview: str | None
    release_date: date | None
    year: int | None
    rating: float | None
    vote_count: int | None
    runtime: int | None
    tagline: str | None
    poster_url: str | None
    genres: list[int]


class Person(BaseModel):
    id: int
    name: str
    profile_path: str | None


class CastMember(Person):
    character: str | None


class MovieDetail(Movie):
    cast: list[CastMember]
    directors: list[Person]


class MoviePage(BaseModel):
    items: list[Movie]
    page: int
    limit: int
    total: int


class NewUser(BaseModel):
    user_id: UUID
    name: str
    created_at: datetime
    token: str


class SavedPreferences(BaseModel):
    actor_id: int | None = None
    director_id: int | None = None
    q: str | None = None
    genres: list[int]
    min_rating: float | None
    year_from: int | None
    year_to: int | None
    max_runtime: int | None


class GroupMember(SavedPreferences):
    user_id: UUID
    name: str


class Group(BaseModel):
    group_id: UUID
    name: str
    created_by: UUID
    created_at: datetime
    members: list[GroupMember]


class Match(BaseModel):
    user_id: UUID
    score: float
    meets_constraints: bool
    meets_relaxed_constraints: bool


class Recommendation(BaseModel):
    movie: Movie
    group_score: float
    match_per_user: list[Match]
    relaxed: bool
