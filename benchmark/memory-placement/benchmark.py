#!/usr/bin/env python3
"""Create bounded memory-load Jobs and register functions using repository templates."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
LABEL = 'benchmark=memory-placement'


def kubectl(*args, data=None):
    return subprocess.run(['kubectl', *args], input=data, text=True, check=True, capture_output=True).stdout


def apply(obj):
    print(kubectl('create', '-f', '-', data=json.dumps(obj)).strip())


def job_name(node):
    return 'memory-benchmark-' + node.lower().replace('.', '-')


def start(args):
    if args.target <= 0 or args.max_alloc <= 0 or args.deadline <= 0:
        raise ValueError('target, max-alloc and deadline must be positive')
    if args.max_alloc > 6200:
        raise ValueError('max-alloc must be <= 6200 MiB for the 6500Mi container limit')
    if len(set(args.nodes)) != len(args.nodes):
        raise ValueError('node names must be unique')
    script = (HERE / 'memory_load.py').read_text()
    for node in args.nodes:
        job = {'apiVersion': 'batch/v1', 'kind': 'Job', 'metadata': {'name': job_name(node), 'namespace': args.namespace, 'labels': {'benchmark': 'memory-placement'}}, 'spec': {'backoffLimit': 0, 'activeDeadlineSeconds': args.deadline, 'template': {'metadata': {'labels': {'benchmark': 'memory-placement'}}, 'spec': {'nodeName': node, 'restartPolicy': 'Never', 'containers': [{'name': 'load', 'image': 'python:3.12-slim', 'command': ['python', '-u', '-c', script], 'env': [{'name': 'TARGET_GIB', 'value': str(args.target)}, {'name': 'MAX_ALLOC_MIB', 'value': str(args.max_alloc)}], 'resources': {'requests': {'cpu': '10m', 'memory': '32Mi'}, 'limits': {'cpu': '200m', 'memory': '6500Mi'}}, 'volumeMounts': [{'name': 'host-proc', 'mountPath': '/host/proc', 'readOnly': True}]}], 'volumes': [{'name': 'host-proc', 'hostPath': {'path': '/proc', 'type': 'Directory'}}]}}}}
        apply(job)


def register(args):
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit('PyYAML is required: python3 -m pip install PyYAML') from exc
    if not hasattr(yaml, 'safe_load_all'):
        raise SystemExit('PyYAML is required: python3 -m pip install PyYAML')
    docs = list(yaml.safe_load_all((ROOT / 'yaml/function-register.yaml').read_text()))
    matches = [d for d in docs if d and d.get('metadata', {}).get('name', '').startswith('function-register-' + args.template + '-')]
    if len(matches) != 1:
        raise ValueError(f'expected one registration template for {args.template}, found {len(matches)}')
    template = matches[0]
    env = template['spec']['template']['spec']['containers'][0]['env']
    original_name = next(e['value'] for e in env if e['name'] == 'FUNCTION_NAME')
    if not args.function_name:
        raise ValueError('--function-name is required; use a dedicated experimental function name')
    print(f'template function={original_name}, experimental function={args.function_name}', flush=True)
    for operation in ('DELETE', 'CREATE') if args.delete_first else ('CREATE',):
        job = copy.deepcopy(template)
        job['metadata'] = {'name': f'memory-bench-{operation.lower()}-{time.time_ns()}', 'namespace': args.namespace, 'labels': {'benchmark': 'memory-placement-register'}}
        spec = job['spec']['template']['spec']
        if args.node:
            spec['nodeName'] = args.node
        container = spec['containers'][0]
        for e in container['env']:
            if e['name'] == 'FUNCTION_NAME':
                e['value'] = args.function_name
            elif e['name'] == 'FUNCTION_PREFERENCE_MEMORY':
                e['value'] = args.memory
        container['env'] = [e for e in container['env'] if e['name'] != 'FUNCTION_OPERATION']
        container['env'].append({'name': 'FUNCTION_OPERATION', 'value': operation})
        apply(job)
        name = job['metadata']['name']
        try:
            kubectl('-n', args.namespace, 'wait', '--for=condition=complete', 'job/' + name, '--timeout=190s')
        except subprocess.CalledProcessError:
            print(kubectl('-n', args.namespace, 'logs', 'job/' + name), flush=True)
            raise
        print(kubectl('-n', args.namespace, 'logs', 'job/' + name), flush=True)
        if operation == 'DELETE':
            time.sleep(6)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--namespace', default='ndn')
    sub = p.add_subparsers(dest='command', required=True)
    q = sub.add_parser('start')
    q.add_argument('--nodes', nargs='+', required=True)
    q.add_argument('--target', type=float, required=True, help='host available memory target in GiB')
    q.add_argument('--max-alloc', type=int, default=6000, help='maximum held memory in MiB')
    q.add_argument('--deadline', type=int, default=900, help='Job deadline in seconds')
    q = sub.add_parser('stop')
    q = sub.add_parser('register')
    q.add_argument('--template', default='rename-to-kanji')
    q.add_argument('--function-name', required=True)
    q.add_argument('--memory', choices=['low', 'high'], required=True)
    q.add_argument('--node', help='node for the registration Job')
    q.add_argument('--delete-first', action='store_true')
    args = p.parse_args()
    if args.command == 'start':
        start(args)
    elif args.command == 'stop':
        print(kubectl('-n', args.namespace, 'delete', 'jobs', '-l', LABEL, '--ignore-not-found').strip())
    else:
        register(args)


if __name__ == '__main__':
    main()
