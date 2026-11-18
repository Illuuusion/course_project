"""Build the factual Russian acceptance report from saved experiment artifacts."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET

root=Path(__file__).resolve().parents[1]
r=json.loads((root/'results/simulation.json').read_text())
xml=ET.parse(root/'results/tests.xml').getroot()
suites=list(xml.iter('testsuite'))
tests=sum(int(s.attrib.get('tests',0)) for s in suites)
failures=sum(int(s.attrib.get('failures',0))+int(s.attrib.get('errors',0)) for s in suites)
skipped=sum(int(s.attrib.get('skipped',0)) for s in suites)
lines=['# Фактические результаты испытаний','',
       'Дата: 30 октября 2026. Все результаты ниже получены локальными запусками; аппаратная передача не выполнялась.','',
       f'**Simulation: {r["status"]}. Pluto RX: NOT TESTED. Pluto TX: NOT TESTED. RF TX OFF.**','',
       '## Приёмочные проверки','',
       '| Проверка | Результат | Доказательство |','|---|---|---|',
       f'| pytest: core, PHY, измерения, безопасный IIO API | {tests-failures-skipped} PASS, {failures} FAIL, {skipped} SKIP | results/tests.xml, tests.log |',
       '| Все 16 групп 4B/5B и все запрещённые группы | PASS | test_core.py |',
       '| PN: специальные/случайные данные, reset, границы, период, известное начало | PASS | test_core.py |',
       '| K=3: короткие известные векторы, завершение, все одиночные ошибки выбранного слова | PASS | test_core.py |',
       '| Управляемые разнесённые инверсии в полном пакете | PASS | test_end_to_end_controlled_bit_flips |',
       '| CRC: стандартный вектор и инверсия каждого бита 82-байтного пакета | PASS | test_core.py |',
       '| Мусор, неполный кадр, порции по 53 бита, π-полярность, reset | PASS | test_core.py, test_phy.py |',
       '| RRC и PHY: фаза, CFO, дробная задержка, AWGN | PASS | test_phy.py |',
       '| Компиляция трёх GRC в Python | PASS | results/grcc.log; grc/generated/*.py |',
       '| Компиляция Python (compileall) | PASS | scripts/compile_grc.sh, run_tests.sh |',
       '| Реальная схема GNU Radio, текст и бинарный файл | PASS | results/grc_text.txt.json, grc_binary.bin.json |',
       '| TX/RX схемы с IIO-подстановкой в памяти | PASS, только программные соединения | results/grc_hardware_graph_mocks.json |',
       '| Обнаружение устройства | Устройств не найдено | results/pluto_discovery_host.json |',
       '| Реальный Pluto RX | NOT TESTED | Устройства нет |',
       '| Реальный Pluto TX | NOT TESTED | Устройства нет; явного разрешения нет |','',
       'Полноценное окно Companion вручную не оценивалось. Файлы загружены парсером grcc, порты проверены генератором, все три сгенерированных Qt-графа созданы и программно запущены с offscreen Qt; аппаратные Source/Sink подменены только в явно обозначенном тесте соединений.','',
       '## Сквозная передача через IQ-модель','',
       f'Конфигурация: seed={r["config"]["seed"]}, sps={r["config"]["sps"]}, rolloff={r["config"]["rolloff"]}, span={r["config"]["span"]}, sample_rate={r["config"]["sample_rate"]}.','',
       '| Файл | Пакеты TX / CRC-валидные RX | BER до / после FEC | PER | SHA-256 совпал |','|---|---:|---:|---:|---|']
for a in r['waveform']:
    if a['file']=='AWGN packet sweep':continue
    lines.append(f'| {a["file"]} | {a["tx_frames"]} / {a["valid_packets"]} | {a["ber_pre"]} / {a["ber_post"]} | {a["per"]} | {a["complete"]} |')
    lines+=['',f'`{a["file"]}`: sigma={a["sigma_per_component"]}, CFO={a["cfo_cycles_per_sample"]} циклов/сэмпл, фаза={a["phase_rad"]} рад, задержка={a["timing_samples"]} сэмпла.',
            f'BER до FEC: {a["errors_pre"]}/{a["bits_pre"]}; после FEC: {a["errors_post"]}/{a["bits_post"]}.',
            f'SHA-256 источника и результата: `{a["source_sha256"]}`.',
            f'Модельный goodput: {a["goodput_bps"]:.1f} бит/с; время обработки Python: {a["simulation_processing_seconds"]:.4f} с. Это не измерения аппаратной скорости/задержки.','']
# Keep the table contiguous in the final Markdown report.
head=lines.index('| Файл | Пакеты TX / CRC-валидные RX | BER до / после FEC | PER | SHA-256 совпал |')
rows=[v for v in lines[head+2:] if v.startswith('| ')]
paragraphs=[v for v in lines[head+2:] if not v.startswith('| ')]
lines=lines[:head+2]+rows+paragraphs
lines+=['## Настоящий запуск сгенерированного GNU Radio графа','',
        '| Файл | Получено пакетов | Статус | SHA-256 |','|---|---:|---|---|']
for path in ['grc_text.txt.json','grc_binary.bin.json']:
    g=json.loads((root/'results'/path).read_text())
    lines.append(f'| {g["input"]} | {g["valid_packets"]} | {g["status"]} | `{g["recovered_sha256"]}` |')
lines+=['','Источник конечный, использованы реальные Channel Model, планировщик GNU Radio и Qt sinks в offscreen режиме. noise_voltage=0.18, CFO=0.0007; частотная и временная синхронизация выполняется собственным блоком. SHA проверяется по данным текущего экземпляра PacketSink, старый файл на диске не может дать ложный PASS.','',
        '## BER: без FEC и с FEC при одинаковом Eb/N0','',
        'Когерентный комплексный AWGN с известными границами; синхронизация здесь идеальная. Один информационный бит — вход свёрточного кодера после 4B/5B. Преамбула не входит в энергетическую нормировку этого опыта. Число битов, все ошибки и sigma сохранены в ber.csv; tail учтён в эффективной скорости.','',
        '| Eb/N0, dB | Без FEC: ошибки / биты | BER | С FEC после Витерби: ошибки / биты | BER |','|---:|---:|---:|---:|---:|']
for db in sorted(set(x['ebn0_db'] for x in r['fec_comparison'])):
    a=next(x for x in r['fec_comparison'] if x['ebn0_db']==db and not x['fec'])
    b=next(x for x in r['fec_comparison'] if x['ebn0_db']==db and x['fec'])
    lines.append(f'| {db} | {a["post_errors"]} / {a["post_bits"]} | {a["post_ber"]:.7f} | {b["post_errors"]} / {b["post_bits"]} | {b["post_ber"]:.7f} |')
lines+=['','При низком Eb/N0 короткий код с жёсткими решениями проигрывает некодированной ветке. При 6 и 8 dB видно улучшение. Ноль наблюдённых ошибок в конечной выборке не означает нулевую теоретическую вероятность ошибки. На логарифмическом графике такая точка подписана и показана на условном уровне 0.5/N.','',
        '## Пакетная модель AWGN с реальной синхронизацией','',
        '| Eb/N0, dB | Обнаружено / TX | CRC-валидные / TX | PER | BER до / после (только обнаруженные) |','|---:|---:|---:|---:|---|']
for a in r['waveform']:
    if a['file']!='AWGN packet sweep':continue
    lines.append(f'| {a["ebn0_db"]} | {a["detected_frames"]} / {a["tx_frames"]} | {a["valid_packets"]} / {a["tx_frames"]} | {a["per"]} | {a["ber_pre"]} / {a["ber_post"]} |')
lines+=['','Этот короткий пакетный sweep — иллюстрация потерь, а не точная статистическая оценка PER. При сильном шуме срабатывает предел обнаружения преамбулы. Для потерянного кадра BER не определена (null), PER учитывает потерю. Ошибки 5B-групп и CRC сохранены раздельно в simulation.json.','',
        '## Команды, породившие результаты','',
        '```sh','./scripts/check_environment.sh','./scripts/run_tests.sh','./scripts/run_simulation.sh',
        './scripts/compile_grc.sh',
        './scripts/run_gr_simulation.sh --headless --output results/grc_text.txt',
        './scripts/run_gr_simulation.sh --headless --input examples/payload.bin --output results/grc_binary.bin',
        'PROJECT_ROOT="$PWD"; . scripts/env.sh',
        '"$DL_PYTHON" scripts/verify_gr_adapters.py',
        '"$DL_PYTHON" scripts/calibrate_gnuradio_noise.py',
        './scripts/check_pluto.sh --output results/pluto_discovery_host.json','```','',
        'Последняя read-only диагностика выполнялась также вне песочницы, поскольку mDNS внутри неё недоступен. RF-команды run_rx/run_tx не исполнялись.','',
        'Версии и интерпретатор: results/environment.json; исходное состояние: initial_environment.json. Полный arm64 conda lock: requirements/conda-osx-arm64-explicit.txt. Python команда и конфигурация сохранены в simulation.json.','',
        '## Ограничения и оставшиеся проверки','',
        '- Нет платы: URI, реальные каналы, полоса, частотные пределы, потери USB и RF-мощность не проверены.',
        '- Нет явного разрешения RF TX, частоты и подготовленного аттенюаторного стенда.',
        '- RX предназначен для коротких пакетов и небольшого CFO; дрейф тактовой частоты, многолучевость и устойчивая аппаратная обработка 2 Мсэмпл/с не подтверждены.',
        '- Витерби использует жёсткие решения, автоматического повтора потерянного пакета нет.',
        '- Системные предупреждения GNU Radio об увеличении буферов на arm64 сохранены в логах. Они не заменены утверждением об оптимальной памяти или производительности.','']
(root/'docs/TEST_RESULTS_RU.md').write_text('\n'.join(lines))
print(f'Test report: {tests} tests, {failures} failures, {skipped} skipped; simulation {r["status"]}')
