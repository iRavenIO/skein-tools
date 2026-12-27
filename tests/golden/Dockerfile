# Written by `skein image build`. Its folder is the build context.

FROM docker.io/library/python:3.12-bookworm AS packages
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/skein \
    UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1
WORKDIR /build
COPY pyproject.toml uv.lock ./
# Private repositories need a login: build with --secret id=netrc,env=<variable>, whose value is
# the text of a netrc file, or with --secret id=netrc,src=<file>.
# It is there for this line only and does not stay in the image.
RUN --mount=type=secret,id=netrc,target=/root/.netrc \
    uv sync --frozen --no-dev --no-install-project

FROM docker.io/library/python:3.12-slim-bookworm
COPY --from=packages /opt/skein /opt/skein
ENV PATH=/opt/skein/bin:$PATH
# The SHA-256 of uv.lock: a worker refuses a job that was planned with another one.
ENV SKEIN_LOCK_HASH=36676ffeed4b9c70a4735cc427984f783c21d94a683b6f6e98e0b195480dbb32
