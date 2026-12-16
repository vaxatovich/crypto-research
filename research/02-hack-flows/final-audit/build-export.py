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
# Decisions reconciled against the incident dossiers.
reconciled = {
    (2021, '86'): ("Uranium Finance: Дебеты пулов BNB Smart Chain и внешняя оценка около $50 млн", "../synthesis-dec07/large-hacks-2021-followup.md"),
    (2021, '94'): ("MonoX: Исходные списания Ethereum и Polygon, внешняя оценка около $31 млн", "../synthesis-dec07/large-hacks-2021-followup.md"),
    (2021, '370'): ("BadgerDAO: Компрометация интерфейса и ущерб около $120 млн, сверена ветка byvWBTC", "../synthesis-dec07/large-hacks-study.md"),
    (2021, '730'): ("Spartan: Дебеты BNB Smart Chain, исходные поступления WBNB и внешняя оценка выше порога", "../synthesis-dec07/large-hacks-2021-followup.md"),
    (2021, '1018'): ("Poly Network: Межсетевое хищение выше порога, проверена ветка депозита Curve", "../synthesis-dec07/large-hacks-study.md"),
    (2021, '1066'): ("CREAM октябрь: Хищение около $130 млн, проверено внесение в Curve", "../synthesis-dec07/large-hacks-study.md"),
    (2021, '1224'): ("BitMart: Компрометация горячих кошельков, проверены фрагменты Ethereum", "../synthesis-dec07/large-hacks-2021-swaps.md"),
    (2022, '306'): ("Beanstalk: Раскрытие проекта оценивает реально похищенные активы кроме BEAN примерно в $77 млн", "../synthesis-dec07/large-hacks-2022-followup.md"),
    (2022, '902'): ("Wintermute сентябрь: Подтверждены списания из контракта и дальнейшее внесение средств в Curve", "../synthesis-dec07/large-hacks-2022-followup.md"),
    (2022, '1059'): ("Ronin: Исходные списания ETH и USDC, сверена ветка 25,5 млн USDC", "../synthesis-dec07/2022-review.md"),
    (2022, '1274'): ("Nomad: Проверены списания из Ethereum-хранилища и разделены обмены внутри списания и дальнейшее движение", "../synthesis-dec07/2022-review.md"),
}
adjudications = {
    (int(r['year']), r['row']): (r['status'], r['reason'])
    for r in read(out / 'decisions-2021-2022.csv')
}
followup = {
    (int(r['year']), r['row']): r
    for r in read(out / 'scope-followup-2021-2022.csv')
}
assert not adjudications.keys() & reconciled.keys()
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
        supplemental = scope.get(row, {}).get('supplemental_source', '')
        if (year, row) in reconciled:
            reason, supplemental = reconciled[year, row]
            status = 'include'
        if (year, row) in adjudications:
            assert not status, (year, row, status)
            status, reason = adjudications[year, row]
        if (year, row) in followup:
            assert status == 'pending', (year, row, status)
            update = followup[year, row]
            status, reason, supplemental = update['status'], update['reason'], update['source']
        amount = item['catalog_loss_usd']
        screened = ('missing_catalog_amount' if not amount else
            'catalog_ge_10m' if float(amount) >= 10_000_000 else 'catalog_lt_10m')
        rows.append(dict(year=year, **item, broad_decision=decision['decision'],
            broad_reason=decision['reason'], broad_source=decision['source'],
            loss_status=decision['loss_status'], route_status=decision['scope_status'],
            catalog_threshold_status=screened, strict_review=status or 'not_adjudicated',
            strict_reason=reason, supplemental_source=supplemental))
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
