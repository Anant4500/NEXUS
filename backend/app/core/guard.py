"""What is turned away before the program itself sees it: requests that are far
too large, and changes that another website tries to make.
"""

from __future__ import annotations

from starlette.responses import JSONResponse

MB = 1024 * 1024
MOST = 2 * MB                    # everything but files; a long review is a few kilobytes
FORM_EXTRA = 1 * MB              # what a form adds to the file in it
READING = {"GET", "HEAD", "OPTIONS"}


def refusal(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, "details": {}}}, status)


class SizeLimit:
    """Stops reading when a request gets too long.

    The framework reads a whole request before it asks who sent it, so without
    this a stranger could fill the memory or the disk. The length a request
    claims to have is checked first, and the bytes are counted as well, because
    it does not have to say."""

    def __init__(self, app, upload_mb: int):
        self.app, self.upload = app, upload_mb * MB + FORM_EXTRA

    def most(self, scope) -> int:
        kind = dict(scope["headers"]).get(b"content-type", b"")
        upload = scope["method"] == "POST" and scope["path"].endswith("/documents") and kind.startswith(b"multipart/form-data")
        return self.upload if upload else MOST

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        most, seen, over = self.most(scope), 0, False
        answer = refusal(413, "TOO_LARGE", f"This is too large. At most {most // MB} MB can be sent here.")
        told = dict(scope["headers"]).get(b"content-length", b"0")
        if not told.isdigit() or int(told) > most:
            return await answer(scope, receive, send)

        async def counted():
            nonlocal seen, over
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > most:
                over = True
                return {"type": "http.disconnect"}   # ends the reading at once
            return message

        async def reply(message):
            if not over:     # otherwise only the refusal below is sent
                await send(message)

        try:
            await self.app(scope, counted, reply)
        except Exception:
            if not over:
                raise
        if over:
            await answer(scope, receive, send)


def from_another_website(request, friends: list[str]) -> bool:
    """A change that a page of another website asks for.

    The browser says where a request comes from, and a page cannot forge that.
    The sign-in cookie alone is no protection on one's own computer: pages on
    other ports of ``localhost`` count as the same site and get it sent along.
    Programs do not send the header; they have no cookie of anybody either."""
    return (request.method not in READING
            and request.headers.get("sec-fetch-site") in ("same-site", "cross-site")
            and request.headers.get("origin") not in friends)
