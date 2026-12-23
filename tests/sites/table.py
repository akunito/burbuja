"""results-*.json of the last run -> results.json and the table (site, type, Zen, Brave, note). Runs without a browser."""
import glob, json

OUT = '/app/.output/sites'


def main():
    rows, all_ = {}, []
    for p in sorted(glob.glob(f'{OUT}/results-*.json')):
        with open(p, encoding='utf-8') as f:
            all_ += json.load(f)
    for r in all_:
        row = rows.setdefault(r['site'], {'type': r['type']})
        row[r['browser']] = r['result']
        row.setdefault('notes', []).extend(f"{r['browser']}: {x}" for x in r['problems'] + r['note'] + r['skipped'])
        if r['result'] == 'PASS' and r['skipped']:
            row['notes'].append(f"{r['browser']} used {r['url']}")
    with open(f'{OUT}/results.json', 'w', encoding='utf-8') as f:
        json.dump(all_, f, ensure_ascii=False, indent=1)
    out = ['| site | type | Zen | Brave | note |', '| --- | --- | --- | --- | --- |']
    for name, r in rows.items():
        out.append(f"| {name} | {r['type']} | {r.get('zen', '-')} | {r.get('brave', '-')} | {'; '.join(dict.fromkeys(r['notes'])).replace('|', '/')} |")
    text = '\n'.join(out) + '\n'
    with open(f'{OUT}/results.md', 'w', encoding='utf-8') as f:
        f.write(text)
    print(text)


main()
