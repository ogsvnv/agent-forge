from dsh_worker.tasks import validate_repository_url


def test_accepts_github_ssh_urls():
    assert validate_repository_url("git@github.com:owner/repository.git")
    assert validate_repository_url("ssh://git@github.com/owner/repository.git")


def test_rejects_non_github_and_https_urls():
    for value in (
        "https://github.com/owner/repository.git",
        "git@gitlab.com:owner/repository.git",
        "git@github.com:owner/repository.git;touch /tmp/pwned",
    ):
        try:
            validate_repository_url(value)
        except ValueError:
            continue
        raise AssertionError(f"URL should have been rejected: {value}")
