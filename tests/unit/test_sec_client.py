"""Unit tests for SEC EDGAR HTTP client."""

import json
import os
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import ClientError, ClientResponseError

from financial_database.providers.sec.client import (
    SEC_COMPANY_TICKERS_URL,
    SECClient,
    SECClientError,
    SECNotFoundError,
    SECRateLimitError,
    SECServerError,
)


@pytest.fixture
def mock_aiohttp_session():
    """Create a mock aiohttp session."""
    session = AsyncMock()

    # Mock response that works as async context manager
    response = AsyncMock()
    response.status = 200
    response.read = AsyncMock(return_value=b'{"data": []}')
    response.headers = {"Content-Type": "application/json"}
    response.text = AsyncMock(return_value='{"data": []}')

    # Mock session.get to return a context manager when called
    # session.get() should return an async context manager
    context_manager = AsyncMock()
    # When we call __aenter__ on the context manager, it returns a coroutine
    # When that coroutine is awaited, it yields the response
    context_manager.__aenter__ = AsyncMock()
    # Make the coroutine from __aenter__ yield our response when awaited
    context_manager.__aenter__.return_value = response
    # __aexit__ should return a coroutine (yielding None)
    context_manager.__aexit__ = AsyncMock(return_value=None)

    # session.get is a method that when called returns the context manager
    session.get = MagicMock(return_value=context_manager)

    session.closed = False
    return session


@pytest.fixture
def sec_client():
    """Create an SEC client for testing."""
    with patch.dict(os.environ, {"SEC_USER_AGENT": "test-agent"}):
        return SECClient(max_retries=2)


class TestSECClientInitialization:
    """Test SEC client initialization."""

    def test_init_with_user_agent(self):
        """Test client initialization with user agent."""
        client = SECClient(user_agent="test-agent")
        assert client._user_agent == "test-agent"

    def test_init_with_env_user_agent(self):
        """Test client initialization with environment user agent."""
        with patch.dict(os.environ, {"SEC_USER_AGENT": "env-agent"}):
            client = SECClient()
            assert client._user_agent == "env-agent"

    def test_init_without_user_agent_raises(self):
        """Test that missing user agent raises ValueError."""
        with (
            patch.dict(os.environ, {}, clear=True),
            pytest.raises(ValueError, match="SEC_USER_AGENT is required"),
        ):
            SECClient()

    def test_init_with_max_retries(self):
        """Test client initialization with custom max_retries."""
        client = SECClient(user_agent="test", max_retries=5)
        assert client._max_retries == 5

    def test_init_default_max_retries(self):
        """Test client initialization with default max_retries."""
        client = SECClient(user_agent="test")
        assert client._max_retries == 5  # Updated default


