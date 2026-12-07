Видео полёта - mission.mp4

1. Скачайте [образ Клевера для VMware](https://klever-doc.tech/ru/p/simulator).
2. Запустите виртуальную машину и клонируйте репозиторий.

```bash
git clone https://github.com/Donyaa345/ntounnt.git ~/ntounnt
```

## Как запустить

В первом терминале запустите симулятор.

```bash
cd ~/ntounnt
bash sim.sh
```

Каждый запуск создаёт новый мир. Чтобы повторить мир из видео, используйте `bash sim.sh --seed 19`.

Во втором терминале запустите сайт.

```bash
cd ~/ntounnt
source env.sh
python3 -m lep.dashboard
```

Чтобы видеть данные из ROS, перед стартом откройте третий терминал.

```bash
cd ~/ntounnt
source env.sh
ros2 topic echo /insulators --field data
```

Когда в первом терминале появится `Ready for takeoff!`, откройте http://127.0.0.1:8088/ в браузере виртуальной машины и нажмите «Старт». Терминалы оставьте открытыми до посадки.

Результаты полёта сохраняются в `run/results.json`. После посадки их можно сравнить с эталоном в `run/truth.json`.
