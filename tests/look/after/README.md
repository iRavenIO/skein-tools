# The pictures

What a person sees when a command has ended. Each state has six files: `<file>-40`, `<file>-80` and `<file>-120`, the columns of the terminal, each as `.ansi` with its colours and as `.txt` without. How they are made: [the folder above](../README.md).

Do not edit this page: `tests/look/pictures.py` writes it with the pictures.

| File | What it shows | Command |
|---|---|---|
| `init` | A new project | `skein init demo` |
| `init-model` | A new project with a real model: its key is missing | `skein init demo --steps ai --model anthropic` |
| `init-profile` | A new project with a model profile: its key and its address are missing | `skein init demo --steps none --model qwen` |
| `init-check` | A new project whose check finds a problem | `skein init demo --steps none` |
| `init-uv-failed` | `uv add` failed, for example without a network | `skein init demo` |
| `init-again` | The folder is a project already | `skein init` |
| `make` | A new step | `skein make step write_answer` |
| `make-test` | A new step that asks a model, with its test | `skein make step write_answer --model --test` |
| `make-using` | A new step with two models, each with its role | `skein make step check_answer --using '[writer] writes and [judge] checks'` |
| `make-once` | A new step that does its work once for each text | `skein make step send_reply --then --once '{text}'` |
| `make-otherwise` | A new step for a line that failed | `skein make step standard_answer --otherwise 'the standard answer for {label} is taken'` |
| `make-problem` | The step is written, and another step module cannot be loaded | `skein make step write_answer` |
| `make-exists` | The file of the step is there already | `skein make step text` |
| `add-driver` | A driver in place of a fake one: its key is missing | `skein add driver model --use anthropic` |
| `add-driver-note` | A driver without the setting that was given | `skein add driver files --use local --model gemma4` |
| `add-driver-class` | A driver class of the project: the package with its contract is missing | `skein add driver sql --use shop.db:Db` |
| `add-driver-unread` | A warning: the settings of the driver cannot be read | `skein add driver model --use anthropic` |
| `add-driver-uv-failed` | `uv add` failed | `skein add driver model --use anthropic` |
| `add-driver-unknown` | A name that the catalog does not know, and the names that it knows | `skein add driver paint` |
| `add-steps` | A step package whose steps need drivers | `skein add steps ai` |
| `add-steps-again` | A step package that the project uses already | `skein add steps data` |
| `add-service` | A model on a machine of the project | `skein add service assistant --model gemma4` |
| `add-service-by-hand` | `skein.toml` cannot be edited: the lines to copy | `skein add service assistant --model gemma4` |
| `add-executor` | An executor that runs lines in containers | `skein add executor docker` |
| `add-executor-kept` | The project has such an executor already | `skein add executor docker` |
| `add-store` | A store for the runs: its keys are missing | `skein add store s3` |
| `add-store-kept` | The project has the store already | `skein add store s3` |
| `add-tracer` | A tracer | `skein add tracer otlp` |
| `add-tracer-kept` | The project has the tracer already | `skein add tracer otlp` |
| `upgrade` | The packages and the flows are upgraded | `skein upgrade` |
| `upgrade-left` | A line of a flow keeps its old form | `skein upgrade` |
| `upgrade-dry-run` | What an upgrade would run | `skein upgrade --dry-run` |
| `upgrade-lock-failed` | `uv lock` failed | `skein upgrade` |
| `ci-github` | A CI job for GitHub | `skein ci init github` |
| `ci-gitlab` | A CI job for GitLab, for a flow that reads an input | `skein ci init gitlab --flow flows/hello.skein` |
| `ci-by-hand` | `.gitlab-ci.yml` cannot be edited: the line to copy | `skein ci init gitlab` |
| `ci-exists` | The file of the job is there already | `skein ci init github` |
| `image` | An image with the packages | `skein image build` |
| `image-full` | An image with the packages and the project, pushed | `skein image build --full --push` |
| `image-print` | The Dockerfile only | `skein image build --print` |
| `image-failed` | The build failed | `skein image build` |
| `image-push-failed` | The registry refused the image | `skein image build --push` |
| `image-no-instance` | No executor instance has an image | `skein image build` |
| `help-init` | The help of `skein init` | `skein init --help` |
| `help-make-step` | The help of `skein make step` | `skein make step --help` |
| `help-add-driver` | The help of `skein add driver` | `skein add driver --help` |
| `doctor` | Two executor instances that have what they need | `skein doctor` |
| `doctor-wrong` | Two executor instances with a fault | `skein doctor` |
| `doctor-type` | An executor type that is not installed | `skein doctor` |
| `doctor-unread` | A flow with problems | `skein doctor` |
| `doctor-setting` | Problems in `skein.toml` | `skein doctor` |
| `trigger` | The files that start the flows | `skein trigger init` |
| `trigger-again` | The files are up to date | `skein trigger init` |
| `trigger-print` | The content of a file only | `skein trigger init --print --writer crontab` |
| `trigger-nothing` | No flow has a START line | `skein trigger init` |
| `trigger-stale` | Files that no flow asks for any more | `skein trigger init` |
| `trigger-some` | A flow that one of the writers does not start | `skein trigger init` |
| `trigger-none` | A flow that the named writer does not start | `skein trigger init --writer github-actions` |
| `trigger-refused` | A START line that no installed writer knows | `skein trigger init` |
| `trigger-edited` | A file that somebody edited | `skein trigger init` |
| `trigger-broken` | A START line that no step fits | `skein trigger init` |
