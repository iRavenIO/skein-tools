# skein-tools

Commands that set up a [Skein](https://github.com/iRavenIO/Skein) project, in the spirit of Laravel's `artisan`:

```console
skein init support-triage --model anthropic     # a project that runs, with the packages it needs
skein make step write_answer --model             # a project step from a template
skein add driver model --use anthropic           # install a driver, bind it, write its settings
skein add steps ai                               # install a step package and use it
```

They are added to the `skein` command through the core's entry point group `skein.commands` ([core docs/21](https://github.com/iRavenIO/Skein/blob/main/docs/21-run-controls.md#command-packages-skeincommands)). The specification is [docs/commands.md](docs/commands.md).

## Install

Once, for `skein init` anywhere:

```console
uv tool install --from "git+https://github.com/iRavenIO/Skein@main" \
                --with "git+https://github.com/iRavenIO/skein-tools@main" skein
```

Inside a project made by `skein init`, `uv run skein ...` uses the project's own copy (a dev dependency).

## Development

```console
uv sync
make check
uv run pytest -m live -q     # runs uv and git against GitHub in a temporary folder
```

Apache 2.0.