class TestGetCompanyTickers:
    """Test get_company_tickers method."""

    @pytest.mark.asyncio
    async def test_get_company_tickers_from_remote_url(
        self, sec_client, mock_aiohttp_session
    ):
        """Test fetching company tickers from remote URL."""
        # Mock response data
        mock_data = {
            "data": [
                ["0000320193", "Apple Inc.", "AAPL", "NASDAQ"],
                ["0000020340", "Tesla Inc.", "TSLA", "NASDAQ"],
            ]
        }

        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(
                sec_client, "_request_with_retry", return_value=mock_data
            ) as mock_request,
        ):
            companies = await sec_client.get_company_tickers()

            # Verify the request was made
            mock_request.assert_called_once()
            call_args = mock_request.call_args[0]
            assert call_args[0] == SEC_COMPANY_TICKERS_URL

            # Verify results
            assert len(companies) == 2
            assert companies[0].cik == "0000320193"
            assert companies[0].name == "Apple Inc."
            assert companies[0].ticker == "AAPL"
            assert companies[0].exchange == "NASDAQ"

            assert companies[1].cik == "0000020340"
            assert companies[1].name == "Tesla Inc."
            assert companies[1].ticker == "TSLA"
            assert companies[1].exchange == "NASDAQ"

    @pytest.mark.asyncio
    async def test_get_company_tickers_from_local_file(self):
        """Test fetching company tickers from local file."""
        # Create a temporary file with test data
        test_data = {
            "data": [
                ["0000320193", "Apple Inc.", "AAPL", "NASDAQ"],
                ["0000020340", "Tesla Inc.", "TSLA", "NASDAQ"],
            ]
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(test_data, f)
            temp_file = f.name

        try:
            # Patch the SEC_COMPANY_TICKERS_URL constant directly
            with (
                patch(
                    "financial_database.providers.sec.client.SEC_COMPANY_TICKERS_URL",
                    temp_file,
                ),
                patch.dict(os.environ, {"SEC_USER_AGENT": "test-agent"}),
            ):
                test_client = SECClient(max_retries=2)
                companies = await test_client.get_company_tickers()

                # Verify results
                assert len(companies) == 2
                assert companies[0].cik == "0000320193"
                assert companies[0].name == "Apple Inc."
                assert companies[0].ticker == "AAPL"
                assert companies[0].exchange == "NASDAQ"

                assert companies[1].cik == "0000020340"
                assert companies[1].name == "Tesla Inc."
                assert companies[1].ticker == "TSLA"
                assert companies[1].exchange == "NASDAQ"
        finally:
            # Clean up temp file
            os.unlink(temp_file)

    @pytest.mark.asyncio
    async def test_get_company_tickers_from_file_url(self):
        """Test fetching company tickers from file:// URL."""
        # Create a temporary file with test data
        test_data = {
            "data": [
                ["0000320193", "Apple Inc.", "AAPL", "NASDAQ"],
            ]
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(test_data, f)
            temp_file = f.name

        try:
            file_url = f"file://{temp_file}"
            # Patch the SEC_COMPANY_TICKERS_URL constant directly
            with (
                patch(
                    "financial_database.providers.sec.client.SEC_COMPANY_TICKERS_URL",
                    file_url,
                ),
                patch.dict(os.environ, {"SEC_USER_AGENT": "test-agent"}),
            ):
                test_client = SECClient(max_retries=2)
                companies = await test_client.get_company_tickers()

                # Verify results
                assert len(companies) == 1
                assert companies[0].cik == "0000320193"
                assert companies[0].name == "Apple Inc."
                assert companies[0].ticker == "AAPL"
                assert companies[0].exchange == "NASDAQ"
        finally:
            # Clean up temp file
            os.unlink(temp_file)

    @pytest.mark.asyncio
    async def test_get_company_tickers_local_file_not_found(self):
        """Test handling of missing local file."""
        # Patch the SEC_COMPANY_TICKERS_URL constant directly
        with (
            patch(
                "financial_database.providers.sec.client.SEC_COMPANY_TICKERS_URL",
                "/nonexistent/file.json",
            ),
            patch.dict(os.environ, {"SEC_USER_AGENT": "test-agent"}),
            pytest.raises(SECClientError, match="Failed to load local file"),
        ):
            test_client = SECClient(max_retries=2)
            await test_client.get_company_tickers()

    @pytest.mark.asyncio
    async def test_get_company_tickers_local_file_invalid_json(self):
        """Test handling of invalid JSON in local file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write('{"invalid": json}')  # Invalid JSON
            temp_file = f.name

        try:
            # Patch the SEC_COMPANY_TICKERS_URL constant directly
            with (
                patch(
                    "financial_database.providers.sec.client.SEC_COMPANY_TICKERS_URL",
                    temp_file,
                ),
                patch.dict(os.environ, {"SEC_USER_AGENT": "test-agent"}),
                pytest.raises(SECClientError, match="Failed to load local file"),
            ):
                test_client = SECClient(max_retries=2)
                await test_client.get_company_tickers()
        finally:
            os.unlink(temp_file)

    @pytest.mark.asyncio
    async def test_get_company_tickers_empty_data(self, sec_client):
        """Test handling of empty data response."""
        mock_data = {"data": []}

        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_request_with_retry", return_value=mock_data),
        ):
            companies = await sec_client.get_company_tickers()
            assert len(companies) == 0

    @pytest.mark.asyncio
    async def test_get_company_tickers_memoized_per_instance(self, sec_client):
        """The parsed tickers list is fetched at most once per client instance.

        update-incremental / sync_company call get_company_tickers for every
        company; without memoization the ~12k-company JSON is re-downloaded and
        re-parsed each time. force_refresh=True must bypass the cache.
        """
        mock_data = {"data": [["0000320193", "Apple Inc.", "AAPL", "NASDAQ"]]}

        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(
                sec_client, "_request_with_retry", return_value=mock_data
            ) as mock_request,
        ):
            first = await sec_client.get_company_tickers()
            second = await sec_client.get_company_tickers()

            # Only the first call touches the network layer
            assert mock_request.call_count == 1
            assert first is second
            assert [c.cik for c in first] == ["0000320193"]

            refreshed = await sec_client.get_company_tickers(force_refresh=True)
            assert mock_request.call_count == 2
            assert [c.cik for c in refreshed] == ["0000320193"]

    @pytest.mark.asyncio
    async def test_get_company_tickers_malformed_items(self):
        """Test handling of malformed items in data array."""
        mock_data = {
            "data": [
                ["0000320193", "Apple Inc.", "AAPL", "NASDAQ"],  # Valid
                ["0000020340"],  # Missing fields
                ["not_a_number", "Invalid CIK", "INVALID", "NYSE"],  # Invalid CIK type
                [],  # Empty item
                None,  # None item
            ]
        }

        # Patch the _request_with_retry method directly on a client instance
        with patch.dict(os.environ, {"SEC_USER_AGENT": "test-agent"}):
            test_client = SECClient(max_retries=2)
            with patch.object(
                test_client, "_request_with_retry", return_value=mock_data
            ):
                companies = await test_client.get_company_tickers()
                # Only the first valid item should be processed
                assert len(companies) == 1
                assert companies[0].cik == "0000320193"


class TestGetCompanyFacts:
    """Test get_company_facts method."""

    @pytest.mark.asyncio
    async def test_get_company_facts_captures_units(self, sec_client):
        """The units dict key (USD, shares, USD/shares) must be preserved."""
        mock_data = {
            "cik": "0000320193",
            "entityName": "Apple Inc.",
            "facts": {
                "us-gaap": {
                    "Assets": {
                        "label": "Assets",
                        "units": {
                            "USD": [
                                {
                                    "val": 352755000000,
                                    "end": "2023-09-30",
                                    "fy": 2023,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2023-11-03",
                                    "accn": "0000320193-23-000106",
                                }
                            ]
                        },
                    },
                    "CommonStockSharesOutstanding": {
                        "label": "Shares",
                        "units": {
                            "shares": [
                                {
                                    "val": 15500000000,
                                    "end": "2023-09-30",
                                    "fy": 2023,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2023-11-03",
                                    "accn": "0000320193-23-000106",
                                }
                            ]
                        },
                    },
                    "EarningsPerShareBasic": {
                        "label": "EPS",
                        "units": {
                            "USD/shares": [
                                {
                                    "val": 6.13,
                                    "end": "2023-09-30",
                                    "fy": 2023,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2023-11-03",
                                    "accn": "0000320193-23-000106",
                                }
                            ]
                        },
                    },
                },
            },
        }

        with patch.object(
            sec_client, "_request", new_callable=AsyncMock, return_value=mock_data
        ):
            result = await sec_client.get_company_facts("0000320193")

        us_gaap = result.facts["us-gaap"]
        assert us_gaap["Assets"].values[0].unit == "USD"
        assert us_gaap["CommonStockSharesOutstanding"].values[0].unit == "shares"
        assert us_gaap["EarningsPerShareBasic"].values[0].unit == "USD/shares"


class TestRequestWithRetry:
    """Test _request_with_retry method."""

    @pytest.mark.asyncio
    async def test_request_with_retry_success(self, sec_client, mock_aiohttp_session):
        """Test successful request."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # Set up the mock session.get to return our context manager
            mock_aiohttp_session.get.return_value.__aenter__.return_value.read = (
                AsyncMock(return_value=b'{"key": "value"}')
            )
            mock_aiohttp_session.get.return_value.__aenter__.return_value.headers = {
                "Content-Type": "application/json"
            }
            mock_aiohttp_session.get.return_value.__aenter__.return_value.status = 200

            result = await sec_client._request_with_retry("http://test.com")
            assert result == {"key": "value"}

    @pytest.mark.asyncio
    async def test_request_with_retry_404(self, sec_client, mock_aiohttp_session):
        """Test 404 response raises SECNotFoundError."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # Make the response return status 404
            mock_response = AsyncMock()
            mock_response.status = 404
            mock_response.__aenter__ = AsyncMock(return_value=mock_response)
            mock_response.__aexit__ = AsyncMock(return_value=None)

            # Configure the mock session.get to return a context manager that yields this response
            mock_aiohttp_session.get.return_value.__aenter__.return_value = (
                mock_response
            )
            mock_aiohttp_session.get.return_value.__aexit__.return_value = None

            with pytest.raises(SECNotFoundError):
                await sec_client._request_with_retry("http://test.com/notfound")

    @pytest.mark.asyncio
    async def test_request_with_retry_429_then_success(
        self, sec_client, mock_aiohttp_session
    ):
        """Test 429 response with retry-after header, then success."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
            patch.object(sec_client, "_wait_with_shutdown_check") as mock_wait,
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # First response: 429 with Retry-After
            response_429 = AsyncMock()
            response_429.status = 429
            response_429.headers = {"Retry-After": "1"}
            response_429.__aenter__ = AsyncMock(return_value=response_429)
            response_429.__aexit__ = AsyncMock(return_value=None)

            # Second response: 200 OK
            response_200 = AsyncMock()
            response_200.status = 200
            response_200.read = AsyncMock(return_value=b'{"success": true}')
            response_200.headers = {"Content-Type": "application/json"}
            response_200.__aenter__ = AsyncMock(return_value=response_200)
            response_200.__aexit__ = AsyncMock(return_value=None)

            # Set up the mock session.get to return context managers that yield these responses
            mock_aiohttp_session.get.return_value.__aenter__.side_effect = [
                response_429,
                response_200,
            ]
            mock_aiohttp_session.get.return_value.__aexit__.side_effect = [None, None]

            result = await sec_client._request_with_retry(
                "http://test.com", max_retries=2
            )
            assert result == {"success": True}
            # Should have called wait once for the retry delay
            assert mock_wait.call_count >= 1

    @pytest.mark.asyncio
    async def test_request_with_retry_429_exhausted(
        self, sec_client, mock_aiohttp_session
    ):
        """Test 429 response when retries are exhausted."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # Response: 429 with Retry-After
            response = AsyncMock()
            response.status = 429
            response.headers = {"Retry-After": "1"}
            response.__aenter__ = AsyncMock(return_value=response)
            response.__aexit__ = AsyncMock(return_value=None)

            # Configure the mock session.get to return a context manager that yields this response
            mock_aiohttp_session.get.return_value.__aenter__.return_value = response
            mock_aiohttp_session.get.return_value.__aexit__.return_value = None

            with pytest.raises(
                SECRateLimitError, match="Rate limit exceeded after 2 retries"
            ):
                await sec_client._request_with_retry("http://test.com", max_retries=2)

    @pytest.mark.asyncio
    async def test_request_with_retry_5xx_then_success(
        self, sec_client, mock_aiohttp_session
    ):
        """Test 5xx response with retry, then success."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
            patch.object(sec_client, "_wait_with_shutdown_check") as mock_wait,
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # First response: 500 Internal Server Error
            response_500 = AsyncMock()
            response_500.status = 500
            response_500.__aenter__ = AsyncMock(return_value=response_500)
            response_500.__aexit__ = AsyncMock(return_value=None)

            # Second response: 200 OK
            response_200 = AsyncMock()
            response_200.status = 200
            response_200.read = AsyncMock(return_value=b'{"success": true}')
            response_200.headers = {"Content-Type": "application/json"}
            response_200.__aenter__ = AsyncMock(return_value=response_200)
            response_200.__aexit__ = AsyncMock(return_value=None)

            # Set up the mock session.get to return context managers that yield these responses
            mock_aiohttp_session.get.return_value.__aenter__.side_effect = [
                response_500,
                response_200,
            ]
            mock_aiohttp_session.get.return_value.__aexit__.side_effect = [None, None]

            result = await sec_client._request_with_retry(
                "http://test.com", max_retries=2
            )
            assert result == {"success": True}
            # Should have called wait once for the retry delay
            assert mock_wait.call_count >= 1

    @pytest.mark.asyncio
    async def test_request_with_retry_5xx_exhausted(
        self, sec_client, mock_aiohttp_session
    ):
        """Test 5xx response when retries are exhausted."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # Response: 500 Internal Server Error
            response = AsyncMock()
            response.status = 500
            response.__aenter__ = AsyncMock(return_value=response)
            response.__aexit__ = AsyncMock(return_value=None)

            # Configure the mock session.get to return a context manager that yields this response
            mock_aiohttp_session.get.return_value.__aenter__.return_value = response
            mock_aiohttp_session.get.return_value.__aexit__.return_value = None

            with pytest.raises(
                SECServerError, match="Server error 500 after 2 retries"
            ):
                await sec_client._request_with_retry("http://test.com", max_retries=2)

    @pytest.mark.asyncio
    async def test_request_with_retry_network_error_then_success(
        self, sec_client, mock_aiohttp_session
    ):
        """Test network error with retry, then success."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
            patch.object(sec_client, "_wait_with_shutdown_check") as mock_wait,
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # First call raises ClientError
            # Second call returns success
            response_200 = AsyncMock()
            response_200.status = 200
            response_200.read = AsyncMock(return_value=b'{"success": true}')
            response_200.headers = {"Content-Type": "application/json"}
            response_200.__aenter__ = AsyncMock(return_value=response_200)
            response_200.__aexit__ = AsyncMock(return_value=None)

            # Set up the mock session.get to raise ClientError first, then return success
            mock_aiohttp_session.get.return_value.__aenter__.side_effect = ClientError(
                "Network error"
            )
            mock_aiohttp_session.get.return_value.__aexit__.side_effect = None

            # Second call - need to set up the return value for when it's called again
            # We'll use a side effect that changes on the second call
            call_count = 0

            def side_effect(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                if call_count == 1:
                    # First call raises ClientError
                    raise ClientError("Network error")
                else:
                    # Second call returns success response
                    context_manager = AsyncMock()
                    context_manager.__aenter__.return_value = response_200
                    context_manager.__aexit__.return_value = None
                    return context_manager

            sec_client._session.get.side_effect = side_effect

            result = await sec_client._request_with_retry(
                "http://test.com", max_retries=2
            )
            assert result == {"success": True}
            # Should have called wait for network error retry
            assert mock_wait.call_count >= 1

    @pytest.mark.asyncio
    async def test_request_with_retry_network_error_exhausted(
        self, sec_client, mock_aiohttp_session
    ):
        """Test that network errors raise SECClientError after max_retries."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
            patch.object(sec_client, "_wait_with_shutdown_check") as mock_wait,
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # Always return network error
            mock_aiohttp_session.get.return_value.__aenter__.side_effect = ClientError(
                "Network error"
            )
            mock_aiohttp_session.get.return_value.__aexit__.return_value = None

            with pytest.raises(SECClientError, match="Network error after 2 retries"):
                await sec_client._request_with_retry("http://test.com", max_retries=2)

            # Should have waited between retries
            assert mock_wait.call_count >= 1

    @pytest.mark.asyncio
    async def test_request_with_retry_client_response_error(
        self, sec_client, mock_aiohttp_session
    ):
        """Test handling of ClientResponseError."""
        with (
            patch.object(sec_client, "_ensure_session"),
            patch.object(sec_client, "_rate_limit"),
        ):
            # Set the session on the client to our mock
            sec_client._session = mock_aiohttp_session

            # Configure the mock session.get to return a context manager that yields an error
            error_context_manager = AsyncMock()
            error_context_manager.__aenter__ = AsyncMock(
                side_effect=ClientResponseError(
                    request_info=MagicMock(),
                    history=(),
                    status=400,
                    message="Bad Request",
                    headers={},
                )
            )
            error_context_manager.__aexit__ = AsyncMock(return_value=None)

            mock_aiohttp_session.get.return_value = error_context_manager

            with pytest.raises(SECClientError, match="HTTP 400"):
                await sec_client._request_with_retry("http://test.com")


def _recent_block(accession="0000320193-22-000001", form="10-K"):
    """A minimal submissions ``filings.recent`` block with parallel arrays."""
    return {
        "accessionNumber": [accession],
        "form": [form],
        "filingDate": ["2022-11-04"],
        "reportDate": ["2022-09-24"],
        "primaryDocument": ["aapl-20220924.htm"],
        "primaryDocDescription": ["10-K"],
        "fy": [2022],
        "fp": ["FY"],
    }


class TestSubmissionsParsing:
    def test_parse_recent_filings_builds_filing(self, sec_client):
        recent = _recent_block()

        filings = sec_client._parse_recent_filings(recent, 320193)

        assert len(filings) == 1
        filing = filings[0]
        assert filing.accession_number == "0000320193-22-000001"
        assert filing.form == "10-K"
        assert filing.is_amended is False
        assert filing.fiscal_year == 2022
        assert filing.fiscal_period == "FY"

    def test_parse_recent_filings_marks_amendments(self, sec_client):
        recent = _recent_block(accession="0000320193-22-000001", form="10-K/A")

        filings = sec_client._parse_recent_filings(recent, 320193)

        assert filings[0].is_amended is True

    async def test_get_submissions_fetches_historical_files(self, sec_client):
        # Primary document: one recent filing + one historical file.
        primary = {
            "name": "Apple Inc.",
            "filings": {
                "recent": _recent_block(accession="0000320193-22-000002"),
                "files": [{"name": "older", "url": "http://hist/submissions.json"}],
            },
        }
        # Historical file: an older filing.
        historical = {
            "filings": {"recent": _recent_block(accession="0000320193-21-000001")}
        }
        sec_client._request = AsyncMock(side_effect=[primary, historical])

        submissions = await sec_client.get_submissions("0000320193")

        assert [f.accession_number for f in submissions.filings] == [
            "0000320193-22-000002",
            "0000320193-21-000001",
        ]

    async def test_get_submissions_deduplicates_accessions(self, sec_client):
        primary = {
            "name": "Apple Inc.",
            "filings": {
                "recent": _recent_block(accession="0000320193-22-000002"),
                "files": [{"name": "dup", "url": "http://hist/submissions.json"}],
            },
        }
        # Historical file repeats the same accession.
        historical = {
            "filings": {"recent": _recent_block(accession="0000320193-22-000002")}
        }
        sec_client._request = AsyncMock(side_effect=[primary, historical])

        submissions = await sec_client.get_submissions("0000320193")

        assert [f.accession_number for f in submissions.filings] == [
            "0000320193-22-000002"
        ]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
