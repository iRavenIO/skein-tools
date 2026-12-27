# templates

The files that the commands write into a project. Each is a `string.Template` text: `${name}` is filled in, and `$$` gives one `$`. `render()` in [__init__.py](__init__.py) fills them.

| File | Written by | Becomes |
|---|---|---|
| `hello.skein.tmpl` | `skein init` | `flows/hello.skein` |
| `README.md.tmpl` | `skein init` | `README.md` of the new project |
| `model.yaml.tmpl` | `skein init` | `fixtures/model.yaml`, the answers of the fake model |
| `step.py.tmpl`, `step_model.py.tmpl` | `skein init`, `skein make step` | a step, without and with a model |
| `test_step.py.tmpl` | `skein make step --test` | the test of a step |
| `step_otherwise.py.tmpl`, `test_step_otherwise.py.tmpl` | `skein make step --otherwise` | a step for a line that has failed, and its test with a made-up failure |
| `github.yml.tmpl` | `skein ci init github` | `.github/workflows/skein.yml` |
| `gitlab.yml.tmpl` | `skein ci init gitlab` | `.gitlab/skein.yml` |
| `executor_docker.toml.tmpl` | `skein add executor docker` | the end of `skein.toml` |
| `store_s3.toml.tmpl` | `skein add store s3` | the end of `skein.toml` |
| `tracing_otlp.toml.tmpl` | `skein add tracer otlp` | the end of `skein.toml` |
| `service.toml.tmpl` | `skein add service` | the end of `skein.toml` |
| `Dockerfile.tmpl` | `skein image build` | `.skein/Dockerfile` |
| `Dockerfile.full.tmpl` | `skein image build --full` | the end of that file, with the project |

Rules: a template holds no secret. In the CI files a path is checked before it is filled in, because YAML, GitHub and the shell all read it. A missing name is an error, not an empty text.

Tests: `tests/test_init.py`, `tests/test_make.py`, `tests/test_make_otherwise.py`, `tests/test_ci_init.py`, `tests/test_image_build.py`, `tests/test_add_platform.py` and `tests/test_add_service.py`.
