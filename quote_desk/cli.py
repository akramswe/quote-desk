import argparse
import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

from .agent import run_agent
from .config import default_db, setup
from .providers import provider
from .tools import BusinessTools
from .transport import local_transport, mcp_transport


def show(value):
    print(json.dumps(value, indent=2, ensure_ascii=False))


async def process(args, store, index, inquiry):
    run_id = uuid4().hex
    model = provider(args.provider)
    transport = args.transport or ('local' if args.provider == 'demo' else 'mcp')
    connection = (local_transport(BusinessTools(store, index, run_id)) if transport == 'local'
                  else mcp_transport(store.path, args.embedding, run_id))
    async with connection as call:
        return await run_agent(model, args.provider, inquiry, store, run_id, call)


def parser():
    root = argparse.ArgumentParser(description='Quotation desk')
    root.add_argument('--db', default=default_db())
    root.add_argument('--embedding', choices=['hash', 'ollama'], default=os.getenv('QUOTE_EMBEDDING', 'hash'))
    commands = root.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('--data', type=Path, default=Path('data'))
    run = commands.add_parser('run')
    run.add_argument('file', type=Path)
    evaluate = commands.add_parser('eval')
    evaluate.add_argument('--cases', type=Path, default=Path('examples/eval.json'))
    for command in (run, evaluate):
        command.add_argument('--provider', choices=['demo', 'claude', 'ollama'], default='demo')
        command.add_argument('--transport', choices=['local', 'mcp'])
    commands.add_parser('quotes')
    commands.add_parser('metrics')
    for action in ('approve', 'reject'):
        command = commands.add_parser(action)
        command.add_argument('quote_id')
        command.add_argument('--reviewer', required=True)
    return root


async def evaluate(args, store, index):
    cases = json.loads(args.cases.read_text())
    results = []
    for case in cases:
        result = await process(args, store, index, case['inquiry'])
        draft = result['draft']
        expected = case['expected']
        passed = (result['status'] == 'manual_review' and draft is None if expected is None else
                  result['status'] == 'draft_pending' and draft is not None and
                  all(draft.get(key) == value for key, value in expected.items()))
        hits = index.search(case['query'])
        retrieval_ok = any(hit['source'] == case['source'] for hit in hits)
        results.append({'case': case['name'], 'passed': passed, 'retrieval_hit_at_2': retrieval_ok,
                        'elapsed_ms': result['elapsed_ms'], 'status': result['status'],
                        'input_tokens': result['input_tokens'], 'output_tokens': result['output_tokens'],
                        'estimated_cost_usd': result['estimated_cost_usd']})
    show({'provider': args.provider, 'embedding': index.embedder.name, 'cases': results,
          'passed': sum(row['passed'] for row in results), 'total': len(results),
          'retrieval_hits_at_2': sum(row['retrieval_hit_at_2'] for row in results)})
    return 0 if all(row['passed'] and row['retrieval_hit_at_2'] for row in results) else 1


def main():
    args = parser().parse_args()
    store, index = setup(args.db, args.embedding)
    try:
        if args.command == 'init':
            store.init(args.data)
            show({'db': str(store.path), 'indexed_chunks': index.build(args.data / 'policies'),
                  'embedding': index.embedder.name})
        elif args.command == 'run':
            result = asyncio.run(process(args, store, index, args.file.read_text()))
            show(result)
            return int(result['status'] in {'failed', 'limit_reached'})
        elif args.command == 'eval':
            return asyncio.run(evaluate(args, store, index))
        elif args.command == 'quotes':
            show(store.quotes())
        elif args.command == 'metrics':
            show(store.metrics())
        else:
            decision = 'approved' if args.command == 'approve' else 'rejected'
            show(store.review(args.quote_id, decision, args.reviewer))
    except (OSError, ValueError, KeyError, ImportError) as exc:
        raise SystemExit(f'Command failed ({type(exc).__name__}); check configuration and input.') from None
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
