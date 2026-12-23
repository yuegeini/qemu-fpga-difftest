# Дифференциальная верификация SCR1

[English](README.md) · **Русский**

Контроллер выполняет одну программу RV32IMC на QEMU Syntacore и на проверяемой реализации SCR1. После каждой инструкции он сравнивает результаты и останавливается при первом расхождении. В качестве проверяемой системы можно использовать RTL в Verilator или прототип на FPGA Nexys. Пассивный монитор на SystemVerilog регистрирует обращения к локальной памяти TCM. Так можно обнаружить повторную запись или неверную маску байтов, даже если итоговое слово памяти совпало.

**Состояние проекта.** На виртуальном JTAG проверены 40 шагов и 21 обращение к памяти в трёх программах. Vivado 2023.1 выполнил синтез, размещение и трассировку проекта с монитором для Artix-7 xc7a100tcsg324-1 при частоте ядра 30 МГц. Испытания на физической плате с USB-адаптером JTAG ещё предстоят.

## Общая схема

```mermaid
flowchart TB
    C["Контроллер Python · verify.py"] --> G1["GDB"]
    C --> G2["GDB"]
    G1 --> Q["QEMU Syntacore · scr1"]
    Q --> P["Плагин памяти"]
    G2 --> O["OpenOCD"]
    O -->|Виртуальный JTAG| V["Verilator"]
    O -->|Внешний JTAG на JC| F["FPGA Nexys"]
    V --> R["SCR1 + TCM"]
    F --> R
    R -.->|Наблюдение| M["Монитор шага и TCM"]
    M --> A["Регистры AXI4-Lite"]
    A -->|Чтение через GDB| D["Сравнение состояний и событий"]
    M -.->|Прямой доступ в симуляции| D
    P --> D
    G1 --> D
    G2 --> D
    D --> L["Отчёт и трасса инструкций"]
```

На каждый запуск выбирают одну проверяемую реализацию. Оба сеанса GDB используют локальные каналы. Для виртуального JTAG дополнительно используется Unix-сокет. Контроллер загружает один ELF, проверяет запись обратным чтением и сверяет начальное состояние. На шаге сравниваются байты инструкции, PC, x0-x31, выбранные машинные CSR и затронутые слова TCM. Монитор добавляет проверку количества, направления, адреса, ширины и данных обращений, а также маски записи. На шаг помещается до двух событий. При неполных или неоднозначных данных проверка прекращается.

## Установка в Linux или WSL2

Проверенное окружение - Ubuntu 24.04 x86-64 в WSL2. Выберите короткий путь в файловой системе Linux без пробелов. Выполняйте команды из корня этого проекта. Внешний SDK и установленные инструменты хранятся отдельно от файлов Git.

### 1. Пакеты хоста

