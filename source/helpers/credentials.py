import os

from source.helpers.errors import CredentialResolutionError

# reference scheme prefix: a config value "env:NAME" resolves to the
# environment variable NAME at load time, so credentials never live in
# config.json. Additional schemes (e.g. an encrypted store) can be added
# here behind the same resolver without touching any connector.
_ENV_PREFIX = "env:"


def resolveCredential(value: str) -> str:
    """
    Resolves a credential reference from a configuration value.

    A value of the form "env:NAME" resolves to the NAME environment
    variable; any other value is returned unchanged (plaintext is still
    accepted, but discouraged — see SECURITY.md).

    @param value : The raw configuration value.
    @return : The resolved credential.
    @raise CredentialResolutionError : If a referenced environment variable
                                       is not set (the variable is named,
                                       its value never echoed).
    """
    if not isinstance(value, str) or not value.startswith(_ENV_PREFIX):
        return value

    name = value[len(_ENV_PREFIX):].strip()
    if not name:
        raise CredentialResolutionError("empty environment variable name in 'env:' reference")

    resolved = os.environ.get(name)
    if resolved is None:
        raise CredentialResolutionError(
            f"environment variable '{name}' is not set (referenced as '{value}')"
        )
    return resolved
