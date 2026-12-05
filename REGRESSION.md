# Регрессия, форматы данных и процедура проверки

Последняя договорённость: CSV для логов, конфигурации, результатов и сравнения регрессий. Не требовать JSON в качестве основного отчёта. IQ — binary CF32 (I/Q float32 interleaved). Подписи столбцов на английском, UTF-8, запятая, точка как десятичный разделитель, UTC ISO 8601, явные единицы. Все текстовые поля с запятой, кавычкой или переводом строки экранировать стандартным CSV. Отсутствующие измерения — пустое поле, не ноль; явно задокументировать семантику. 

## Текущая реализация GUI (baseline)

```text
results/<UTC_timestamp>_<id>/
  config.csv
  session.csv
  events.csv
  observations.csv
  candidates.csv
  captures.csv
  captures/*.cf32
```

Точные заголовки по gui.cpp:

```csv
# config.csv
parameter,value
# session.csv
run_id,started_utc,ended_utc,status,observations,captures,triggers,device
# events.csv
timestamp_utc,event,frequency_hz,details
# observations.csv
timestamp_utc,center_frequency_hz,sample_rate_hz,dwell_ms,fft_frames,peak_frequency_hz,peak_excess_db,noise_floor_relative_db,triggered,modulation,coverage
# candidates.csv
timestamp_utc,frequency_hz,peak_excess_db,trigger,classification
# captures.csv
timestamp_utc,path,center_frequency_hz,sample_rate_hz,format,samples,bytes,trigger,peak_excess_db
```

Строки с # — подпись в документации, не содержимое файлов. config записывает requested start_mhz, stop_mhz, step_mhz, sample_rate_msps, gain_db, snr_proxy_threshold_db, dwell_ms, scan_seconds, capture_seconds, trigger_mode (0=SNR proxy, 1=C4FM placeholder, 2=CQPSK placeholder), device, iq_format, fft_size, results_directory. session.status: completed/stopped/error при штатной финализации. observations: одна строка на dwell с FFT, не гарантирует непрерывное покрытие; кандидаты — только проходы по порогу, classification unknown. captures.path сейчас не обязательно относителен. На little-endian Ubuntu CF32 ожидается 8 bytes на комплексный sample, но код использует native complex<float>; необходимо явно фиксировать endian и формат. У файла нет заголовка. Временная метка capture в CSV относится к наблюдению перед началом записи, не аппаратному timestamp.

CLI отдельно создаёт `spectrum.csv` (frequency_hz,relative_db,noise_floor_db,snr_proxy_db) и `candidates.csv` (center_frequency_hz,peak_excess_db,width_hz). Эти схемы не совпадают с GUI. Уровни относительные, не dBm и не калиброванный SNR.

## Целевые расширения (не реализованы)

- config: schema_version, app_version, git_commit, dirty, requested/actual sample rate/gain/bandwidth, antenna, calibration, host/driver/firmware (без уникальных идентификаторов в передаваемых отчётах), trigger/confidence, FFT/window/normalization.
- session/events: интервалы, monotonic durations, retune index, errors, overflow/timeout counts, dropped samples, capture status, actual data sizes.
- observations: начальная/конечная UTC, actual frequency/rate, usable range, valid samples, gap reason, per-channel RF state и отдельное protocol state.
- spectrum.csv (GUI export по выбору): time, window_id, frequency_hz, relative power, noise, coverage; возможна ротация по объёму.
- candidates: center/width, channel power, noise estimate, confidence, modulation/unknown; не только один пик.
- captures: относительный path, capture start/end, sample count, byte order, format, checksum, incomplete flag, trigger timestamp.
- regression.csv: test_id, fixture_id, baseline_commit, actual_commit, metric, expected, actual, tolerance, status, details.

Новые схемы версионировать; не переписывать историю задним числом. Для IQ/FFT контролировать размеры: CF32 5 MS/s ~40 MB/s, 3 s ~120 MB до накладных расходов. Полный CSV FFT может быть большим; опциональный режим, не silently dropping.

## План регрессионных тестов (предложенные стартовые допуски, не результаты)

| Test ID | Вход | Ожидание |
|---|---|---|
| T01 | Чистая сборка | CLI+GUI собираются, ctest/CI возвращает 0 |
| T02 | Синтетический CF32, известные offsets | Replay читает ожидаемое число отсчётов, FFT peak в пределах 1 bin (rate/N) |
| T03 | Фиксированный seed: шум, тон, 2 сигнала | Детерминированные метрики в фиксированном окружении, несколько кандидатных каналов после M3; шум тестируется отдельно |
| T04 | Полоса с краями и DC + план retune | Все целевые bins либо наблюдались, либо явно помечены unobserved |
| T05 | Сигнал включается и гаснет; coverage gaps | Occupancy только из валидно наблюдавшегося времени; нулевой знаменатель — NULL |
| T06 | Размеченные C4FM/CQPSK + noise/other | Модуляционные метрики и confusion matrix, unknown для неоднозначных данных; пороги определяются на размеченном наборе |
| T07 | Разрешённый тестовый P25 + повреждённые кадры | Протокольное подтверждение только на валидных кадрах, errors отдельно |
| T08 | CSV, кавычки, commas, newline, disk failure | Парсинг, стабильные заголовки, error/incomplete вместо ложного completed |
| T09 | Остановка/timeout/overflow/retune | Ограниченная реакция, отсутствие ложного покрытия, ресурс освобождён |
| T10 | Physical LimeSDR | Отдельная smoke-проверка фактических настроек, пропусков, GUI и записи |

Начальный набор для CLI запускается командой `ctest --test-dir build --output-on-failure` при наличии Python 3 на этапе конфигурации.

- `replay_spectrum` покрывает часть T02 и T03. Тест формирует два тона по обе стороны частоты настройки и шум с фиксированным seed, проверяет сетку и числовые поля `spectrum.csv`, мощности тонов с допуском 0,2 дБ и наличие обоих кандидатов с допуском в один FFT-бин.
- `replay_invalid` проверяет ненулевой код возврата и отсутствие новых CSV для пустого файла, оборванного комплексного отсчёта и NaN.

Сравнение записей GUI между запусками, отчёт `regression.csv` и аппаратный прогон остаются в плане.

## Как провести первый аппаратный прогон

На Ubuntu 24.04:

```bash
sudo apt install build-essential cmake pkg-config libsoapysdr-dev libfftw3-dev soapysdr-tools qtbase5-dev
SoapySDRUtil --find
SoapySDRUtil --probe="driver=lime"
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
./build/p25scanner_gui
```

Нужен установленный Lime Soapy module. Закрыть прочие программы, открывающие тот же SDR. Использовать контролируемый тестовый сигнал или разрешённую полосу; выбрать нужный RX-вход при появлении настройки; начать с короткого прогона, достаточного для нескольких окон. Записать команду, скриншот ошибок и результаты. До загрузки в чат архивировать только нужную сессию и исключить конфиденциальные данные; при обычной проверке CSV достаточно начать без raw IQ. Никогда не добавлять реальный results/ в публичный репозиторий.

Для анализа сессии проверить заголовки, корректность CSV, timestamps, соответствие счетчиков, количество ошибок, фактический размер CF32, сравнить запрошенные настройки, затем выявить расхождения между прогонами. Без одинакового IQ или контролируемого RF-сценария нельзя считать различия между живыми прогонами регрессией.
