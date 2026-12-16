"""Optional whole-resource OAuth. An external authorization server owns login, PKCE and revocation."""

import math
import os
import time
from urllib.parse import urlsplit

import httpx

SCOPE = "reels.manage"


def metadata():
    if os.getenv("REEL_OAUTH_ISSUER"):
        return {"securitySchemes": [{"type": "oauth2", "scopes": [SCOPE]}]}
    return None


class Resource:
    def __init__(self, settings):
        env = os.environ
        self.issuer = env["REEL_OAUTH_ISSUER"]
        self.endpoint = env["REEL_OAUTH_INTROSPECTION"]
        self.owner = env["REEL_OAUTH_SUBJECT"]
        self.client = (env["REEL_OAUTH_CLIENT_ID"], env["REEL_OAUTH_CLIENT_SECRET"])
        origin = env["REEL_OAUTH_ORIGIN"]
        for url in (self.issuer, self.endpoint, origin):
            p = urlsplit(url)
            if (
                p.scheme != "https"
                or not p.hostname
                or p.username is not None
                or p.query
                or p.fragment
                or "\\" in url
            ):
                raise ValueError("Require fixed HTTPS OAuth URLs")
        host = urlsplit(origin).netloc
        if (
            origin != "https://" + host
            or host not in settings.allowed_hosts
            or settings.mcp_path != "/mcp"
            or not all([self.owner, *self.client])
            or len(settings.auth_token or "") < 32
            or env.get("REEL_JOBS") != "1"
        ):
            raise ValueError("Invalid private OAuth configuration")
        self.resource = origin + "/mcp"
        self.challenge = f'Bearer resource_metadata="{origin}/.well-known/oauth-protected-resource/mcp", scope="{SCOPE}"'
        self.document = {
            "resource": self.resource,
            "authorization_servers": [self.issuer],
            "scopes_supported": [SCOPE],
            "bearer_methods_supported": ["header"],
        }

    def valid(self, c):
        now = time.time()

        def number(x):
            return type(x) in (int, float) and math.isfinite(x)

        return (
            isinstance(c, dict)
            and c.get("active") is True
            and c.get("iss") == self.issuer
            and c.get("sub") == self.owner
            and c.get("aud") in (self.resource, [self.resource])
            and number(c.get("exp"))
            and c["exp"] > now
            and number(c.get("nbf", 0))
            and c.get("nbf", 0) <= now
            and isinstance(c.get("scope"), str)
            and SCOPE in c["scope"].split()
        )

    async def authorize(self, token):
        if not 1 <= len(token) <= 8192:
            return False
        try:
            async with httpx.AsyncClient(
                timeout=5, trust_env=False, follow_redirects=False
            ) as client:
                res = await client.post(
                    self.endpoint,
                    auth=self.client,
                    data={
                        "token": token.decode("ascii"),
                        "token_type_hint": "access_token",
                    },
                )
                return res.status_code == 200 and self.valid(res.json())
        except (httpx.HTTPError, ValueError, OverflowError):
            return False
