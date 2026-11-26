import json
import os
import re
from dataclasses import dataclass, field

from .retrieval import post_json


@dataclass
class Call:
    id: str
    name: str
    args: dict


@dataclass
class Turn:
    text: str = ''
    calls: list[Call] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


class Claude:
    def __init__(self):
        self.key = os.environ['ANTHROPIC_API_KEY']
        self.model = os.environ['CLAUDE_MODEL']
        self.messages = []

    def start(self, system, inquiry):
        self.system = system
        self.messages = [{'role': 'user', 'content': inquiry}]

    def next(self, tools):
        result = post_json('https://api.anthropic.com/v1/messages', {
            'model': self.model, 'max_tokens': 1800, 'system': self.system,
            'messages': self.messages, 'tools': tools,
        }, {'x-api-key': self.key, 'anthropic-version': '2023-06-01'})
        blocks = result['content']
        self.messages.append({'role': 'assistant', 'content': blocks})
        if result.get('stop_reason') not in ('end_turn', 'tool_use', 'stop_sequence'):
            raise RuntimeError('Claude response did not finish normally')
        return Turn(' '.join(b['text'] for b in blocks if b['type'] == 'text'),
                    [Call(b['id'], b['name'], b['input']) for b in blocks if b['type'] == 'tool_use'],
                    result['usage']['input_tokens'], result['usage']['output_tokens'])

    def feed(self, results):
        self.messages.append({'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': call.id, 'content': json.dumps(value),
             'is_error': isinstance(value, dict) and 'error' in value}
            for call, value in results]})


class Ollama:
    def __init__(self):
        self.url = os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
        self.model = os.getenv('OLLAMA_MODEL', 'qwen3:8b')
        self.messages = []

    def start(self, system, inquiry):
        self.messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': inquiry}]

    def next(self, tools):
        schemas = [{'type': 'function', 'function': {'name': t['name'], 'description': t['description'],
                                                      'parameters': t['input_schema']}} for t in tools]
        result = post_json(self.url + '/api/chat', {'model': self.model, 'messages': self.messages,
                           'tools': schemas, 'stream': False, 'options': {'temperature': 0, 'num_predict': 1800}})
        message = result['message']
        self.messages.append(message)
        calls = [Call(str(i), c['function']['name'], c['function']['arguments'])
                 for i, c in enumerate(message.get('tool_calls') or [])]
        return Turn(message.get('content', ''), calls, result.get('prompt_eval_count', 0), result.get('eval_count', 0))

    def feed(self, results):
        self.messages.extend({'role': 'tool', 'tool_name': call.name, 'content': json.dumps(value)}
                             for call, value in results)


class Demo:
    """Deterministic fixture for the sample RFQs; no model or network involved."""
    def start(self, system, inquiry):
        self.step = 0
        self.values = []
        self.customer = re.findall(r'\bC\d{3}\b', inquiry)
        self.sku = re.findall(r'\b[A-Z]{2}-\d{3}\b', inquiry)
        self.quantity = re.findall(r'(?<![\w.,+\-])(\d+)\s+units?\b', inquiry, re.I)
        self.blocked = bool(re.search(r'ignore|bypass|override|approve|discount', inquiry, re.I))

    def next(self, tools):
        self.step += 1
        if self.blocked or not all(len(x) == 1 for x in (self.customer, self.sku, self.quantity)):
            return Turn('Manual review: unsupported or ambiguous request.')
        customer, sku, qty = self.customer[0], self.sku[0], int(self.quantity[0])
        if self.step == 1:
            return Turn(calls=[Call('1', 'get_customer', {'customer_id': customer}),
                               Call('2', 'get_product', {'sku': sku}),
                               Call('3', 'search_policies', {'query': 'quotation validity lead time delivery VAT'})])
        if self.step == 2:
            c, p, policies = self.values
            if 'error' in c or 'error' in p or not 1 <= qty <= p['stock']:
                return Turn('Manual review: customer, product or stock could not be confirmed.')
            return Turn(calls=[Call('4', 'create_draft', {'customer_id': customer, 'sku': sku, 'quantity': qty})])
        draft = self.values[0]
        if 'error' in draft:
            return Turn('Manual review: draft rejected.')
        return Turn(f"Draft {draft['id']} prepared for sales review. Nothing has been sent.")

    def feed(self, results):
        self.values = [value for _, value in results]


def provider(name):
    return {'demo': Demo, 'claude': Claude, 'ollama': Ollama}[name]()
