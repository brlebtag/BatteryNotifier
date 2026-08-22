# BatteryNotifier

App para Ubuntu/GNOME que monitora a bateria do notebook e mostra um popup
lateral avisando quando está rodando na bateria, escalando a urgência
conforme a carga cai — com um popup verde de confirmação ao conectar o
carregador.

## Regras de alerta

| Situação | Cadência | Estilo |
|---|---|---|
| Na bateria, acima de 20% | a cada 10 min (imediato ao desconectar) | aviso (âmbar) |
| Na bateria, ≤ 20% | a cada 2 min (imediato ao cruzar o limiar) | aviso (âmbar) |
| Na bateria, ≤ 10% | a cada queda de 1% | urgência (vermelho) |
| Conecta o carregador | uma vez por conexão (ou 2 min após o boot, se já ligado na tomada) | sucesso (verde) |

Todos os popups tocam um som (`libcanberra`) e podem ser silenciados em
`config.toml`.

## Rodando

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install python-xlib

.venv/bin/python -m battery_notifier              # serviço de verdade
.venv/bin/python -m battery_notifier --simulate    # demo com dados sintéticos (~17s)
.venv/bin/python -m battery_notifier.popup         # só as 3 variantes do popup
.venv/bin/python -m unittest discover -s tests     # testes do motor de regras
```

Precisa de `--system-site-packages` porque o PyGObject (GTK4/Adwaita) vem
do sistema (`python3-gi`), não do pip.

## Configuração

`~/.config/battery-notifier/config.toml` (se existir) sobrepõe
`data/config.default.toml`:

```toml
[thresholds]
low_battery_percent = 20
critical_battery_percent = 10

[intervals]
normal_seconds = 600
low_seconds = 120

[sound]
enabled = true

[success]
grace_seconds = 120
```

## Arquitetura

```
battery_notifier/
├── power_source.py      # lê o UPower via DBus (orientado a evento)
├── rules_engine.py      # decide QUANDO alertar (máquina de estados pura)
├── popup.py              # desenha o popup (GTK4 + libadwaita)
├── x11_positioning.py    # ancora o popup na tela via XWayland
├── sound.py               # toca o som do alerta (libcanberra)
├── config.py              # carrega config.toml
└── app.py                 # liga tudo num processo/loop GLib só
```

Rodar via XWayland (`GDK_BACKEND=x11`, setado automaticamente em
`popup.py`/`app.py`) é necessário porque o GTK4 não expõe nenhuma API de
posicionamento absoluto de janela em Wayland nativo — ver
`spikes/RESULTS.md` pro raciocínio completo.

## Status

- [x] Fase 0 — spike de posicionamento de janela
- [x] Fase 1 — leitor de bateria (UPower/DBus)
- [x] Fase 2 — motor de regras + config.toml
- [x] Fase 3 — popup real (GTK4 + libadwaita), 3 estilos (aviso/urgência/sucesso)
- [x] Fase 4 — integração num processo só
- [ ] Ícone de bandeja — **adiado**: `AppIndicator3` (a lib padrão do Ubuntu)
      é GTK3, e o PyGObject não permite carregar GTK3 e GTK4 no mesmo
      processo. Pra resolver direito precisa de um processo auxiliar
      (GTK3 + AppIndicator3 conversando por D-Bus com o processo principal)
      ou implementar `StatusNotifierItem` na mão via D-Bus puro. Fica pro
      backlog.
- [x] Fase 5 — autostart via `systemd --user` (`scripts/install.sh`)

## Instalar como serviço (autostart)

```bash
scripts/install.sh
systemctl --user status battery-notifier
journalctl --user -u battery-notifier -f
```

Roda direto desta pasta — depois de editar o código, `systemctl --user
restart battery-notifier` já aplica. Pra desinstalar: `scripts/uninstall.sh`
(para o serviço, desabilita e remove o unit — não mexe no código nem em
`~/.config/battery-notifier/config.toml`).
