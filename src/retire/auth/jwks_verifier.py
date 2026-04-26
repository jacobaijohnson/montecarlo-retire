"""
JWKS Token Verifier for Better Auth JWT Bridge.

This module verifies JWTs issued by Better Auth's JWT plugin.
Instead of using a shared secret (HS256), Better Auth signs JWTs
with an RSA private key and exposes the public key via a JWKS endpoint.

FastAPI fetches the public keys from the JWKS endpoint and uses them
to verify incoming JWTs statelessly — no database call needed for
token verification.

Flow:
  1. User logs in via Better Auth on the Next.js frontend
  2. Frontend requests a JWT via Better Auth's /api/auth/token endpoint
  3. Frontend sends the JWT as Bearer token to FastAPI
  4. FastAPI fetches JWKS from Next.js and verifies the JWT signature
  5. FastAPI extracts user info from the JWT claims
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import time
from typing import Optional
from urllib.parse import urlparse

import httpx
import jwt
from jwt import InvalidAlgorithmError
from jwt.exceptions import PyJWTError

from retire.config import settings

logger = logging.getLogger(__name__)

# Hard-pinned algorithm allowlist — never trust the `alg` field from the JWKS itself.
# Algorithm confusion (e.g. RS256→HS256) is a class of critical JWT vulnerabilities.
ALLOWED_JWKS_ALGORITHMS = ("RS256", "ES256")

# Negative-cache backoff: if JWKS fetch fails, don't retry for this many seconds.
_NEGATIVE_CACHE_TTL = 30


def _validate_jwks_host(url: str) -> str:
    """Validate scheme is https; reject private/link-local/metadata IPs.

    Raises ValueError for any URL that would allow SSRF into internal infrastructure.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"JWKS URL must use http/https: {url!r}")
    if parsed.scheme == "http" and not settings.allow_insecure_jwks:
        raise ValueError(f"JWKS URL must use https in production: {url!r}")
    host = parsed.hostname
    if host is None:
        raise ValueError(f"JWKS URL missing hostname: {url!r}")
    # If host is an IP literal, reject private/link-local/metadata ranges.
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_link_local or ip.is_loopback or str(ip) in (
            "169.254.169.254",
            "169.254.170.2",
        ):
            if not settings.allow_internal_jwks:
                raise ValueError(
                    f"JWKS URL points to a private/link-local/metadata IP: {host}"
                )
    except ValueError as exc:
        # Re-raise only the SSRF rejection; swallow the "not an IP literal" path.
        if "JWKS URL points to" in str(exc):
            raise
        # Not an IP literal — hostname is fine.
    # Reject well-known metadata hostnames regardless of IP validation.
    metadata_hosts = {"metadata.google.internal", "metadata"}
    if host in metadata_hosts:
        raise ValueError(f"JWKS URL host {host!r} is reserved for cloud metadata")
    return url


