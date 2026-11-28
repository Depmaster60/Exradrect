# Каталог и диагностика WebGL

Редактор содержит 7 атомарных пар Vendor/Renderer для Windows/D3D11:

| Vendor | Модели |
| --- | --- |
| Google Inc. (Microsoft) | Microsoft Basic Render Driver |
| Google Inc. (Intel) | Iris Xe, UHD Graphics 620, UHD Graphics 630 |
| Google Inc. (NVIDIA) | RTX A1000 Laptop GPU, GeForce GTX 1650 |
| Google Inc. (AMD) | Radeon Vega 8 Graphics |

Новые записи — нормализованные шаблоны метаданных существующих моделей. Идентификаторы устройства и версии драйверов не генерируются. Это не база полных отпечатков реальных устройств; нормализованная строка может отличаться от вывода конкретного драйвера. Смена метаданных не меняет фактический GPU, расширения, лимиты и результат рендеринга.

Список Renderer фильтруется по Vendor. Форма сохраняет один идентификатор пары, а не две независимые строки. Неподдерживаемые платформы не получают Windows-пары. Старые ключи каталога сохранены; пользовательские профили автоматически не переписываются. CPU/RAM ограничиваются существующими правилами пресетов: это правила конфигурации приложения, а не доказательство совместимости физического оборудования.

Каталог сохранён для совместимости существующих профилей. Глубокие shader/GPU-сравнения и связанные launchers убраны при откате; простой ручной clear/readPixels остаётся. Актуальный режим: [STABLE-EDITOR.md](STABLE-EDITOR.md).

## Источники формата и моделей

- [ANGLE Renderer11 — построение строки D3D11](https://chromium.googlesource.com/angle/angle/+/refs/heads/main/src/libANGLE/renderer/d3d/d3d11/Renderer11.cpp).
- [Отчёт Chromium с AMD Vega 8](https://issues.chromium.org/issues/40898538).
- [Отчёт Chromium с Intel UHD 620](https://issues.chromium.org/issues/40200582).
- [ANGLE — тестовая система Intel UHD 630](https://chromium.googlesource.com/angle/angle/+/HEAD/doc/ExtensionSupport.md).
- [Отчёт Chromium с NVIDIA GTX 1650](https://issues.chromium.org/issues/399667344) подтверждает модель; исходный отчёт использует Linux/OpenGL, а наша запись — нормализованный шаблон Windows/D3D11, не копия этого отпечатка.
