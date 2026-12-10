"""Unit tests for CLI common (backend_context validation)."""

import pytest

from kospel_cmi.kospel.cmi import CmiClient
from kospel_cmi.tools.cli_common import backend_context


class TestBackendContextValidation:
    """Tests for backend_context validation and return values."""

    def test_backend_context_returns_none_when_no_url(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """backend_context returns None when --url is not provided."""

        class Args:
            url = None

        result = backend_context(Args())
        assert result is None
        captured = capsys.readouterr()
        assert "Error:" in captured.err
        assert "Specify --url" in captured.err

    @pytest.mark.asyncio
    async def test_backend_context_returns_cmi_client_when_url_provided(
        self,
    ) -> None:
        """backend_context yields a CmiClient when --url is provided."""

        class Args:
            url = "http://192.168.1.1/api/dev/65"

        cm = backend_context(Args())
        assert cm is not None
        async with cm as client:
            assert isinstance(client, CmiClient)
