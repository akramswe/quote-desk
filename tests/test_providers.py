from quote_desk.providers import Claude, Ollama
from quote_desk.tools import TOOLS


def test_claude_tool_roundtrip(monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-key')
    monkeypatch.setenv('CLAUDE_MODEL', 'test-model')
    def post(url, payload, headers):
        assert payload['tools'] == TOOLS
        return {'content': [{'type': 'tool_use', 'id': 't1', 'name': 'get_product',
                             'input': {'sku': 'BR-100'}}], 'stop_reason': 'tool_use',
                'usage': {'input_tokens': 10, 'output_tokens': 5}}
    monkeypatch.setattr('quote_desk.providers.post_json', post)
    model = Claude()
    model.start('system', 'request')
    turn = model.next(TOOLS)
    model.feed([(turn.calls[0], {'sku': 'BR-100'})])
    assert model.messages[-1]['content'][0]['tool_use_id'] == 't1'
    assert turn.input_tokens == 10


def test_ollama_tool_roundtrip(monkeypatch):
    def post(url, payload):
        assert payload['tools'][0]['type'] == 'function'
        return {'message': {'role': 'assistant', 'content': '', 'tool_calls': [
            {'function': {'name': 'get_customer', 'arguments': {'customer_id': 'C100'}}}]},
            'prompt_eval_count': 15, 'eval_count': 2}
    monkeypatch.setattr('quote_desk.providers.post_json', post)
    model = Ollama()
    model.start('system', 'request')
    turn = model.next(TOOLS)
    model.feed([(turn.calls[0], {'id': 'C100'})])
    assert model.messages[-1]['tool_name'] == 'get_customer'
    assert turn.output_tokens == 2