class JWKSVerifier:
    """
    Verifies JWTs using public keys fetched from a JWKS endpoint.

    Features:
    - Caches JWKS keys to avoid fetching on every request
    - Automatically refreshes cache when keys expire or are not found
    - Supports RSA (RS256) and EC (ES256) key types used by Better Auth
    - Falls back gracefully if JWKS endpoint is unreachable
    """

    def __init__(
        self,
        jwks_url: str,
        audience: Optional[str] = None,
        issuer: Optional[str] = None,
        cache_ttl: int = 3600,  # Cache keys for 1 hour
    ):
        self.jwks_url = jwks_url
        self.audience = audience
        self.issuer = issuer
        self.cache_ttl = cache_ttl
        self._keys: dict = {}
        self._last_fetch: float = 0
        self._last_failed_fetch: float = 0  # Negative-cache timestamp
        self._lock: asyncio.Lock = asyncio.Lock()

    async def _fetch_jwks(self) -> dict:
        """Fetch JWKS from the Better Auth endpoint."""
        try:
            # SSRF guard — validate before making any network request.
            _validate_jwks_host(self.jwks_url)
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(self.jwks_url)
                response.raise_for_status()
                jwks_data = response.json()
                self._keys = {
                    key["kid"]: key
                    for key in jwks_data.get("keys", [])
                }
                self._last_fetch = time.time()
                self._last_failed_fetch = 0  # Reset negative cache on success
                logger.info(
                    f"Fetched {len(self._keys)} keys from JWKS endpoint"
                )
                return jwks_data
        except Exception as e:
            logger.error(f"Failed to fetch JWKS from {self.jwks_url}: {e}")
            self._last_failed_fetch = time.time()  # Engage negative cache
            return {}

    async def _get_signing_key(self, kid: str) -> Optional[dict]:
        """Get the signing key for a given key ID, refreshing cache if needed."""
        async with self._lock:
            now = time.time()
            # Honour negative cache — don't hammer a failing upstream.
            if self._last_failed_fetch and now - self._last_failed_fetch < _NEGATIVE_CACHE_TTL:
                return self._keys.get(kid)

            # Check if cache is stale
            if now - self._last_fetch > self.cache_ttl:
                await self._fetch_jwks()

            # Try to find the key
            key = self._keys.get(kid)
            if key is None:
                # Key not found — maybe keys were rotated, try refreshing
                await self._fetch_jwks()
                key = self._keys.get(kid)

            return key

    async def verify_token(self, token: str) -> Optional[dict]:
        """
        Verify a JWT token using JWKS public keys.

        Returns the decoded token claims if valid, None otherwise.

        The token is expected to contain:
        - sub: The user ID
        - email: The user's email
        - iat: Issued at timestamp
        - exp: Expiration timestamp
        """
        try:
            # Decode the header without verification to get the key ID and alg.
            unverified_header = jwt.get_unverified_header(token)
            kid = unverified_header.get("kid")

            if not kid:
                logger.warning("JWT missing 'kid' in header")
                return None

            # ----------------------------------------------------------------
            # Algorithm confusion guard — reject before key lookup.
            # Never trust the `alg` from the JWKS key or token header;
            # always use our hard-pinned allowlist.
            # ----------------------------------------------------------------
            token_alg = unverified_header.get("alg", "")
            if token_alg not in ALLOWED_JWKS_ALGORITHMS:
                logger.warning(
                    f"JWT header alg {token_alg!r} is not in allowlist "
                    f"{ALLOWED_JWKS_ALGORITHMS}; rejecting."
                )
                raise InvalidAlgorithmError(
                    f"Algorithm {token_alg!r} is not allowed; "
                    f"expected one of {ALLOWED_JWKS_ALGORITHMS}"
                )

            # Get the signing key
            signing_key = await self._get_signing_key(kid)
            if signing_key is None:
                logger.warning(f"No signing key found for kid: {kid}")
                return None

            # Build a PyJWT-compatible public key object.
            from jwt import PyJWK
            jwk_obj = PyJWK(signing_key)

            # ----------------------------------------------------------------
            # Strict decode — audience and issuer are required.
            # Falls back to settings-level values if not overridden per-instance.
            # ----------------------------------------------------------------
            audience = self.audience or settings.jwks_audience
            issuer = self.issuer or settings.jwks_issuer

            # Verify and decode the token using the hard-pinned allowlist.
            claims = jwt.decode(
                token,
                jwk_obj.key,
                algorithms=list(ALLOWED_JWKS_ALGORITHMS),
                audience=audience,
                issuer=issuer,
                options={
                    "verify_aud": True,
                    "verify_iss": True,
                    "verify_signature": True,
                    "verify_exp": True,
                    "require": ["exp", "iat", "iss", "sub", "aud"],
                },
            )

            return claims

        except InvalidAlgorithmError:
            raise  # Propagate so callers can distinguish algorithm confusion
        except PyJWTError as e:
            logger.warning(f"JWT verification failed: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error verifying JWT: {e}")
            return None


# Singleton instance — configured at startup
_verifier: Optional[JWKSVerifier] = None


def get_jwks_verifier() -> JWKSVerifier:
    """Get the global JWKS verifier instance."""
    global _verifier
    if _verifier is None:
        raise RuntimeError(
            "JWKS verifier not initialized. Call init_jwks_verifier() first."
        )
    return _verifier


def init_jwks_verifier(
    frontend_url: str,
    audience: Optional[str] = None,
    issuer: Optional[str] = None,
) -> JWKSVerifier:
    """
    Initialize the global JWKS verifier.

    Args:
        frontend_url: Base URL of the Next.js frontend (e.g., http://frontend:3000)
        audience: Expected audience claim in the JWT (optional)
        issuer: Expected issuer claim in the JWT (optional)
    """
    global _verifier
    jwks_url = f"{frontend_url.rstrip('/')}/api/auth/.well-known/jwks.json"
    _verifier = JWKSVerifier(
        jwks_url=jwks_url,
        audience=audience,
        issuer=issuer,
    )
    logger.info(f"JWKS verifier initialized with endpoint: {jwks_url}")
    return _verifier
