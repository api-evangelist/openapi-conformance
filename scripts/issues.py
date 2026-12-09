#!/usr/bin/env python3
"""Load issues.yml, check it against a run, and attach it.

  python3 scripts/issues.py            # check + write `issues` into docs/data/latest.json (no re-run needed)
  python3 scripts/issues.py --check    # check only; exits non-zero on an unknown tool or case id

run.py calls load() so every dated result records the upstream issues known on that day.
"""
import json, os, sys
import yaml

SUITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def load():
    p = os.path.join(SUITE, 'issues.yml')
    if not os.path.exists(p):
        return []
    out = []
    for i in (yaml.safe_load(open(p)) or {}).get('issues') or []:
        out.append({k: (str(v) if k in ('filed', 'checked') else v) for k, v in i.items()})
    return out


def check(issues, doc):
    tools, cases = set(doc['tools']), {c['id'] for c in doc['cases']}
    bad = [f"{i['url']}: unknown tool {i['tool']}" for i in issues if i['tool'] not in tools]
    bad += [f"{i['url']}: unknown case {c}" for i in issues for c in i.get('cases', []) if c not in cases]
    return bad


def main():
    latest = os.path.join(SUITE, 'docs', 'data', 'latest.json')
    doc = json.load(open(latest))
    issues = load()
    bad = check(issues, doc)
    for b in bad:
        print('ERROR', b)
    if bad:
        sys.exit(1)
    print(f'{len(issues)} issues, {sum(len(i.get("cases", [])) for i in issues)} case links, all ids found in the {doc["date"]} run')
    if '--check' not in sys.argv:
        doc['issues'] = issues
        json.dump(doc, open(latest, 'w'), indent=1)
        print('wrote issues into docs/data/latest.json')


if __name__ == '__main__':
    main()