```bash
sudo apt update
sudo apt install git build-essential python3 python3-venv python3-pip \
    gcc-riscv64-unknown-elf binutils-riscv64-unknown-elf verilator \
    gdb-multiarch openocd libglib2.0-dev libusb-1.0-0 util-linux \
    coreutils tar gzip curl
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

| Компонент | Проверенная версия или назначение |
|---|---|
| Python 3.12, pyelftools 0.30 | Проверка ELF, контроллер и тесты |
| RISC-V GCC 13.2 и binutils | Ассемблирование, компоновка и дизассемблирование тестов |
| Verilator 5.020, C++, GNU Make | Сборка модели RTL и тестов монитора |
| GDB Multiarch 15.1 с Python, OpenOCD 0.12.0 | Отладка RISC-V и JTAG |
| GCC хоста, заголовки GLib, libusb, setpriv | Сборка плагина, запуск QEMU и управление процессами |
| Syntacore SC-DT 2025.12 | QEMU 9.2.3 SCR-Ubuntu-g168c1ce7 и API плагинов версии 9 |

### 2. Внешний SDK

Клонируйте SDK **внутрь каталога проекта**. Подмодули принадлежат самому SDK и инициализируются внутри `scr1-sdk/`. У этого репозитория собственных подмодулей нет.

```bash
git clone https://github.com/syntacore/scr1-sdk.git scr1-sdk
git -C scr1-sdk checkout --detach aa2059f292f2e483fd1091ac626dc28e6da07f86
git -C scr1-sdk submodule update --init --jobs 3 -- scr1 fpga sw/sc-bl
git -C scr1-sdk submodule status
```

| Внешний источник | Расположение | Назначение |
|---|---|---|
| [SCR1 SDK](https://github.com/syntacore/scr1-sdk) | `scr1-sdk/` | Скрипт компоновки `sw/hello/common/tcm.ld`, примеры и материалы сборки |
| [SCR1](https://github.com/syntacore/scr1) | `scr1-sdk/scr1/` | RTL, ревизия `ebb5e355` |
| [FPGA projects](https://github.com/syntacore/fpga-sdk-prj) | `scr1-sdk/fpga/` | Конфигурация Nexys4 DDR для симуляции и FPGA, `66c9e52b` |
| [SCBL](https://github.com/syntacore/sc-bl) | `scr1-sdk/sw/sc-bl/` | Исходники загрузчика, `53d52c52`. Сборка FPGA использует готовый `scbl.mem` |
| [Файлы плат Digilent](https://github.com/Digilent/vivado-boards/tree/d8d43ed9f3f7e367ee3de82782ed601d88305677) | `.tools/boards/` | Только для FPGA. Скрипт получает и проверяет файлы Nexys4 DDR C.1 из указанной ревизии |

Zephyr можно оставить неинициализированным. Скрипты монитора добавляют порты наблюдения в сборочные копии. Исходные файлы SDK остаются без изменений.

### 3. QEMU Syntacore

Получите архив SC-DT 2025.12 для Linux x86-64 у [Syntacore](https://syntacore.com/tools/development-tools) на условиях поставщика. Укажите фактический путь к архиву. Скрипт сверит SHA-256 с контрольной суммой проверенной сборки и извлечёт три файла.

```bash
./scripts/install-scdt.sh /path/to/sc-dt-2025.12.tar.gz
./scripts/qemu-scdt -machine help | grep scr1
```

В каталоге `.tools/vendor/sc-dt/tools/bin/` должны находиться `qemu-system-riscv32`, `include/qemu-plugin.h` и `contrib/plugins/libexeclog.so`. Последний файл нужен для дополнительной проверки трассы. Эмулятор и заголовок должны быть из одного комплекта. Основной контроллер использует машину `scr1` и процессор `syntacore-scr1` из сборки Syntacore. Обычный QEMU нужен только для отдельных экспериментов.

## Запуск без платы

```bash
python3 verify.py --target fpga-sim --probe-only
python3 verify.py --target fpga-sim --watch 0xf0000100
```

Ожидаются READY и затем PASS после восьми шагов [probe.S](tests/preflight/probe.S). Конечный PC равен `0xf000001a`. Регистр x9 и контролируемое слово содержат `0x0000030d`. При первом запуске нужная модель собирается автоматически. После изменения RTL или обвязки C++ выполните `./scripts/build-probe.sh` для базовой модели или `./scripts/build-monitor.sh` для модели с монитором.

| Команда | Назначение |
|---|---|
| `python3 verify.py` | Сравнить архитектурное состояние и память в QEMU и Verilator |
| `python3 verify.py --monitor` | Дополнительно сравнить прямой вывод монитора с событиями QEMU |
| `python3 verify.py --monitor-mmio` | Получить снимок через GDB и виртуальный JTAG |
| `python3 verify.py --target fpga-sim` | Проверить профиль Nexys, идентификаторы и чтение MMIO в симуляции |
| `python3 verify.py --inject 3:x7` | Получить ожидаемый MISMATCH на третьем шаге базовой симуляции |
| `python3 verify.py --help` | Посмотреть режимы, таймауты и параметры |

В симуляции обвязка возвращает константы для трёх регистров идентификации и частоты платы. Монитор и блок регистров AXI4-Lite работают на уровне RTL. Физический USB, загрузчик, SmartConnect и DDR2 не моделируются.

### Своя программа

```bash
mkdir -p .tools/work
riscv64-unknown-elf-gcc -nostdlib -march=rv32imc -mabi=ilp32 \
    -T scr1-sdk/sw/hello/common/tcm.ld tests/controller/events.S \
    -o .tools/work/events.elf
