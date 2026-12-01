# Assignment 4, Step 2: the DEPLOYMENT way to add a Python package.
#
# Put this file next to your docker-compose.yaml, named exactly `Dockerfile`.
# Then, in docker-compose.yaml, replace the line
#
#     image: langflowai/langflow:1.11.4
#
# with the two lines
#
#     build: .
#     image: a4-langflow:1.11.4
#
# and run:   docker compose up -d --build
#
# Your image is now Langflow 1.11.4 plus the packages below. Unlike
# `docker compose exec ... uv pip install`, this survives deleting and
# recreating the container, and anyone who has your two files gets the same
# environment. That is the difference between testing and deployment.

# Pin the exact Langflow version. `latest` would move you to a new version
# whose components can differ from the ones your flows were built with.
FROM langflowai/langflow:1.11.4

# Pin the package version too, for the same reason. The second command imports
# it, so a package that installs but cannot import fails HERE, at build time,
# not later inside a flow.
RUN uv pip install --no-cache arch==9.0.0 \
 && python -c "import arch; print('arch', arch.__version__)"
