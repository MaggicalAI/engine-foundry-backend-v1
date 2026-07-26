import os
from functools import lru_cache

from maggical.domain.schemas import SecretReferenceHealth


class SecretResolver:
    """Validates credential references without exposing secret material."""

    def health(self, credential_ref: str) -> SecretReferenceHealth:
        if credential_ref.startswith("secret://"):
            return SecretReferenceHealth(
                credential_ref=credential_ref,
                resolvable=True,
                backend="external_secret_manager",
            )
        if credential_ref.startswith("env://"):
            env_name = credential_ref.removeprefix("env://")
            exists = bool(os.getenv(env_name))
            return SecretReferenceHealth(
                credential_ref=credential_ref,
                resolvable=exists,
                backend="environment",
                reason=None if exists else f"environment variable is not set: {env_name}",
            )
        return SecretReferenceHealth(
            credential_ref=credential_ref,
            resolvable=False,
            backend="unknown",
            reason="credential_ref must use secret:// or env://",
        )


@lru_cache
def get_secret_resolver() -> SecretResolver:
    return SecretResolver()
