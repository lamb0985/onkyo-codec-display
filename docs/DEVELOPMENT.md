# Development and publishing

[Back to README](../README.md)

Run `python -m unittest discover -s tests -v` from the repo root. The publish workflow runs tests, then builds AMD64 and ARM64 and publishes `lamb0985/ocd:latest` plus a commit SHA tag if the repository's Actions secret `DOCKERHUB_TOKEN` is configured. Existing secret values in other repositories cannot be retrieved by GitHub; add the same appropriately scoped token to this repository separately.
