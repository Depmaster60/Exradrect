# Что проверено в Hexium

Источник: https://github.com/HeadlessXLabs/hexium-browser, просмотренная ревизия `3f03eddad338f4f4147556f42e475bc695387de8`.

README описывает Chromium 151 с нативной persona и Python/Playwright-обвязкой. Доступный alpha-бинарник предназначен для Linux x86_64; это не готовый Windows-компонент для нашей сборки Chromium 159. В просмотренном рекурсивном дереве нет исходников C++ патчей ядра. Python-обвязка лицензируется AGPL-3.0, бинарник имеет отдельный BINARY-LICENSE.

Документация windows-chrome отдельно признаёт, что на Linux пиксели WebGL могут не соответствовать подставленному имени Windows GPU. Отсюда практический вывод для нашего проекта: менять строки GPU недостаточно, чтобы заявлять полноценную согласованную эмуляцию устройства.

Код и шрифты не заимствовались. Для своего Windows-ядра подготовлены самостоятельные изменения метаданных и проверка их фактического применения. Полная незаметность и отсутствие всех ошибок не подтверждены ни этим исследованием, ни нашими unit-тестами.

Ссылки:

- https://github.com/HeadlessXLabs/hexium-browser/blob/main/README.md
- https://github.com/HeadlessXLabs/hexium-browser/blob/main/BINARY-LICENSE
- https://github.com/HeadlessXLabs/hexium-browser/blob/main/LICENSE
- https://github.com/HeadlessXLabs/hexium-browser/blob/main/docs/persona/windows-chrome.md
- https://github.com/HeadlessXLabs/hexium-browser/blob/main/TESTING.md
