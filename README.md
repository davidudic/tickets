# Tickets – testy registrace

Pět testů v Chromiu ověřuje registraci a vstup do simulované fronty.
Jeden případ projde celým formulářem, další čtyři ověřují chyby ve jméně,
adrese, telefonu a e-mailu. Aplikace běží na `127.0.0.1` a používá
[smyšlená data](registration_qa/cases.csv). Nevytváří skutečné účty
ani nerezervuje vstupenky.

## Spuštění

Potřebuješ Python 3.9 nebo novější. Na macOS nebo Linuxu spusť v terminálu následující příkazy.

```sh
git clone https://github.com/davidudic/tickets.git
cd tickets
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r registration_qa/requirements.txt
python -m playwright install chromium
python run.py
```

Na Windows v PowerShellu vytvoř prostředí příkazem `py -m venv .venv`
a aktivuj ho pomocí `.\.venv\Scripts\Activate.ps1`. Pak pokračuj od `python -m pip install`.

Při úspěchu uvidíš `5/5 passed` a cestu k souboru s výsledky v adresáři `runs/`.

## Další možnosti

- `python run.py --workers 4` spustí až čtyři testy současně. Výchozí počet je dva.
- `python run.py --fail-first` při prvním pokusu simuluje výpadek spojení a ověří opakování testu.
- [Podrobný návod](registration_qa/README.md) popisuje postupné spouštění testů a kontrolu lokální proxy.
