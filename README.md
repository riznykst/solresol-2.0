# Solresol 2.0 — Ship Interface + MIDI

[![tests](https://github.com/riznykst/solresol-2.0/actions/workflows/tests.yml/badge.svg)](https://github.com/riznykst/solresol-2.0/actions/workflows/tests.yml)

Рабочий zero-dependency прототип «корабельного» интерфейса на Solresol 2.0.
Язык состоит из **7 нот × 5 длительностей = 35 символов**; команды
складываются в последовательности любой длины. Прототип умеет кодировать,
декодировать, печатать тапы и ASCII-стан, проверять контрольную сумму,
экспортировать настоящие MIDI-файлы, **читать их обратно** в команды
корабля и **играть всё это в браузере**.

## Быстрый старт

Нужен только Python 3.8+ (проверено на 3.10), внешние библиотеки не
используются.

```powershell
cd Solresol-2.0

# Демо-последовательность одним MIDI-файлом
python solresol2_ship.py demo-midi
# -> solresol_ship_demo.mid

# Любая фраза из словаря
python solresol2_ship.py midi "launch engines"
# -> launch_engines.mid

# Своё имя файла
python solresol2_ship.py midi "shields all full" shields.mid

# Обратное направление: .mid -> список команд корабля
python solresol2_ship.py decode-midi solresol_ship_demo.mid

# Веб-плеер: затем откройте http://127.0.0.1:8000/
python web_player.py
```

Полная демонстрация исходного интерфейса (тапы, ASCII-стан, ответы корабля):

```powershell
python solresol2_ship.py demo
python solresol2_ship.py encode "launch engines"
python solresol2_ship.py decode "do= re="
```

## Веб-плеер

![Веб-плеер Solresol 2.0](web-player-preview.png)

```powershell
python web_player.py
# откройте http://127.0.0.1:8000/
```

Сервер написан на стандартной библиотеке Python (`http.server`), статика
лежит в `web/`. По умолчанию он слушает только `127.0.0.1`; другой порт
можно указать так: `python web_player.py --port 8001`.

Что есть в браузере:

- **35 кнопок-нот** (7 нот × 5 длительностей): клик добавляет символ в
  последовательность и сразу проигрывает его;
- **Web Audio-синтезатор** без внешних звуковых файлов: треугольная волна,
  синусные обертоны и мягкая ADSR-огибающая;
- транспорт (`Запустить` / `Стоп`), подсветка текущего символа и прогресс;
- темп 20–400 BPM и режимы аккордов `none` / `fifth` / `octave` / `triad`;
- паузы (кнопка `+ Пауза`) как разделители команд;
- кнопка `Демо` и `Очистить`;
- экспорт текущей последовательности в `.mid` (тот же writer, что и в CLI);
- загрузка `.mid` drag-and-drop или через диалог: сервер разбирает файл,
  возвращает токены, паузы, аккордовый режим и список команд, а страница
  показывает его в панели «Команды из файла».

При открытии страницы уже загружена демо-последовательность — можно сразу
нажать «Запустить». Звук инициализируется первым пользовательским кликом
(так требуют браузеры для Web Audio).

API веб-плеера:

| Метод | Путь | Назначение |
|---|---|---|
| `GET` | `/api/health` | проверка, что сервер запущен |
| `GET` | `/api/metadata` | лексикон, длительности, аккорды, демо |
| `POST` | `/api/decode-midi` | сырые байты SMF → токены и команды |
| `POST` | `/api/export-midi` | JSON-последовательность → готовый `.mid` |

## Публикация на Render (бесплатный план)

Проект готов к деплою на [Render](https://render.com) как обычный
Python web service — без Docker и без секретов.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/riznykst/solresol-2.0)

1. Войдите в Render через GitHub.
2. Нажмите кнопку выше (или New → Blueprint) и выберите репозиторий
   `riznykst/solresol-2.0`.
3. Render прочитает `render.yaml` и предложит создать сервис
   `solresol-ship-console`. Нажмите **Apply**.

В `render.yaml` уже настроено:

- `runtime: python`, `plan: free`, регион `frankfurt`;
- старт: `python web_player.py`;
- health check: `/api/health`;
- `autoDeployTrigger: commit` — каждый push в `main` автоматически
  перезапускает сервис.

`web_player.py` читает переменную `PORT` (Render задаёт её сам) и в этом
случае слушает `0.0.0.0`; локально без `PORT` он остаётся на
`127.0.0.1:8000`. Отдельный workflow
`.github/workflows/tests.yml` запускает 44 теста на Python 3.10 и 3.12 и
проверяет синтаксис `web/app.js` на Node.js при каждом push и pull request.

Ограничение бесплатного плана: Render free web service засыпает после
15 минут без входящих запросов, поэтому первый запрос после долгой паузы
может занять 30–60 секунд. Для постоянного «горячего» сервиса нужен платный
инстанс. Если важнее бесплатность, Render остаётся самым простым вариантом
для этого проекта: нативный Python и автоматический деплой из GitHub.
Hugging Face Spaces или Vercel Hobby потребовали бы отдельной
Docker-упаковки или переноса API в serverless-функции.

Документация Render: [Blueprint spec](https://render.com/docs/blueprint-spec),
[Deploy to Render button](https://render.com/docs/deploy-to-render),
[free instance spin-down](https://render.com/articles/do-render-apps-sleep-or-have-cold-starts).

## Что умеет прототип

| Команда | Назначение |
|---|---|
| `encode "<фраза>"` | английская команда → ноты + тапы + ASCII-стан + checksum |
| `decode "<ноты>"` | `do= re=` → английские значения |
| `tap "<фраза>"` | только тапы |
| `staff "<фраза>"` | ASCII-нотная запись |
| `demo` | полный прогон «корабля» с ответами |
| `midi "<фраза>" [out.mid]` | записать `.mid` и напечатать сводку |
| `demo-midi [out.mid]` | записать демо-последовательность одним `.mid` |
| `decode-midi "<file.mid>"` | прочитать `.mid` и вывести команды корабля |

## 35 символов

### Длительности

| Маркер | Длительность | Доли (beats) | Тики MIDI |
|---|---|---:|---:|
| `=` | whole | 4.0 | 1920 |
| `-` | half | 2.0 | 960 |
| `.` | quarter | 1.0 | 480 |
| `,` | eighth | 0.5 | 240 |
| `'` | sixteenth | 0.25 | 120 |

### Лексикон

| Нота | `=` | `-` | `.` | `,` | `'` |
|---|---|---|---|---|---|
| **do** | LAUNCH | STOP | RUN | CHECK | PING |
| **re** | ENGINES | SHIELDS | NAVIGATION | COMMS | SENSORS |
| **mi** | ALL | FRONT | REAR | LEFT | RIGHT |
| **fa** | FULL | HALF | LOW | IDLE | EMERGENCY |
| **sol** | STATUS | REPORT | CONFIRM | DENY | ACK |
| **la** | WARP | ORBIT | DOCK | SCAN | ALERT |
| **si** | LOCKDOWN | UNLOCK | AUTH | KEY | PASSWORD |

Примеры из демо:

| Фраза | Solresol 2.0 |
|---|---|
| launch engines | `do= re=` |
| engines full | `re= fa=` |
| shields all full | `re- mi= fa=` |
| navigation warp | `re. la=` |
| status report | `sol= sol-` |
| lockdown all | `si= mi=` |

Ноты отображены в до-мажор 4-й октавы: `do=60, re=62, mi=64, fa=65,
sol=67, la=69, si=71` (MIDI note numbers).

## MIDI-экспорт

`solresol2_midi.py` пишет **Standard MIDI File v1.0**, формат 0, один трек,
480 тиков на четверть. В файле есть:

- заголовок `MThd` (format=0, ntrks=1, division=480);
- tempo-событие `FF 51 03 tttttt` в тике 0;
- пары Note On / Note Off на каждый символ;
- `FF 2F 00` (End of Track);
- паузы между фразами демо (тишина без ложных нот);
- опциональные аккорды: `none`, `fifth`, `octave`, `triad`.

Публичные функции:

```python
from solresol2_midi import (
    parse_midi, read_midi,
    write_midi, write_midi_chorded, midi_summary,
)
from solresol2_ship import (
    encode, decode_midi_file, decode_midi_info,
)
```

### Аккорды

```python
from solresol2_midi import write_midi_chorded
from solresol2_ship import encode

tokens = encode("shields all full")
write_midi_chorded(tokens, "alien_organ.mid", chord_mode="triad")
```

Доступные режимы:

| `chord_mode` | Что добавляется |
|---|---|
| `"none"` | одна нота |
| `"fifth"` | квинта, +7 полутонов |
| `"octave"` | октава, +12 полутонов |
| `"triad"` | мажорное трезвучие, +4 и +7 полутонов |

### Что внутри `launch_engines.mid`

Фраза `launch engines` — это `do= re=`, две целые ноты. Если открыть файл
hex-редактором, поток событий выглядит так:

| Байты | Что это |
|---|---|
| `00 FF 51 03 07 A1 20` | Tempo = 500 000 мкс/четверть (120 BPM) |
| `00 90 3C 64` | Note On: C4 (`do`), velocity 100 |
| `8F 00 80 3C 00` | Note Off через 1920 тиков (целая нота) |
| `00 90 3E 64` | Note On: D4 (`re`), velocity 100 |
| `8F 00 80 3E 00` | Note Off через 1920 тиков |
| `00 FF 2F 00` | End of Track |

Итого: 3840 тиков, примерно 4.00 секунды при 120 BPM.

### Демо-файл

`solresol_ship_demo.mid` содержит шесть фраз в порядке:

1. launch engines (`do= re=`);
2. engines full (`re= fa=`);
3. shields all full (`re- mi= fa=`);
4. navigation warp (`re. la=`);
5. status report (`sol= sol-`);
6. lockdown all (`si= mi=`).

Между фразами — пауза в одну четверть (480 тиков). Всего: **13 нот, 5 пауз,
24 000 тиков, ≈ 25.00 секунды при 120 BPM**.

### Как проиграть

| Инструмент | Действие |
|---|---|
| VLC / Windows Media Player | открыть `.mid` |
| MuseScore | File → Open |
| timidity (Linux/macOS) | `timidity solresol_ship_demo.mid` |
| Fluidsynth | `fluidsynth -a alsa soundfont.sf2 solresol_ship_demo.mid` |
| Браузер | перетащить файл на https://onlinesequencer.net/ |
| Любой DAW | импортировать MIDI |

## Обратный MIDI-декодер

Прототип теперь двунаправленный: `.mid` можно не только писать, но и
разбирать обратно в команды.

```powershell
python solresol2_ship.py decode-midi solresol_ship_demo.mid
```

```text
MIDI     : C:\...\Solresol-2.0\solresol_ship_demo.mid
FORMAT   : 0 | TRACKS: 1 | PPQN: 480
TEMPO    : 120 BPM
NOTES    : 13
RESTS    : 5
SOLRESOL : do= re= · re= fa= · re- mi= fa= · re. la= · sol= sol- · si= mi=

COMMANDS : 6
  1. do= re=      LAUNCH ENGINES
  2. re= fa=      ENGINES FULL
  3. re- mi= fa=  SHIELDS ALL FULL
  4. re. la=      NAVIGATION WARP
  5. sol= sol-    STATUS REPORT
  6. si= mi=      LOCKDOWN ALL
```

Что умеет читатель `solresol2_midi.py`:

- форматы SMF 0 и 1; треки объединяются в одну временную шкалу;
- running status; SysEx и meta-события корректно пропускаются (tempo
  `FF 51` читается);
- Note On с velocity 0 трактуется как Note Off;
- паузы восстанавливаются как `Rest` по разрывам между нотами;
- аккорды распознаются по тем же трём схемам (`fifth`, `octave`, `triad`)
  и превращаются обратно в базовую ноту;
- длительность квантуется к одной из пяти длительностей Solresol 2.0 с
  допуском 0.02 доли (настраивается через `decode_midi_file(...,
  duration_tolerance_beats=...)`).

Паузы в декодере считаются разделителями фраз, поэтому `COMMANDS`
показывает команды, разделённые тишиной. Это та же конвенция, по которой
собирается демо.

```python
from solresol2_ship import decode_midi_file

decoded = decode_midi_file("solresol_ship_demo.mid")
print(decoded.chord_mode)                  # none
print(decoded.token_string)                # do= re= · ...
print(len(decoded.tokens))                 # 13 нот + 5 пауз
for phrase in decoded.phrases:
    print(" ".join(token.meaning for token in phrase))
```

Для файла, записанного с настройками по умолчанию (tempo 120, velocity
100, channel 0), цепочка `decode -> write_midi` даёт побайтно тот же `.mid`
— это проверяется в тестах. Для аккордовых файлов восстанавливается и
`chord_mode`. Channel, velocity и tempo остаются доступны в
`decoded.info.notes` / `decoded.info.tempo_bpm`, но в сами токены не входят.

## Тесты

```powershell
python -m unittest discover -s tests -v
```

Проверяются лексикон, кодирование/декодирование, точные байты MIDI,
VLQ-кодирование, паузы, трезвучия, сводка, демо-последовательность,
CLI-ветки `midi` / `decode-midi`, чтение SMF, running status, формат 1,
round-trip демо, распознавание аккордов, ошибки декодера и HTTP API
веб-плеера. Всего 44 теста.

## Структура

```
Solresol-2.0/
├── solresol2_ship.py        # язык, интерфейс корабля, CLI, MIDI→токены
├── solresol2_midi.py        # zero-dependency Standard MIDI File writer + reader
├── web_player.py            # локальный HTTP-сервер и API веб-плеера
├── web/
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   └── favicon.svg
├── solresol_ship_demo.mid   # готовое демо (6 фраз)
├── launch_engines.mid       # пример экспорта одной фразы
├── web-player-preview.png   # скриншот веб-плеера
├── render.yaml              # Render Blueprint: free web service
├── requirements.txt        # без сторонних зависимостей
├── .github/workflows/
│   └── tests.yml            # CI: Python 3.10/3.12 + Node.js syntax check
├── tests/
│   ├── test_solresol2.py
│   └── test_web_player.py
└── README.md
```

## Ограничения прототипа

- В лексиконе ровно 35 односимвольных команд; фраза — последовательность
  слов из этой таблицы. Для произвольного английского словаря потребуется
  расширить лексикон и, вероятно, перейти к многосимвольным словам.
- Экспорт рассчитан на одну мелодическую линию/аккордовый режим и один
  инструмент (Program Change не добавляется).
- Декодер понимает ноты C4–B4 (MIDI 60–71) и пять длительностей Solresol;
  произвольный MIDI с другими нотами/длительностями будет отклонён.
- Поддерживаются SMF форматов 0 и 1 с PPQN; SMPTE-деление и формат 2 не
  поддерживаются. Формат 1 объединяет треки в одну шкалу.
- Распознаются только аккорды `fifth` / `octave` / `triad`, созданные этим
  прототипом; произвольные созвучия отклоняются. Используется первый
  встретившийся tempo meta-event.
- Веб-плеер принимает SMF до 5 МБ в темповом диапазоне 20–400 BPM;
  RIFF/RMID-обёртки и старые браузеры без Web Audio не поддерживаются.
  Сервер по умолчанию доступен только с localhost.
- Это учебный прототип, а не система управления реальным оборудованием.
