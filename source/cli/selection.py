import typer

from source.helpers.errors import ContextLoadError, ContextNotFoundError


def pickContext(ctxs: dict, project: str = None, run_id: str = None):
    """
    Selects a context non-interactively from the contexts loaded for a client.

    Selection precedence: run_id (exact, unique) then project name. When
    neither selector is given, None is returned and the caller should fall
    back to an interactive prompt.

    @param ctxs : The {index: context} dict returned by contextLoader.loadContext.
    @param project : The project name to select by (optional).
    @param run_id : The run id to select by (optional).
    @return : The selected context, or None when no selector was provided.
    @raise ContextNotFoundError : If the selector matches no context.
    @raise ContextLoadError : If the project name matches several contexts.
    """
    if run_id is not None:
        for ctx in ctxs.values():
            if ctx.runId == run_id:
                return ctx
        raise ContextNotFoundError(f"No context with run id '{run_id}'.")

    if project is not None:
        matches = [ctx for ctx in ctxs.values() if ctx.projectName == project]
        if not matches:
            raise ContextNotFoundError(f"No context for project '{project}'.")
        if len(matches) > 1:
            run_ids = ", ".join(ctx.runId for ctx in matches)
            raise ContextLoadError(
                f"Several contexts match project '{project}' (run ids: {run_ids}); "
                f"disambiguate with --run-id."
            )
        return matches[0]

    return None


def resolveContext(ctxs: dict, project: str = None, run_id: str = None, action: str = "run"):
    """
    Selects a context, preferring the non-interactive selectors and falling
    back to an interactive prompt listing the available contexts.

    @param ctxs : The {index: context} dict returned by contextLoader.loadContext.
    @param project : The project name to select by (optional).
    @param run_id : The run id to select by (optional).
    @param action : Verb used in the prompt message (e.g. "audit").
    @return : The selected context.
    @raise typer.Exit : If the prompted id is not in the list.
    """
    ctx = pickContext(ctxs, project=project, run_id=run_id)
    if ctx is not None:
        return ctx

    for ctx_id, candidate in ctxs.items():
        typer.echo(f"ID: {ctx_id} - Project: {candidate.projectName} - Working Dir: {candidate.workingDir}")

    ctx_id = typer.prompt(f"Enter the id to proceed with the {action}", type=int)
    if ctx_id not in ctxs:
        typer.echo("Invalid id. Please enter a valid id from the list.")
        raise typer.Exit(code=1)

    return ctxs[ctx_id]
