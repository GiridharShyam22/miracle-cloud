from starlette.responses import JSONResponse


class RequestGuard:
    def __init__(self, app, origins):
        self.app, self.origins = app, origins

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in {
            "GET",
            "HEAD",
            "OPTIONS",
        }:
            headers = dict(scope["headers"])

            async def reject(status):
                await JSONResponse({"detail": "Request rejected"}, status)(
                    scope, receive, send
                )

            if (
                b"origin" in headers
                and headers[b"origin"].decode("latin1") not in self.origins
            ):
                return await reject(403)
            data = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                data.extend(message["body"])
                if len(data) > 65536:
                    return await reject(413)
                if not message.get("more_body"):
                    break
            if (
                data
                and headers.get(b"content-type", b"").split(b";")[0].strip()
                != b"application/json"
            ):
                return await reject(415)
            sent = False

            async def replay():
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": bytes(data)}

            return await self.app(scope, replay, send)
        await self.app(scope, receive, send)
