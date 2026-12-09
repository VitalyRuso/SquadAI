"""Check JSON contract and local interface catalog parity without dependencies."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
contract = json.loads((root / 'contracts/job-event.schema.json').read_text(encoding='utf-8'))
assert set(contract['required']) <= set(contract['properties'])
for lang in ('es', 'ru'):
    en = json.loads((root / 'demo/locales/en.json').read_text(encoding='utf-8'))
    other = json.loads((root / f'demo/locales/{lang}.json').read_text(encoding='utf-8'))
    assert en.keys() == other.keys(), f'Locale key mismatch: {lang}'
    assert all(isinstance(v, str) and v.strip() for v in other.values()), f'Empty string: {lang}'
print('Contract structure and locale key parity passed.')
