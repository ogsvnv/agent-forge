import pytest

from dsh_worker.tasks import validate_repository_url


@pytest.mark.parametrize(
    "repository_url",
    [
        "git@github.com:owner/repository.git",
        "ssh://git@github.com/owner/repository.git",
    ],
)
def test_accepts_github_ssh_urls(repository_url):
    assert validate_repository_url(repository_url) == repository_url


@pytest.mark.parametrize(
    "repository_url",
    [
        "https://github.com/owner/repository.git",
        "git@gitlab.com:owner/repository.git",
        "git@github.com:owner/repository.git;touch /tmp/pwned",
    ],
)
def test_rejects_non_github_and_https_urls(repository_url):
    with pytest.raises(ValueError, match="SSH URL for github.com"):
        validate_repository_url(repository_url)
