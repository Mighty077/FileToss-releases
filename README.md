# FileToss releases

Desktop installers, update manifests and CI for [FileToss](https://drop.filetoss.win/). The source code lives in a private repository; this repository builds and checks it on GitHub's free runners.

## Download

Get the latest macOS (Apple Silicon) and Windows (x64) installers from [Releases](https://github.com/Mighty077/FileToss-releases/releases/latest). The Docker image is published as `ghcr.io/mighty077/filetoss` and `docker.io/mighty077/filetoss`.

## Install

- [English installation guide](INSTALL.md)
- [简体中文安装指南](INSTALL.zh-CN.md)

## How releases and checks work

- The private repository asks [Verify](.github/workflows/verify.yml) to check one commit. Only maintainers can start it.
- Each check runs through [q.sh](.github/scripts/q.sh), so the public log shows only whether it passed.
- When a check fails, its log is redacted and encrypted ([seal.py](.github/scripts/seal.py)). A separate job decrypts it and posts it to the private pull request or to a private issue ([report.py](.github/scripts/report.py)).
- Pushing a version tag in the private repository starts [Release](.github/workflows/release.yml): it checks the tag, runs Verify, builds and signs the desktop installers, tests the Docker image on both architectures, then publishes everything here.
- Signing keys and tokens live in environments that only `main` can use, or in repository secrets. Pull requests from forks never receive them.
