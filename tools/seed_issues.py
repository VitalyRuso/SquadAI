"""Preview issue candidates, or explicitly publish missing issues using authenticated gh."""
import argparse
import json
from pathlib import Path
import subprocess


def candidates():
    path = Path(__file__).resolve().parents[1] / 'docs/BACKLOG.md'
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('| SQA-'):
            ident, priority, title, acceptance = [part.strip() for part in line.strip('|').split('|')]
            yield f'[{ident}] {title}', f'Priority: {priority}\n\n## Acceptance criteria\n\n{acceptance}\n\nProposed foundation issue; confirm scope before implementation.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, help='Explicit OWNER/REPO target')
    parser.add_argument('--apply', action='store_true', help='Create missing GitHub issues; default is dry run')
    args = parser.parse_args()
    items = list(candidates())
    if not args.apply:
        print(f'Dry run for {args.repo}: {len(items)} candidates')
        for title, _ in items:
            print(title)
        return
    existing = json.loads(subprocess.check_output(['gh', 'issue', 'list', '--repo', args.repo, '--state', 'all', '--limit', '1000', '--json', 'title'], text=True, encoding='utf-8'))
    titles = {item['title'] for item in existing}
    for title, body in items:
        if title not in titles:
            subprocess.run(['gh', 'issue', 'create', '--repo', args.repo, '--title', title, '--body', body], check=True)
        else:
            print(f'Skipped existing: {title}')


if __name__ == '__main__':
    main()
