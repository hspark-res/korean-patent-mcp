import httpx
import pytest

from korean_patent_mcp.kipris_api import KiprisAPIClient, KiprisConfig, MonthlyRequestLimitError

SUCCESS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<response>
  <header><resultCode>00</resultCode><resultMsg>SUCCESS</resultMsg></header>
  <body><items><PatentUtilityInfo>
    <ApplicationNumber>1020200123456</ApplicationNumber>
    <InventionName>Test Patent</InventionName>
    <Applicant>Test Applicant</Applicant>
  </PatentUtilityInfo></items><TotalSearchCount>1</TotalSearchCount></body>
</response>
"""


def make_client(tmp_path, handler, monthly_budget=950, max_retries=3):
    config = KiprisConfig(
        api_key="secret-test-key",
        monthly_budget=monthly_budget,
        max_retries=max_retries,
        state_path=tmp_path / "state",
    )
    return KiprisAPIClient(config, transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_repeated_request_uses_cache_and_does_not_store_key(tmp_path):
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(200, content=SUCCESS_XML)

    client = make_client(tmp_path, handler)
    try:
        first = await client.get_patent_detail("1020200123456")
        second = await client.get_patent_detail("1020200123456")
        stats = client.get_usage_stats()
    finally:
        await client.close()

    assert first == second
    assert len(requests) == 1
    assert stats["local_network_requests"] == 1
    assert stats["active_cache_entries"] == 1
    assert not any(
        b"secret-test-key" in path.read_bytes()
        for path in (tmp_path / "state").rglob("*")
        if path.is_file()
    )


@pytest.mark.asyncio
async def test_monthly_budget_blocks_before_second_network_request(tmp_path):
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(200, content=SUCCESS_XML)

    client = make_client(tmp_path, handler, monthly_budget=1)
    try:
        await client.get_patent_detail("1020200123456")
        with pytest.raises(MonthlyRequestLimitError):
            await client.get_patent_detail("1020200654321")
    finally:
        await client.close()

    assert len(requests) == 1


@pytest.mark.asyncio
async def test_each_timeout_retry_is_counted(tmp_path):
    async def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    client = make_client(tmp_path, handler, monthly_budget=10, max_retries=3)
    try:
        with pytest.raises(httpx.ReadTimeout):
            await client.get_patent_detail("1020200123456")
        stats = client.get_usage_stats()
    finally:
        await client.close()

    assert stats["local_network_requests"] == 3


def test_state_file_permissions_and_layout(tmp_path):
    async def handler(request):
        return httpx.Response(200, content=SUCCESS_XML)

    client = make_client(tmp_path, handler)
    root_mode = client.config.state_path.stat().st_mode & 0o777
    cache_mode = (client.config.state_path / "responses").stat().st_mode & 0o777
    usage_mode = (client.config.state_path / "usage").stat().st_mode & 0o777

    assert root_mode == 0o700
    assert cache_mode == 0o700
    assert usage_mode == 0o700
