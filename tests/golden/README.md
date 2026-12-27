# golden

What `skein image build` must write for the sample project of [test_image_build.py](../test_image_build.py), byte for byte.

| File | Made by |
|---|---|
| `Dockerfile` | `skein image build` |
| `Dockerfile.full` | `skein image build --full` |

The commands `docker` and `podman` never read these files here: no test builds an image. After a wanted change of `src/skein_tools/templates/Dockerfile.tmpl`, change them by hand and read the difference.

```console
uv run pytest tests/test_image_build.py -q
```
