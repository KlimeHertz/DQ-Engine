import os

DB_FILENAME = "DQEngine.db"
DB_PATH_ENV_VAR = "DQ_ENGINE_DB"


def getDatabasePath() -> str:
    """
    Resolves the location of the engine's metadata database (contexts, history).

    The path no longer depends on the current working directory: it is either
    the DQ_ENGINE_DB environment variable (when set) or a stable per-user
    location (%LOCALAPPDATA%/DQEngine on Windows, ~/.local/share/DQEngine
    elsewhere). The parent directory is created if needed.

    @return : The absolute path of the metadata database file.
    """
    override = os.environ.get(DB_PATH_ENV_VAR)
    if override:
        path = os.path.abspath(override)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    directory = os.path.join(base, "DQEngine")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, DB_FILENAME)