python3 verify.py --target fpga-sim --elf .tools/work/events.elf --steps 15
```

Используйте один hart в машинном режиме с отключёнными прерываниями. Сегменты ELF32 little-endian, код, стек и данные теста должны помещаться в TCM от `0xf0000000` до `0xf000ffff` включительно. Задайте начальные данные в ELF. Вне загруженных сегментов могут сохраниться результаты предыдущего запуска на плате. Исключите самомодификацию кода, чтение инструкций, заменённых отладчиком, и автономную периферию. Для некоторых CSR, включая MCOUNTEN, поведение QEMU и SCR1 различается. Причину расхождения нужно анализировать отдельно.

## FPGA и JTAG

Скрипты запускают Windows Vivado 2023.1 из WSL2 по пути `/mnt/c/Xilinx/Vivado/2023.1/bin/vivado.bat`. Нужны поддержка Artix-7 и возможность запуска Windows-программ из WSL. Через `SCR1_BUILD_ROOT` можно задать короткий доступный для записи путь Windows без пробелов под `/mnt/<диск>/`. Перед сборкой проверьте настройки WebTalk. Для отдельных устройств сбор статистики может быть обязательным.

```bash
./scripts/build-fpga.sh --check-monitor
./scripts/build-fpga.sh --monitor
```

Первая команда проверяет блок-схему проекта. Вторая выполняет синтез, размещение, трассировку и генерацию образа. Без аргументов скрипт собирает исходный проект. Проверьте отчёты по временным ограничениям, DRC и CDC в `logs/`. В проверенной реализации сохранились восемь критических записей CDC исходного проекта. Перед программированием сверьте ревизию платы и назначение выводов.

Загрузите `artifacts/fpga/<run>/nexys4ddr_scr1_new.bit` через Vivado Hardware Manager. Для SCR1 нужен внешний JTAG-адаптер на Pmod JC. Подключение показано в [руководстве SDK](https://github.com/syntacore/scr1-sdk/blob/aa2059f292f2e483fd1091ac626dc28e6da07f86/docs/nexys4ddr_scr1_guide_en.pdf). Обеспечьте пользователю Linux доступ к адаптеру. Доступны профили `digilent-hs2`, `digilent-hs1`, `jlink` и `cmsis-dap`. Пример рассчитан на HS2.

```bash
python3 verify.py --target fpga --adapter digilent-hs2 --probe-only
python3 verify.py --target fpga --adapter digilent-hs2 --watch 0xf0000100
```

**Проверка подключения останавливает SCR1.** Контроллер сверяет TAP, hart, идентификаторы платы и ID монитора `0x54434d01` по адресу `0xff003000` без загрузки ELF. Вторая команда перезаписывает регистры теста и загружаемые сегменты TCM. При штатном завершении ядро остаётся остановленным. Запрашиваемая частота TCK по умолчанию составляет 1 МГц. Для более медленной связи укажите `--tck-khz 500`. При частоте ядра 30 МГц предел составляет 2,5 МГц. Контроллер не записывает Flash.

## Результаты и тесты

В каталоге `logs/<timestamp>-verify/` сохраняются `report.txt`, `report.json`, `trace.jsonl` и журналы инструментов. Ключ `rtl` обозначает сторону SCR1. Поле `target` отличает плату от симуляции. Коды возврата равны 0 для READY или PASS, 1 при первом MISMATCH и 2 для ERROR. PASS относится только к выполненным шагам.

```bash
.venv/bin/python -m unittest discover -s tests/controller -v
./tests/monitor/run.sh
python3 tests/controller/integration.py
.venv/bin/python tests/controller/fpga_integration.py
.venv/bin/python tests/monitor/integration.py
```

| Каталог | Содержимое |
|---|---|
| [controller](controller/) | Контроллер Python, управление GDB, профили OpenOCD и плагин QEMU |
| [rtl/monitor](rtl/monitor/) | Границы шага, наблюдение за TCM, буфер событий и регистры AXI4-Lite |
| [scripts](scripts/) | Сборка программ и моделей, подключение монитора и проверка эталона |
| [scripts/fpga](scripts/fpga/) | Сборка Vivado, проверка образа и сравнение отчётов реализации |
| [tests](tests/) | Программы на ассемблере, модульные тесты, виртуальный JTAG, CDC и интеграционные проверки |

Для дополнительных экспериментов служат `./scripts/check-cdc.sh`, `./scripts/probe-scdt.sh`, `./tests/experiments/qemu-memory/run.sh` и `.venv/bin/python tests/experiments/tcm-timing/run.py detail --steps 8`. Проба внутренних сигналов привязана к именам, которые генерирует Verilator 5.020.

Для отдельного теста машины `virt` обычного QEMU установите `qemu-system-misc cmake ninja-build pkg-config tcl` и запустите `./scripts/preflight.sh`. Вспомогательный скрипт `scripts/install-local.sh` рассчитан на готовую сборку обычного QEMU с каталогами `src/` и `build/`, пакеты Ubuntu, `patchelf` и Picolibc. При основной установке он не требуется. Для примера на C из SDK выполните `bash scripts/install-libc.sh`, затем `./scripts/build-hello.sh`.

## Внешние материалы

Внешние репозитории, инструменты и файлы платы распространяются на условиях их правообладателей. Их нужно получить отдельно. В состав репозитория не входят сторонние бинарные файлы, копии SDK, публикации, журналы и битстримы.
