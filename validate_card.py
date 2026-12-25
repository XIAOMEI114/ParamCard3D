# -*- coding: utf-8 -*-
"""CLI: validate equipment-card/v1 files AND their detail/<id>.json geometry.

usage: python validate_card.py [--json] [card.json ...]
       (no args -> validate every card in the shared work folder data/cards/*.json;
        falls back to cards/*.json when run inside the AI kit)

For each card:
    cards/<file>.json     -> core.card.validate_card_findings      (errors block everything)
    detail/<card.id>.json -> core.detail_check.validate_detail_findings (errors block, warnings do not)
Exit code 0 only when every card and detail has 0 errors.

Every finding carries a stable rule code (see core/rules.py and AI_CARD_AUTHORING.md):
    text mode:  [ERROR][D-110] detail/X.json: meshes[3].pos ...
    --json:     {"schema":"paramcard-validation/v1","ok":false,"cards":[{"errors":[{"code":...}]}]}
"""
import datetime
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from core.card import load_card, validate_card_findings          # noqa: E402
from core.detail_check import validate_detail_findings          # noqa: E402
from core.rules import counts_by_code, finding, format_finding  # noqa: E402

_WORK = os.path.join(HERE, 'data')
CARDS_DIR = os.path.join(_WORK, 'cards') if os.path.isdir(os.path.join(_WORK, 'cards')) else os.path.join(HERE, 'cards')

SCHEMA = 'paramcard-validation/v1'


def check_one(card_path):
    """-> result dict: {file, path, id, ok, summary, errors:[Finding], warnings:[Finding]}"""
    if not os.path.exists(card_path) and os.path.exists(os.path.join(HERE, card_path)):
        card_path = os.path.join(HERE, card_path)
    name = os.path.basename(card_path)
    res = {'file': name, 'path': os.path.abspath(card_path), 'id': None, 'ok': False,
           'summary': '', 'errors': [], 'warnings': []}
    try:
        card = load_card(card_path)
    except Exception as e:  # noqa: BLE001
        res['errors'] = [finding('C-106', '%s: cannot parse JSON: %s' % (name, e))]
        return res

    errs = validate_card_findings(card, name)
    warns = []
    cid = card.get('id') if isinstance(card, dict) else None
    res['id'] = cid
    detail = None
    if not errs and isinstance(cid, str):
        base = os.path.dirname(os.path.dirname(os.path.abspath(card_path)))
        dp = os.path.join(base, 'detail', cid + '.json')
        if not os.path.exists(dp):
            errs.append(finding('C-105', '%s: detail geometry detail/%s.json not found '
                                '(preview and PDMS export need it)' % (name, cid)))
        else:
            try:
                with open(dp, encoding='utf-8') as f:
                    detail = json.load(f)
            except Exception as e:  # noqa: BLE001
                errs.append(finding('C-107', 'detail/%s.json: cannot parse JSON: %s' % (cid, e)))
            else:
                de, dw = validate_detail_findings(card, detail, 'detail/%s.json' % cid)
                errs += de
                warns += dw
    res['errors'] = errs
    res['warnings'] = warns
    res['ok'] = not errs
    if not errs:
        n_part_fine = sum(1 for x in card['parts'] if x.get('lod') == 'fine')
        n_grp = len(card.get('external_piping_groups', []))
        n_mesh = len(detail.get('meshes', [])) if detail else 0
        res['summary'] = ('[ OK ] %-28s parts %d (fine %d)  nozzles %d  piping_groups %d  '
                          'pdms_lod %-6s  detail meshes %d'
                          % (name, len(card['parts']), n_part_fine, len(card['nozzles']), n_grp,
                             card['lod']['pdms'], n_mesh))
    return res


def report(files):
    results = [check_one(p) for p in files]
    n_ok = sum(1 for r in results if r['ok'])
    n_err = sum(len(r['errors']) for r in results)
    n_warn = sum(len(r['warnings']) for r in results)
    for r in results:
        r['counts'] = counts_by_code(r['errors'] + r['warnings'])
    return {
        'schema': SCHEMA,
        'generated_at': datetime.datetime.now().isoformat(timespec='seconds'),
        'ok': n_ok == len(results) and bool(results),
        'summary': {'cards': len(results), 'valid': n_ok, 'errors': n_err, 'warnings': n_warn},
        'cards': results,
    }


def main(argv):
    as_json = '--json' in argv
    files = [a for a in argv if not a.startswith('--')]
    bad_opts = [a for a in argv if a.startswith('--') and a != '--json']
    if bad_opts:
        sys.stderr.write('unknown option(s): %s\nusage: python validate_card.py [--json] [card.json ...]\n'
                         % ' '.join(bad_opts))
        return 2
    if not files:
        files = sorted(glob.glob(os.path.join(CARDS_DIR, '*.json')))
    if not files:
        if as_json:
            print(json.dumps(report([]), ensure_ascii=False, indent=2))
        else:
            print('no card files found')
        return 2

    rep = report(files)
    if as_json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        for r in rep['cards']:
            if r['ok']:
                print(r['summary'])
            else:
                print('[FAIL] %s' % r['path'])
                for e in r['errors']:
                    print('  ' + format_finding(e))
            for w in r['warnings']:
                print('  ' + format_finding(w))
        print('%d/%d cards valid' % (rep['summary']['valid'], rep['summary']['cards']))
    return 0 if rep['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
