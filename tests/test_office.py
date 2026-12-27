from collections.abc import Iterator
from http import HTTPStatus
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from agent_forge.office import OfficeRequestHandler

EXPECTED_STATIONS = 5


@pytest.fixture
def office_server() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), OfficeRequestHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join(timeout=2)
    server.server_close()


def test_office_page_is_served(office_server: str) -> None:
    with urlopen(office_server, timeout=2) as response:
        content = response.read().decode("utf-8")
        assert response.status == HTTPStatus.OK

    assert "План помещения" in content
    assert "демонстрационный макет" in content.lower()
    assert content.count('class="station state-') == EXPECTED_STATIONS


def test_health_check(office_server: str) -> None:
    with urlopen(f"{office_server}/healthz", timeout=2) as response:
        assert response.status == HTTPStatus.OK
        assert response.headers["Content-Type"] == "application/json; charset=utf-8"
        assert response.read() == b'{"status": "ok"}'


def test_unknown_path_returns_404(office_server: str) -> None:
    with pytest.raises(HTTPError) as error:
        urlopen(f"{office_server}/missing", timeout=2)

    assert error.value.code == HTTPStatus.NOT_FOUND
