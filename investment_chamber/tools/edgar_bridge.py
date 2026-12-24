"""Run in the separately installed sec-edgar-mcp environment, via stdio only."""

import asyncio
import json
import os
import sys


async def lookup(query, form):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    keep = {
        "NO_PROXY",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "REQUESTS_CA_BUNDLE",
        "SSL_CERT_FILE",
        "SEC_EDGAR_USER_AGENT",
    }
    config = StdioServerParameters(
        command=sys.executable,
        args=["-m", "sec_edgar_mcp.server"],
        env={k: v for k, v in os.environ.items() if k.upper() in keep},
    )
    async with stdio_client(config) as (rd, wr), ClientSession(rd, wr) as client:
        await client.initialize()
        name, args = (
            ("get_recent_filings", {"identifier": query, "form_type": form, "limit": 24})
            if form
            else ("search_companies", {"query": query, "limit": 8})
        )
        reply = await client.call_tool(name, args)
        return json.loads(reply.content[0].text)


if __name__ == "__main__":
    print(json.dumps(asyncio.run(asyncio.wait_for(lookup(sys.argv[1], sys.argv[2]), 55))))
