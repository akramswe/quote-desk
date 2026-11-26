import asyncio
from pathlib import Path

import pytest

from quote_desk.config import setup
from quote_desk.transport import mcp_transport

pytest.importorskip('mcp')


def test_mcp_roundtrip(tmp_path):
    data = Path(__file__).resolve().parents[1] / 'data'
    store, index = setup(tmp_path / 'quotes.db', 'hash')
    store.init(data)
    index.build(data / 'policies')

    async def run():
        async with mcp_transport(store.path, 'hash', 'mcp-test') as call:
            assert (await call('get_customer', {'customer_id': 'C100'}))['id'] == 'C100'
            draft = await call('create_draft', {'customer_id': 'C100', 'sku': 'BR-100', 'quantity': 3})
            assert draft['subtotal_cents'] == 3750
            assert (await call('get_draft', {}))['status'] == 'pending'
    asyncio.run(run())
