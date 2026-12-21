# SPDX-License-Identifier: Apache-2.0
"""Regression tests for case preparation and errors-only conformance scoring."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from prepare import prepare_examples
from run import load_cases, previous_run


class ExampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {c['id']: c for c in load_cases()}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_default_outside_enum(self):
        for version, expected in [('3.0.4', 'valid'), ('3.1.1', 'invalid'), ('3.2.0', 'invalid')]:
            case = self.cases[f'ae-{version}-{expected}-server-variable-default-not-in-enum']
            self.assertEqual(expected, case['expect'])
            env = yaml.safe_load(Path(case['path']).read_text())['servers'][0]['variables']['env']
            self.assertNotIn(env['default'], env['enum'])

    def test_only_incomplete_pass_examples_change(self):
        cases = {key: dict(c) for key, c in self.cases.items()}
        prepare_examples(cases.values(), self.tmp)
        changed = {k for k in cases if self.cases[k] != cases[k]}
        self.assertEqual(changed, {f'oai-{line}-pass-{name}' for line in ('3.1', '3.2', '3.3')
                                   for name in ('link-object-examples', 'path_item_servers_parameters',
                                                'security-scheme-object-examples')})
        for key in changed:
            case = cases[key]
            self.assertTrue(case['note'])
            target = Path(case['path'])
            self.assertEqual(self.cases[key]['file'], case['file'])
            doc = yaml.safe_load(target.read_text())
            if key.endswith('path_item_servers_parameters'):
                self.assertEqual('getThing', doc['paths']['/things/{thingId}']['get']['operationId'])
                continue
            sibling = yaml.safe_load((target.parent / 'targets.yaml').read_text())
            self.assertEqual(doc['openapi'], sibling['openapi'])
            if key.endswith('security-scheme-object-examples'):
                ref = doc['components']['securitySchemes']['external']['$ref']
                self.assertEqual('./targets.yaml#/components/securitySchemes/ExternalSecurityThing', ref)
                self.assertIn('ExternalSecurityThing', sibling['components']['securitySchemes'])
            else:
                links = doc['paths']['/users/{id}']['get']['responses']['200']['links']
                self.assertEqual('./targets.yaml' + links['UserRepositories']['operationRef'],
                                 links['UserRepositories2']['operationRef'])
                for resource in (doc, sibling):
                    self.assertIn('get', resource['paths']['/2.0/repositories/{username}'])
                self.assertEqual(links['address2']['operationId'], doc['paths']['/users/by-uuid/{userUuid}/address']['get']['operationId'])
                self.assertEqual(links['withBody']['operationId'], doc['paths']['/users/query']['post']['operationId'])

    def test_upstream_change_stops_preparation(self):
        for name in ('link-object-examples', 'path_item_servers_parameters', 'security-scheme-object-examples'):
            case = dict(self.cases['oai-3.2-pass-' + name])
            source = self.tmp / (name + '.yaml')
            original = yaml.safe_load(Path(case['path']).read_text())
            if name == 'security-scheme-object-examples':
                original['components']['securitySchemes']['external']['$ref'] = './new.yaml'
            else:
                original['paths']['/new'] = {'get': {'operationId': 'getThing' if name.startswith('path') else 'queryUserWithBody'}}
            source.write_text(yaml.safe_dump(original))
            case['path'] = str(source)
            with self.assertRaisesRegex(ValueError, 'Review ' + case['file']):
                prepare_examples([case], self.tmp)

    def test_partial_run_detects_same_name_edit(self):
        fixture = self.tmp / 'cases/oai/3.2/fail/example.yaml'
        fixture.parent.mkdir(parents=True)
        fixture.write_text('openapi: 3.2.0\ninfo: {}\n')
        old = self.tmp / 'run.json'
        with patch('run.SUITE', str(self.tmp)):
            old.write_text(json.dumps({'cases': load_cases(), 'tools': {'a': {}, 'b': {}}}))
            fixture.write_text('openapi: 3.2.0\ninfo: {title: T, version: "1"}\n')
            with self.assertRaisesRegex(SystemExit, 'Case definitions changed'):
                previous_run(old, {'a'}, load_cases())

    def test_partial_run_requires_matching_inputs(self):
        path = self.tmp / 'old.json'
        cases = [{'id': 'example', 'input_sha256': 'before'}]
        old = {'cases': cases, 'tools': {'a': {}, 'b': {}}}
        path.write_text(json.dumps(old))
        self.assertEqual(old, previous_run(path, {'a'}, cases))
        changed = [{'id': 'example', 'input_sha256': 'after'}]
        with self.assertRaisesRegex(SystemExit, 'Case definitions changed'):
            previous_run(path, {'a'}, changed)
        self.assertIsNone(previous_run(path, {'a', 'b'}, changed))
        self.assertIsNone(previous_run(path, None, changed))
