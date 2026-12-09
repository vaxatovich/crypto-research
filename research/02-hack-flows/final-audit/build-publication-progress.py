"""Measure progress against the four publication criteria."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))

def key(row, field="row"):
    return int(row["year"]), row[field]

cohort = {key(row, "snapshot_row") for row in read("crypto-hacks-strict-subset.csv")}
timing = {key(row) for row in read("first-movement-ledger.csv") if row["timing_status"] != "unknown"}
exact = {key(row) for row in read("first-movement-ledger.csv") if row["exact_first_incident_wide"] == "1"}
routes = {
    key(row)
    for name in ("early-evidence.csv", "additional-route-evidence.csv")
    for row in read(name)
    if row["time_basis"] != "within_withdrawal_transaction"
}
routes.update(key(row) for row in read("verified-token-branches.csv"))
assert timing | exact | routes <= cohort

headers = ["Год", "Включено", "Кандидаты с открытым решением", "Есть наблюдение о маршруте или времени", "Без такого наблюдения", "Точное первое движение"]
rows = []
for row in read("crypto-hacks-coverage.csv"):
    y = int(row["year"])
    included = {case for case in cohort if case[0] == y}
    assert len(included) == int(row["include"])
    observed = included & (routes | timing)
    open_scope = int(row["pending"]) + int(row["not_adjudicated"])
    rows.append([y, len(included), open_scope, len(observed), len(included - observed), len(exact & included)])
totals = ["Всего"] + [sum(row[i] for row in rows) for i in range(1, len(headers))]
def table_row(values):
    return "| " + " | ".join(map(str, values)) + " |"

lines = [
    "# Готовность исследования к публикации", "",
    "1. **Выборка.** Открытые решения показаны по годам. Включения отражают рабочую выборку.",
    "2. **Маршруты.** Наблюдение означает запись о маршруте или времени с источником. Оно может покрывать отдельный адрес или ветку. Колонка точного первого движения относится к инциденту целиком.",
    "3. **Годовые доли.** Доступны документированные минимумы по кейсам в annual-route-evidence.csv и оценки объёма отдельных веток в verified-route-partitions.csv. Годовое покрытие объёмов и окна в 72 часа требуют сверки.",
    "4. **Публикация.** Семь итоговых схем открыты.", "",
    table_row(headers), table_row(["---"] * len(headers)),
    *(table_row(row) for row in rows), table_row(totals), "",
    "Открытые решения равны сумме pending и not_adjudicated в рабочей очереди. Наблюдения объединены по ключу года и строки, поэтому один кейс учитывается один раз. Нулевое число точных первых движений отражает текущую разметку. Полный 72-часовой маршрут и закрытие случая с пробелами требуют отдельного решения по кейсу.",
]
(ROOT / "publication-progress.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(table_row(totals))
