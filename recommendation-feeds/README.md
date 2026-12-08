# Как публикация находит зрителя — данные к исследованию

Версия 3, 8 декабря 2026. Срез наблюдений: 26 октября — 3 ноября 2026. Ветка выделена отдельно от основного исследования криптовалют.

- observations.csv: 136 накопленных публичных счетчиков 3 каналов, включая номера строк провайдера, дату и ссылки. 100 индивидуальных ID не установлены; это целевая выборка, не репрезентативный срез YouTube.
- instagram_pilots.csv: три рекламных пилота из van der Linden et al., 2026, таблица B1. Не собственный эксперимент, не органические Reels.
- reproduce.py: Python 3, только стандартная библиотека. Запуск: python reproduce.py. Порог — верхние 20% с округлением вверх, ничьи разрешаются по номеру строки. Результаты описывают счетчики, не причины рекомендаций.

Ожидаемые доли просмотров верхней пятой части: 48,2538%, 73,1843%, 54,5759%; после фильтра возраста ≥7 дней: 48,0425%, 65,5140%, 54,5759%. Исторические счетчики не заменяются новыми. В ZIP-комплекте статьи сохранены полные исходные поля, контрольные расчеты и оригинальный отчет.

## Основные источники

- [YouTube: Deep Neural Networks for YouTube Recommendations (2016)](https://research.google/pubs/deep-neural-networks-for-youtube-recommendations/)
- [YouTube: рекомендации](https://blog.youtube/inside-youtube/on-youtubes-recommendation-system/)
- [YouTube Shorts: сигналы и конкуренция](https://support.google.com/youtube/answer/11914225?co=YOUTUBE._YTVideoType%3Dshorts&hl=en)
- [Meta: Instagram Explore (2023)](https://engineering.fb.com/2023/08/09/ml-applications/scaling-instagram-explore-recommendations-system/)
- [Instagram: выступление Моссери, пересказ со ссылкой на оригинал](https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/)
- [TikTok: рекомендации](https://support.tiktok.com/en/using-tiktok/exploring-videos/how-tiktok-recommends-content)
- [TikTok audit (2022)](https://arxiv.org/abs/2201.12271), [повторный аудит (2025)](https://arxiv.org/abs/2504.18140)
- [Threads: рекомендации авторам](https://about.fb.com/news/2024/10/find-your-community-with-new-threads-educational-insights/)
- [X: снимок исходного кода](https://github.com/xai-org/x-algorithm/tree/c0101e4d732a6dd950a7eddcb428405a01565365)
- [van der Linden et al., 2026](https://doi.org/10.37016/mr-2020-193)
