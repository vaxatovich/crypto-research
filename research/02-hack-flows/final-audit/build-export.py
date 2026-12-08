"""Join the pinned source data and audit decisions by snapshot row."""
from collections import Counter
import csv
from pathlib import Path
import sys

root = Path(sys.argv[1])
out = Path(__file__).resolve().parent
audit = root / 'synthesis-dec07'

def read(path):
    with path.open(encoding='utf-8', newline='') as source:
        return list(csv.DictReader(source))

def write(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as target:
        writer = csv.DictWriter(target, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

early = {
    '110': ('pending', 'LuBian: независимая атрибуция механизма открыта'),
    '121': ('exclude', 'Compounder Finance: предполагаемый инсайдерский вывод'),
    '269': ('include', 'dForce: вывод и возвраты'),
    '319': ('include', 'Harvest: подтверждённый вывод'),
    '596': ('include', 'EXMO: рабочее включение по оценке The Block Research $10,5 млн'),
    '736': ('include', 'Eminence: взлом контрактов и проверенный возврат'),
    '799': ('include', 'KuCoin: взлом горячих кошельков'),
    '1226': ('include', 'Pickle: исходное списание подтверждено'),
    '188': ('include', 'Furucombo: сумма по источникам и подтверждённая ветка LINK'),
    '866': ('include', 'xToken: сумма по источникам и подтверждённые переводы'),
    '1256': ('include', 'Popsicle: сумма по источникам и подтверждённые дебеты'),
    '832': ('pending', 'Rari 2021: пограничная оценка 2 600 ETH'),
    '442': ('pending', 'Yearn: отделить потери хранилища и хищение'),
    '371': ('pending', 'PAID: отделить выпуск от вывода активов'),
    '435': ('pending', 'Mirror: атрибуция хронологии Terra'),
    '373': ('include', 'Fei/Rari 2022: расследование и проверенная исходная квитанция'),
    '485': ('pending', 'Drift V1 2022: постмортем сообщает дефицит $5,18 млн'),
    '516': ('include', 'Harmony Horizon: отчёт FBI и ветка Ethereum'),
    '580': ('include', 'Wormhole: списания из резерва Ethereum и внешняя сверка Solana'),
}
rows = []
for year in range(2020, 2027):
    decisions = {r['row']: r for r in read(audit / f'decisions-{year}.csv')}
    scope_file = audit / f'large-hacks-{year}-scope-audit.csv'
    scope = {r['row']:r for r in read(scope_file)} if scope_file.exists() else {}
    for item in read(root / 'catalog-register' / f'{year}.csv'):
        row = item['snapshot_row']
        decision = decisions[row]
        status, reason = early.get(row, ('', '')) if year <= 2022 else ('', '')
        if row in scope:
            status, reason = scope[row]['scope_screen'], scope[row]['reason']
        amount = item['catalog_loss_usd']
        screened = ('missing_catalog_amount' if not amount else
            'catalog_ge_10m' if float(amount) >= 10_000_000 else 'catalog_lt_10m')
        rows.append(dict(year=year, **item, broad_decision=decision['decision'],
            broad_reason=decision['reason'], broad_source=decision['source'],
            loss_status=decision['loss_status'], route_status=decision['scope_status'],
            catalog_threshold_status=screened, strict_review=status or 'not_adjudicated',
            strict_reason=reason, supplemental_source=scope.get(row, {}).get('supplemental_source', '')))
assert len(rows) == 1307
assert len({(r['year'],r['snapshot_row']) for r in rows}) == len(rows)
write(out / 'crypto-hacks-2020-2026.csv', rows)
queue = [r for r in rows if r['catalog_threshold_status'] != 'catalog_lt_10m' or r['strict_review'] != 'not_adjudicated']
write(out / 'crypto-hacks-audit-queue.csv', queue)
write(out / 'crypto-hacks-strict-subset.csv', [r for r in queue if r['strict_review']=='include'])
summary = []
for year in range(2020,2027):
    all_year=[r for r in rows if r['year']==year]
    audited=[r for r in queue if r['year']==year]
    c=Counter(r['strict_review'] for r in audited)
    summary.append(dict(year=year, catalog_rows=len(all_year),
        catalog_ge_10m=sum(r['catalog_threshold_status']=='catalog_ge_10m' for r in all_year),
        catalog_missing_amount=sum(r['catalog_threshold_status']=='missing_catalog_amount' for r in all_year),
        audit_queue=len(audited), **{k:c[k] for k in ('include','pending','exclude','below_threshold','not_adjudicated')}))
write(out / 'crypto-hacks-coverage.csv', summary)
