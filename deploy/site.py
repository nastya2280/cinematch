"""Один адрес для сайта и API: бесплатному хостингу удобнее один контейнер вместо nginx и Backend."""
from pathlib import Path

from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app.main import app

PUBLIC = Path(__file__).resolve().parents[1] / "frontend" / "public"
# Те же заголовки, что в frontend/nginx.conf.
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "font-src 'self'; img-src 'self' https://image.tmdb.org; connect-src 'self'; "
                               "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


class Site(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers.update(HEADERS)
        return response


app.add_middleware(GZipMiddleware, minimum_size=1000)
app.mount("/", Site(directory=PUBLIC, html=True), name="site")
