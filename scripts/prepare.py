# SPDX-License-Identifier: Apache-2.0
"""Complete the targets of three OAI schema examples for full-document validation."""
import hashlib
from pathlib import Path

import yaml


def get_by(name, operation_id):
    """Build a GET operation accepting the path parameter supplied by a Link."""
    return {'get': {'operationId': operation_id,
                    'parameters': [{'name': name, 'in': 'path', 'required': True, 'schema': {'type': 'string'}}],
                    'responses': {'200': {'description': 'OK'}}}}


def add_paths(doc, paths):
    """Do not overwrite an operation if the upstream example now supplies it."""
    existing = doc['paths']
    ids = {op.get('operationId') for item in existing.values() for op in item.values() if isinstance(op, dict)}
    if existing.keys() & paths.keys() or any(op['operationId'] in ids for item in paths.values() for op in item.values()):
        raise ValueError('Link target already present')
    existing.update(paths)


def link_targets(doc):
    links = doc['paths']['/users/{id}']['get']['responses']['200']['links']
    ref = '#/paths/~12.0~1repositories~1%7Busername%7D/get'
    if (links['address2']['operationId'] != 'getUserAddressByUUID'
            or links['withBody']['operationId'] != 'queryUserWithBody'
            or links['UserRepositories']['operationRef'] != ref
            or links['UserRepositories2']['operationRef'] != 'https://na2.gigantic-server.com/' + ref):
        raise ValueError('unexpected Link targets')
    add_paths(doc, {
        '/users/by-uuid/{userUuid}/address': get_by('userUuid', 'getUserAddressByUUID'),
        '/2.0/repositories/{username}': get_by('username', 'getUserRepositories'),
        '/users/query': {'post': {'operationId': 'queryUserWithBody',
                                  'requestBody': {'content': {'application/json': {'schema': {'type': 'object'}}}},
                                  'responses': {'200': {'description': 'OK'}}}},
    })
    links['UserRepositories2']['operationRef'] = './targets.yaml' + ref
    return {'paths': {'/2.0/repositories/{username}': get_by('username', 'getOtherRepositories')}}


def thing_target(doc):
    if doc['components']['links']['ThingLink']['operationId'] != 'getThing':
        raise ValueError('unexpected ThingLink target')
    add_paths(doc, {'/things/{thingId}': get_by('thingId', 'getThing')})


def security_target(doc):
    scheme = doc['components']['securitySchemes']['external']
    ref = '#/components/securitySchemes/ExternalSecurityThing'
    if scheme['$ref'] != 'https://example.com/api/openapi.json' + ref:
        raise ValueError('unexpected security scheme target')
    scheme['$ref'] = './targets.yaml' + ref
    return {'components': {'securitySchemes': {'ExternalSecurityThing': {'type': 'http', 'scheme': 'basic'}}}}


EXAMPLES = {
    'link-object-examples': (link_targets, 'Added missing Link targets and supplied the external operation in a local file.'),
    'path_item_servers_parameters': (thing_target, 'Added the missing getThing operation for ThingLink.'),
    'security-scheme-object-examples': (security_target, 'Supplied the external security scheme in a local file because the example URL returns 404.'),
}


def prepare_examples(cases, directory):
    """Give every tool the same input. Keep the original case link and record what changed."""
    for case in cases:
        source = Path(case['path'])
        if (source.stem not in EXAMPLES or case['suite'] != 'oai' or case['expect'] != 'valid'
                or not case['version'].startswith(('3.1.', '3.2.', '3.3.'))):
            continue
        prepare, note = EXAMPLES[source.stem]
        doc = yaml.safe_load(source.read_text())
        try:
            external = prepare(doc)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Review {case['file']} before preparing it: {exc}") from exc
        folder = Path(directory, case['id'])
        folder.mkdir()
        target = folder / source.name
        target.write_text(yaml.safe_dump(doc, sort_keys=False))
        digest = hashlib.sha256(target.read_bytes())
        if external:
            sibling = folder / 'targets.yaml'
            external.update(openapi=doc['openapi'], info=doc['info'])
            sibling.write_text(yaml.safe_dump(external, sort_keys=False))
            digest.update(sibling.read_bytes())
        case.update(path=str(target), note=note, input_sha256=digest.hexdigest())
