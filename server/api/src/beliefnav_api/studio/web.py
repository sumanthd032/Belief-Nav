"""Static files of the Map Studio web app."""

from __future__ import annotations

from fastapi.staticfiles import StaticFiles
from starlette.types import Scope


class StudioFiles(StaticFiles):
    """The built app. ``index.html`` is checked on every load so a new build
    shows at once; the hashed files under ``assets/`` never change and are
    kept by the browser."""

    async def get_response(self, path: str, scope: Scope):
        response = await super().get_response(path, scope)
        if path.startswith("assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response
