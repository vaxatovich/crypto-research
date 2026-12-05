# Итог первичной сверки 55 строк DefiLlama без суммы

5 декабря 2026 года. Первичная сверка завершена по **55 из 55** строк. Список индексов совпал со [снимком](checkpoints/2026-12-05-registry-crosswalk.json) без повторов. Проверка фиксирует лучшее доступное свидетельство и открытые вопросы по каждой строке. Строки без достаточных первичных данных остаются в реестре со статусом неопределённости.

| Наблюдение | Что можно использовать | Открытый вопрос |
| --- | --- | --- |
| Квитанции подтверждают движение конкретных активов | BNBX: поступление WBNB отправителю. Hifi: вывод WETH, выпуск HIFI и отдельная выплата DAO в ETH. VTSwapHook: поступления ATH и vATH. [BNBX](2026-12-05-missing-loss-review-3.md) · [Hifi](2026-12-05-missing-loss-review-5.md) · [VTSwapHook](2026-12-05-missing-loss-review-6.md) | Полная сумма ущерба в USD, дальнейшие переводы и возвраты. |
| Появились оценки с конкретным охватом | Full Sail: около $91 тыс. из трёх хранилищ по отчёту команды. Dominion: около $238 тыс., оставшихся у инициатора по оценке Bitquery. b14g: около 97,05 млн CORE выведено и 68,15 млн CORE восстановлено на уровне сети по опубликованным сообщениям. [Full Sail](2026-12-05-missing-loss-review-5.md) · [Dominion и b14g](2026-12-05-missing-loss-review-6.md) | Независимая сверка сумм, фактические выплаты и полные потери. |
| Некоторые строки описывают события без установленной кражи средств | 88mph: защитное перемещение. Pirate Chain: выпуск токенов в отброшенной ветке. Swell: нарушение расчёта курсов, по сообщению команды без вывода базового ETH. [88mph](2026-12-05-missing-loss-review.md) · [Pirate Chain и Swell](2026-12-05-missing-loss-review-5.md) | Для включения в знаменатель похищенных средств нужна подтверждённая связь с фактическим ущербом и маршрутом. |
| Некоторые оценки расходятся или относятся к разным событиям | Rico и Rugged Art: оценки с разным либо непрозрачным охватом. BV-7X: сентябрьский и октябрьский выводы разведены. Tectonic: ноябрьская запись без подтверждения отделена от февральской. [Tectonic](2026-12-05-missing-loss-review-4.md) · [Rico, Rugged Art и BV-7X](2026-12-05-missing-loss-review-6.md) | Хеши, список пострадавших активов и воспроизводимая оценка. |

Суммы из снимка сохранены. Оценки из внешних источников и наблюдения RPC записаны в соответствующих партиях вместе с их охватом. Для годовых долей требуется проверить полноту каталога, критерии включения, суммы в сопоставимых единицах, дубли и охват трассировки маршрутов. **Годовые доли за 2020–2026 не пересчитаны.**

## Реестр сверенных строк

Отчёт каждой партии содержит источники и открытые вопросы для перечисленных в нём строк.

| Индекс | Дата снимка, UTC | Название в снимке | Отчёт |
| ---: | --- | --- | --- |
| 1 | 2022-01-02 | DefiChain | [Сверка](2026-12-05-missing-loss-review-2.md) |
| 6 | 2022-09-02 | Bad Guys by RPF | [Сверка](2026-12-05-missing-loss-review-2.md) |
| 36 | 2026-03-24 | UdonFi Lending | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 39 | 2026-11-03 | DeFiChain | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 59 | 2020-11-08 | Grin | [Сверка](2026-12-05-missing-loss-review.md) |
| 79 | 2026-10-16 | Pirate Chain | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 126 | 2026-11-08 | LNbits | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 131 | 2023-07-25 | MetaLabz | [Сверка](2026-12-05-missing-loss-review-2.md) |
| 255 | 2026-03-18 | Neutrl | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 304 | 2025-04-01 | Zapper | [Сверка](2026-12-05-missing-loss-review-2.md) |
| 318 | 2024-03-07 | GHT | [Сверка](2026-12-05-missing-loss-review-3.md) |
| 388 | 2024-04-27 | BNBX | [Сверка](2026-12-05-missing-loss-review-3.md) |
| 390 | 2022-12-03 | Ratio Finance | [Сверка](2026-12-05-missing-loss-review-2.md) |
| 407 | 2026-03-28 | VTSwapHook | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 408 | 2026-08-29 | Full Sail | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 445 | 2026-09-20 | BV-7X | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 476 | 2026-10-27 | Zilliqa X-Bridge | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 577 | 2026-08-29 | Permapod | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 586 | 2022-08-10 | XSTABLE Protocol | [Сверка](2026-12-05-missing-loss-review-3.md) |
| 592 | 2026-11-18 | Peapods Finance | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 597 | 2024-02-28 | Smoofs | [Сверка](2026-12-05-missing-loss-review-3.md) |
| 602 | 2021-06-03 | Hunny Finance | [Сверка](2026-12-05-missing-loss-review.md) |
| 631 | 2021-03-15 | PancakeSwap / Cream Finance | [Сверка](2026-12-05-missing-loss-review.md) |
| 633 | 2026-11-14 | Hyprearn Perps | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 655 | 2026-08-06 | Hyperliquid Malaysia | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 661 | 2021-06-07 | 88mph | [Сверка](2026-12-05-missing-loss-review.md) |
| 665 | 2022-12-02 | Overnight Finance | [Сверка](2026-12-05-missing-loss-review-2.md) |
| 681 | 2026-11-30 | Permapod | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 690 | 2026-11-06 | Keplr Wallet (Web3Auth) | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 698 | 2026-09-23 | Meter | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 714 | 2026-08-07 | Ravencoin | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 732 | 2026-09-10 | Dominion | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 761 | 2026-10-21 | Swell | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 782 | 2022-12-05 | RFB | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 796 | 2024-04-20 | Rico | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 803 | 2026-11-01 | BTCPay Server | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 811 | 2021-10-01 | Coinbase | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 841 | 2024-11-18 | Tectonic | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 874 | 2022-10-09 | Xave Finance | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 897 | 2026-12-01 | Electrum-LTC | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 985 | 2026-10-31 | b14g | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 1001 | 2026-11-10 | Across | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 1016 | 2026-10-28 | Hifi Finance | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 1082 | 2024-09-16 | Rivus DAO | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 1098 | 2022-12-09 | NOVAToken | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 1117 | 2024-02-19 | RuggedArt | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 1192 | 2024-05-29 | Scroll Token | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 1198 | 2024-06-16 | WIFCOIN | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 1213 | 2022-12-05 | BBOX | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 1227 | 2026-04-26 | Litecoin | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 1233 | 2024-10-17 | Ambient | [Сверка](2026-12-05-missing-loss-review-4.md) |
| 1357 | 2024-03-12 | BBT | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 1360 | 2026-11-15 | Luxor Commander | [Сверка](2026-12-05-missing-loss-review-5.md) |
| 1375 | 2026-10-20 | GarudaDefi | [Сверка](2026-12-05-missing-loss-review-6.md) |
| 1384 | 2026-11-05 | Loopscale Lending | [Сверка](2026-12-05-missing-loss-review-4.md) |
