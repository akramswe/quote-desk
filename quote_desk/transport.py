import json
import os
import sys
from contextlib import asynccontextmanager

from .tools import SCHEMAS, validate


@asynccontextmanager
async def local_transport(service):
    async def call(name, args):
        return service.call(name, args)
    yield call


@asynccontextmanager
async def mcp_transport(db, embedding, run_id):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {**os.environ, 'QUOTE_DB': str(db), 'QUOTE_EMBEDDING': embedding, 'QUOTE_RUN_ID': run_id}
    # The MCP server does not need hosted model credentials.
    env.pop('ANTHROPIC_API_KEY', None)
    params = StdioServerParameters(command=sys.executable, args=['-m', 'quote_desk.mcp_server'], env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            discovered = await session.list_tools()
            if not set(SCHEMAS).issubset({tool.name for tool in discovered.tools}):
                raise RuntimeError('MCP tool set is incomplete')

            async def call(name, args):
                validate(name, args)
                result = await session.call_tool(name, arguments=args)
                if result.isError:
                    raise ValueError('MCP tool rejected the request')
                text = next((block.text for block in result.content if block.type == 'text'), None)
                if text is None:
                    raise RuntimeError('MCP returned no text result')
                return json.loads(text)
            yield call
