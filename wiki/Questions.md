# Questions

Answers about skein-tools: the commands that set up a Skein project and keep it current. Questions about flows, steps, runs and drivers are in the [questions about Skein Core](https://github.com/iRavenIO/Skein/blob/main/wiki/Questions.md).

The outputs are those of a pipe. A terminal shows the same words in another layout. `...` marks lines that were left out.

**Starting a project**

- [How do I start a new Skein project?](#how-do-i-start-a-new-skein-project)
- [Can I start with a real model, or with a server such as DeepSeek?](#can-i-start-with-a-real-model-or-with-a-server-such-as-deepseek)
- [`skein init` says that a workspace takes my folder in. What now?](#skein-init-says-that-a-workspace-takes-my-folder-in-what-now)

**Adding steps, drivers, stores and executors**

- [How do I add a step of my own?](#how-do-i-add-a-step-of-my-own)
- [How do I write a step for a line that has failed?](#how-do-i-write-a-step-for-a-line-that-has-failed)
- [How do I add a driver, such as a real model?](#how-do-i-add-a-driver-such-as-a-real-model)
- [`skein add driver` says "--use is missing". What do I write?](#skein-add-driver-says---use-is-missing-what-do-i-write)
- [How do I add the steps for GitLab, HTTP or another service?](#how-do-i-add-the-steps-for-gitlab-http-or-another-service)
- [`skein add driver sql` says that there is no provider. What now?](#skein-add-driver-sql-says-that-there-is-no-provider-what-now)
- [How do I keep the runs in S3?](#how-do-i-keep-the-runs-in-s3)
- [How do I run lines in containers?](#how-do-i-run-lines-in-containers)
- [I want a model on my own machine. How?](#i-want-a-model-on-my-own-machine-how)

**Upgrading**

- [How do I upgrade Skein in my project?](#how-do-i-upgrade-skein-in-my-project)
- [My project takes Skein from git addresses. How do I move to PyPI?](#my-project-takes-skein-from-git-addresses-how-do-i-move-to-pypi)
- [`uv` failed. Is my project half changed?](#uv-failed-is-my-project-half-changed)

**CI on GitHub and GitLab**

- [How do I run my flows on GitHub or GitLab?](#how-do-i-run-my-flows-on-github-or-gitlab)
- [`skein ci init` says that the job file exists. How do I write it again?](#skein-ci-init-says-that-the-job-file-exists-how-do-i-write-it-again)

**Images**

- [How do I build the image for my containers?](#how-do-i-build-the-image-for-my-containers)
- [The image build cannot fetch a private repository. How do I give it a login?](#the-image-build-cannot-fetch-a-private-repository-how-do-i-give-it-a-login)

**Starting flows from outside**

- [How do I start flows on a schedule or from a platform?](#how-do-i-start-flows-on-a-schedule-or-from-a-platform)
- [`skein trigger init` says that files were edited. What do I do?](#skein-trigger-init-says-that-files-were-edited-what-do-i-do)

**Doctor and faults**

- [How do I know that every executor has what it needs?](#how-do-i-know-that-every-executor-has-what-it-needs)
- [`skein doctor` says "missing", but the key is in `.env`. Why?](#skein-doctor-says-missing-but-the-key-is-in-env-why)
- [The command says "no skein.toml here or above". What is wrong?](#the-command-says-no-skeintoml-here-or-above-what-is-wrong)
- [The command says "skein-tools needs uv". What do I install?](#the-command-says-skein-tools-needs-uv-what-do-i-install)

## How do I start a new Skein project?

Run `skein init <folder>`: it makes a project that runs at once, without a key.

```console
uv tool install skein-core --with skein-tools    # once on your machine
skein init demo
```

```text
+ skein.toml
+ flows/hello.skein
+ steps/__init__.py
+ steps/hello.py
+ fixtures/model.yaml
+ .gitignore
+ README.md
+ .env.example
+ config/drivers/files.yaml
+ config/drivers/search.yaml
ran: uv init --bare --python 3.12 --no-workspace
ran: uv add 'skein-core>=0.11.1' skein-steps-data skein-steps-ai skein-drivers-files skein-drivers-search skein-drivers-model
ran: uv add --dev 'skein-tools>=0.7.1' pytest
ran: uv run skein check

skein check: ok

next, in /home/mira/demo:
uv run skein run flows/hello.skein --input name=Mira
uv run skein add driver model --use anthropic     # a real model
uv run skein make step <name>                     # a step of your own
```

Options and files: [skein init](../docs/commands.md#skein-init-folder---steps-list---model-provider-or-profile---python-version). How to run and check a flow: [Core questions](https://github.com/iRavenIO/Skein/blob/main/wiki/Questions.md#how-do-i-run-my-first-flow).

## Can I start with a real model, or with a server such as DeepSeek?

Yes: give `--model` a provider (`openai`, `anthropic`, `minimax`, `gemini`) or a model profile, and set the key.

```console
skein init ds --model deepseek --steps ai
```

```text
...
ran: uv add 'skein-core>=0.11.1' skein-steps-ai skein-drivers-files skein-drivers-search 'skein-drivers-model[openai]'
ran: uv add --dev 'skein-tools>=0.7.1' pytest
ran: uv run skein check

skein check: ok
set SKEIN_DRIVERS__MODEL__API_KEY (in .env, or: read -s KEY && export SKEIN_DRIVERS__MODEL__API_KEY=$KEY)
...
```

Write the name of the model in `config/drivers/model.yaml`. See [model profiles](../docs/commands.md#model-profiles).

## `skein init` says that a workspace takes my folder in. What now?

Add the `exclude` line from the message to the `pyproject.toml` that it names, then run the command again.

```console
skein init demo
```

```text
skein init: the workspace of /home/mira/ws/pyproject.toml takes this folder in
  uv allows no project with a workspace of its own inside another workspace.
  Add exclude = ["demo"] to [tool.uv.workspace] of that file, then run the command again.
```

The exit status is 2 and nothing is changed.

## How do I add a step of my own?

Run `skein make step <name>`; `--model` writes a step that asks the model, `--test` a test for it.

```console
uv run skein make step write_answer --model --test
```

```text
+ steps/write_answer.py
+ tests/test_write_answer.py

example: WHEN write answer some text
next: uv run skein describe "WHEN write answer some text"
```

Edit the sentence and the prompt. See [skein make step](../docs/commands.md#skein-make-step-name---given--when--then--otherwise-sentence---model---using-sentence---once-template---test) and [how to write a step](https://github.com/iRavenIO/Skein/blob/main/wiki/Questions.md#how-do-i-write-a-step).

## How do I write a step for a line that has failed?

Give `skein make step` the sentence that follows `OTHERWISE`, with `--otherwise`.

```console
uv run skein make step standard_answer --otherwise "the standard answer for {label} is taken"
```

```text
+ steps/standard_answer.py
+ tests/test_standard_answer.py

in a flow, under the line that may fail:
    OTHERWISE the standard answer for some text is taken
Its outputs take the place of those of the line: give them the same names and types.

next: uv run skein describe standard_answer
```

See [a step for a line that has failed](../docs/commands.md#a-step-for-a-line-that-has-failed).

## How do I add a driver, such as a real model?

Run `skein add driver <binding> --use <provider>`: it installs the package, binds it in `skein.toml` and writes its settings.

```console
uv run skein add driver model --use anthropic
```

```text
drivers.model: use was fake:fixtures/model.yaml
~ skein.toml
+ config/drivers/model.yaml
~ .env.example
ran: uv add 'skein-drivers-model[anthropic]'
set SKEIN_DRIVERS__MODEL__API_KEY (in .env, or: read -s KEY && export SKEIN_DRIVERS__MODEL__API_KEY=$KEY)
under a step line of a flow: WITH the model driver [model]

$ uv run skein config drivers.model
drivers.model.api_key = <missing> (missing)
drivers.model.model = <missing> (missing)
drivers.model.max_tokens = 1024 (default)
...
```

The command ends with status 0 although the key and the name of the model are still missing. See [skein add driver](../docs/commands.md#skein-add-driver-binding---use-provider---profile-name---model-name), [the known drivers](../docs/catalog.md#drivers) and [where a key goes](https://github.com/iRavenIO/Skein/blob/main/wiki/Questions.md#where-do-i-put-an-api-key).

## `skein add driver` says "--use is missing". What do I write?

The binding has several providers: name one with `--use`.

```console
uv run skein add driver model
```

```text
skein add driver: --use is missing (or --profile, for a model server)
  model has more than one provider: openai, anthropic, minimax, gemini.
  Choose one, such as: uv run skein add driver model --use openai
```

`files`, `speech` and `decide` have several providers too.

## How do I add the steps for GitLab, HTTP or another service?

Run `skein add steps <package>`, then add the drivers that it names.

```console
uv run skein add steps http
```

```text
~ skein.toml
ran: uv add skein-steps-http
uv run skein add driver http --use api

skein check: ok
```

The third line is for you to run. See [skein add steps](../docs/commands.md#skein-add-steps-package).

## `skein add driver sql` says that there is no provider. What now?

`sql` and `queue` have a contract only: write a class for it in your project and bind that class.

```console
uv run skein add driver sql
```

```text
skein add driver: skein-drivers-sql has the contract of sql and no provider yet. Write a class for skein_drivers_sql:Sql in your project
  The command installs the drivers that its catalog knows.
  Then bind your class, or use --use fake:<file> for scripted answers.
  uv add "skein-drivers-sql"
  uv run skein add driver sql --use <module:Class>
```

See [skein add driver](../docs/commands.md#skein-add-driver-binding---use-provider---profile-name---model-name).

## How do I keep the runs in S3?

Run `skein add store s3`, write your bucket into `[store] url` and set the two keys.

```console
uv run skein add store s3
```

```text
~ skein.toml
+ config/drivers/storage.yaml
~ .env.example
ran: uv add skein-stores-s3
set SKEIN_DRIVERS__STORAGE__ACCESS_KEY_ID (in .env, or: read -s KEY && export SKEIN_DRIVERS__STORAGE__ACCESS_KEY_ID=$KEY)
set SKEIN_DRIVERS__STORAGE__SECRET_ACCESS_KEY (in .env, or: read -s KEY && export SKEIN_DRIVERS__STORAGE__SECRET_ACCESS_KEY=$KEY)
for another store than AWS: endpoint_url, region and addressing_style in drivers/storage.yaml of the config folder

next: write your bucket in place of my-bucket in [store] url, then uv run skein doctor
```

Runs in the old folder are not moved. See [skein add store s3](../docs/commands.md#skein-add-store-s3).

## How do I run lines in containers?

Run `skein add executor docker`, then build the image and put `REQUIRES ... [container]` under the lines that run there.

```console
uv run skein add executor docker
```

```text
~ skein.toml
ran: uv add skein-executors-docker

next: uv run skein image build, then uv run skein doctor
```

See [skein add executor](../docs/commands.md#skein-add-executor-type).

## I want a model on my own machine. How?

Run `skein add service <name> --model <model>`: the model starts with a run and stops with it.

```console
uv run skein add service assistant --model gemma4
```

```text
~ skein.toml
ran: uv add 'skein-drivers-local[ollama]'

in a flow:
  BACKGROUND:
    SERVE the model [assistant]
and under each line that uses it:
    WITH the model [assistant]

Ollama itself has to be on the machine: https://ollama.com

next: uv run skein config services.assistant
```

See [skein add service](../docs/commands.md#skein-add-service-name---model-model---runner-ollamatransformers).

## How do I upgrade Skein in my project?

Run `skein upgrade --dry-run` to see what it would do, then `skein upgrade`: it upgrades every Skein package together.

```console
uv run skein upgrade --dry-run
```

```text
before:
  skein-core  0.10.0  1a2b3c4d
  skein-drivers-model  0.4.1  2b3c4d5e
  skein-steps-ai  0.3.0  3c4d5e6f
  skein-tools  0.6.0  9f8e7d6c
would move from a git address to PyPI: skein-core, skein-drivers-model, skein-tools
keeps a git address with a tag or a commit: skein-steps-ai; remove it to take the package from PyPI

would run:
  uv lock --upgrade-package skein-core --upgrade-package skein-drivers-model --upgrade-package skein-steps-ai --upgrade-package skein-tools
  uv sync
  uv run skein migrate with
  uv run skein migrate requires
```

See [skein upgrade](../docs/commands.md#skein-upgrade---dry-run).

## My project takes Skein from git addresses. How do I move to PyPI?

Run `skein upgrade` with the newest commands: it writes the package names in place of the addresses at `main`, then upgrades.

```console
uv tool install --upgrade skein-core --with skein-tools
skein upgrade
```

The second command, in the project of the question above:

```text
...
after:
  skein-core  1a2b3c4d -> no commit  0.10.0 -> 0.11.1
  skein-drivers-model  2b3c4d5e -> no commit  0.4.1 -> 0.4.2
  skein-steps-ai  unchanged
  skein-tools  9f8e7d6c -> no commit  0.6.0 -> 0.7.1
...
moves from a git address to PyPI: skein-core, skein-drivers-model, skein-tools
keeps a git address with a tag or a commit: skein-steps-ai; remove it to take the package from PyPI

~ pyproject.toml
~ uv.lock
...
```

The versions are an example. An address with a tag or a commit is your choice and stays. If `pyproject.toml` names the core `skein @ git+...`, its name before 0.7.0, the command does not rename it: replace that line with `skein-core>=0.11.1` first. See [skein upgrade](../docs/commands.md#skein-upgrade---dry-run).

## `uv` failed. Is my project half changed?

`skein add` leaves `skein.toml` as it was, and `skein upgrade` puts `pyproject.toml` and `uv.lock` back.

```console
uv run skein add driver gitlab    # without a network
```

```text
error: No answer from pypi.org
  Check the network.
Changed so far:
ran: uv add skein-drivers-gitlab
skein add driver: uv add skein-drivers-gitlab failed (exit 2)
  The package is not installed, so the project was not changed for it.
  Correct it, then run the command again.
```

The words of `uv` come first. After a failed `skein init`, remove `skein.toml` and run it again.

## How do I run my flows on GitHub or GitLab?

Run `skein ci init github` or `skein ci init gitlab`, set the secrets that it names, and commit the files.

```console
uv run skein ci init github
```

```text
+ .github/workflows/skein.yml

set SKEIN_DRIVERS__MODEL__API_KEY (no value is in the files)
  GitHub: Settings > Secrets and variables > Actions > New repository secret

these flows read an input, and the job gives none; name a variable for it in [inputs.env] of skein.toml:
  flows/hello.skein

next: commit the files and push
```

These files did not run on GitHub yet. See [skein ci init](../docs/commands.md#skein-ci-init-githubgitlab---level-2-flow---flow-path---force) and [a job for each line](../docs/ci.md).

## `skein ci init` says that the job file exists. How do I write it again?

Look at your changes first, then add `--force`, which replaces the file.

```console
uv run skein ci init github
```

```text
skein ci init: .github/workflows/skein.yml exists; add --force to replace it
  The file may have changes of your own.
  Look at it first, then run: uv run skein ci init github --force
```

## How do I build the image for my containers?

Run `skein image build`, then write the tag that it prints into `skein.toml`.

```console
uv run skein image build
```

```text
+ .skein/.gitignore
+ .skein/Dockerfile
+ .skein/pyproject.toml
+ .skein/uv.lock
ran: docker build --file .skein/Dockerfile --tag shop:dbab12665d98 .skein

next: in the options of [executors.docker] of skein.toml, image = "shop:dbab12665d98"
```

The words of Docker are left out here. Build again after each change of `uv.lock`. See [skein image build](../docs/commands.md#skein-image-build---instance-name---full---push---command-dockerpodman---secret-login---print).

## The image build cannot fetch a private repository. How do I give it a login?

Put the text of a netrc file into a variable and name the variable with `--secret`.

```console
uv run skein image build --secret id=netrc,env=SKEIN_NETRC    # the variable is not set
```

```text
skein image build: the variable of --secret id=netrc,env=<variable> is not set, or empty
  The build takes the login for private repositories from it.
  Export the variable with the text of a netrc file, then run the command again.
```

Never put the token on the command line. See [a login for private repositories](../docs/commands.md#a-login-for-private-repositories).

## How do I start flows on a schedule or from a platform?

Write a `START` line in the flow and run `skein trigger init`, which writes a crontab, a GitLab file and GitHub workflows.

```console
uv run skein trigger init    # flows/morning.skein: every day at 07:30; flows/often.skein: every 2 minutes
```

```text
+ .github/workflows/skein-morning.yml
+ .gitlab/skein.gitlab-ci.yml
+ deploy/skein.crontab
+ .skein-triggers.json

next: read the first lines of each file, then commit them

github-actions does not start:
  flows/often.skein (crontab, gitlab-ci do)
```

GitHub starts a schedule every 5 minutes at most. Skein has [no server of its own](https://github.com/iRavenIO/Skein/blob/main/wiki/Questions.md#does-skein-have-a-server-or-a-scheduler). See [skein trigger init](../docs/commands.md#skein-trigger-init---writer-name----print---force).

## `skein trigger init` says that files were edited. What do I do?

Keep your changes elsewhere, then run it with `--force`; `--print` shows the new content first.

```console
uv run skein trigger init
```

```text
skein trigger init: these files were edited, or this command did not write them
  Nothing was written.
  Keep your changes elsewhere, then add --force to replace them; --print shows the new content. The files:
  deploy/skein.crontab
```

## How do I know that every executor has what it needs?

Run `skein doctor`: it names the type, the image and the secrets of each instance.

```console
uv run skein doctor
```

```text
local
  type     local, installed
  store    direct
  project  mounted
  secrets  none needed
docker
  type     docker, installed
  store    direct
  project  mounted
  image    shop:dbab12665d98, built for this uv.lock
  secrets  missing: SKEIN_DRIVERS__MODEL__API_KEY
```

The exit status here is 2. Set the variable where the instance reads its secrets; `--env .env` reads a file. See [skein doctor](../docs/commands.md#skein-doctor---env-file).

## `skein doctor` says "missing", but the key is in `.env`. Why?

`skein doctor` does not read `.env` by itself: name the file with `--env`.

```console
uv run skein doctor --env .env
```

The output has the form of the question above, and ends with `secrets  none missing (1 needed)` when the key is there. See [skein doctor](../docs/commands.md#skein-doctor---env-file).

## The command says "no skein.toml here or above". What is wrong?

You are outside a project: go to its folder, or make one with `skein init`.

```console
uv run skein doctor
```

```text
skein doctor: no skein.toml here or above; run skein init
  A project is a folder with a skein.toml.
  Go to the folder of the project, or make one: uv run skein init demo
```

## The command says "skein-tools needs uv". What do I install?

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and make sure that it is on your `PATH`.

```console
skein init demo    # without uv
```

```text
skein init: skein-tools needs uv: https://docs.astral.sh/uv/
  uv installs the packages of a project, and it is not on the PATH.
  Install uv, then run the command again.
```
