# 📄✨ Flyer Analyzer 3000 Deluxe Pro Max Ultra™ ✨📄

> Weil normale Flyer natürlich **viel zu unstrukturiert** sind.

![Status: irgendwie funktioniert](https://img.shields.io/badge/status-irgendwie%20funktioniert-green)
![Output: JSON](https://img.shields.io/badge/output-JSON-blue)
![Bugs: bestimmt](https://img.shields.io/badge/bugs-bestimmt-red)
![Powered by: Kaffee](https://img.shields.io/badge/powered%20by-Kaffee-brown)
![Enterprise: nein](https://img.shields.io/badge/enterprise-nein-purple)

![Unser leitendes Lama beim hochprofessionellen Soundcheck](docs/assets/lama-soundcheck.svg)

---

## Veranstaltungsbanner mit NuExtract 3

Die Anwendung liest Konzert-, Party-, Festival- und Tourposter mit
**`numind/NuExtract3-mlx-4bits`**. MLX läuft auf dem Mac mit Apple Silicon;
FastAPI und die Weboberfläche laufen im Docker-Container. Reasoning ist
standardmäßig aktiviert. Ollama wird nicht mehr benötigt; der Projektordner
heißt weiterhin `ollama`.

Bild hochladen, JSON prüfen, kopieren oder speichern. Die Weitergabe an ein
konfiguriertes Backend erfolgt nur über den entsprechenden Button.

## Starten

Voraussetzungen: macOS auf Apple Silicon, Python 3.12, Docker Desktop und das
lokal heruntergeladene Modell. Im Projektordner:

```bash
# Terminal 1: nativer MLX-Dienst
sh scripts/start-mlx.sh
```

Das Skript nutzt `MLX_PYTHON`, falls gesetzt, ansonsten zuerst die vorhandene
Umgebung `~/nuextract-env/bin/python`, danach `.venv-mlx/bin/python`.

```bash
# Terminal 2: Weboberfläche
docker compose up -d --build
```

Danach [localhost:8000](http://localhost:8000) öffnen. Der native Dienst muss
parallel laufen. Das Modell wird bei der ersten Analyse geladen und bleibt
anschließend im Speicher. Docker-Neustarts starten den MLX-Dienst nicht mit.

Falls noch keine MLX-Umgebung vorhanden ist, einmalig einrichten:

```bash
python3.12 -m venv .venv-mlx
.venv-mlx/bin/python -m pip install -r requirements-mlx.txt
.venv-mlx/bin/hf download numind/NuExtract3-mlx-4bits \
  --include '*.json' '*.jinja' '*.safetensors'
MLX_PYTHON="$PWD/.venv-mlx/bin/python" sh scripts/start-mlx.sh
```

Der Dienst lädt nur benötigte Dateien aus dem lokalen Hugging-Face-Cache;
während einer Analyse werden keine Modelldateien heruntergeladen. MLX wird
nicht im Linux-Container installiert, da die Berechnung Metal auf dem Mac nutzt.

Zum Beenden: `docker compose down` und im MLX-Terminal `Ctrl+C`.

### Alternative ohne Mac: alles in Docker (Windows/Linux, CPU)

[`compose.gguf.yaml`](compose.gguf.yaml) startet dasselbe Modell als offizielle
GGUF-Variante [`numind/NuExtract3-GGUF`](https://huggingface.co/numind/NuExtract3-GGUF)
in `llama-server`. Der Dienst `model-bridge` ([`app/llama_server.py`](app/llama_server.py))
bietet denselben `/extract`-Endpunkt wie der MLX-Dienst; die Web-App bleibt unverändert.

Modell einmalig nach `models/` laden (ca. 3,4 GB, nicht im Git):

```bash
mkdir -p models && cd models
curl -fLC - -O https://huggingface.co/numind/NuExtract3-GGUF/resolve/main/NuExtract3-Q4_K_M.gguf
curl -fLC - -O https://huggingface.co/numind/NuExtract3-GGUF/resolve/main/mmproj-NuExtract3-BF16.gguf
cd ..
docker compose -f compose.gguf.yaml up -d --build
```

Danach [localhost:8000](http://localhost:8000) öffnen. Das Laden des Modells dauert
etwa eine halbe Minute (`docker compose -f compose.gguf.yaml logs -f llama`). Auf der CPU
dauert eine Analyse mit Reasoning mehrere Minuten; `MLX_ENABLE_THINKING=false` in `.env`
macht sie deutlich schneller. Das Reasoning-Budget gilt hier für den ganzen `llama-server`
(`--reasoning-budget`), nicht pro Anfrage. „Ans Backend senden“ geht standardmäßig an
`POST /api/events/import` des Backends aus der `compose.yaml` im Hauptordner (Port 8081);
das Backend übersetzt das Poster-Format und speichert es. Die `MLX_*`-Namen der Variablen bleiben aus
Kompatibilitätsgründen gleich. Beenden: `docker compose -f compose.gguf.yaml down`.

## JSON-Vorlagen und unsichere Angaben

Ohne eigene Vorlage liefert jede Analyse genau **ein JSON-Objekt** mit diesen Feldern:
`name`, `type`, `events`, `artists`, `tickets`, `organizer`, `ageRestriction`,
`description`, `website`, `socials` und `extraInfo`.

- `type` ist `FESTIVAL`, `CONCERT`, `TOUR` oder `OTHER`. Bei unklarer Art gilt `OTHER`.
- Jeder Tour-Stopp steht einzeln in `events`, mit `date.start`, `date.end`,
  `date.doorsOpen` und `location.venue`, `location.city`, `location.country`.
  Mehrere Termine am gleichen Ort bleiben separate Einträge.
- Datum und Ort werden nur bei eindeutiger Zuordnung zusammengeführt. Termine
  ohne Ort und Orte ohne Datum bleiben als eigene Einträge mit leeren Feldern erhalten.
- Ein mehrtägiges Festival am selben Ort kann einen Eintrag mit Start- und Enddatum haben.
- Fehlende oder unsichere Angaben werden zu `""`, `false` oder `[]`, niemals `null`.
  Auch ohne erkannte Daten bleibt das vollständige Objekt erhalten, mit `events: []`.
- Datumsangaben werden möglichst als `YYYY-MM-DD` ausgegeben. Ohne sichtbares Jahr
  bleibt ein sicher lesbares Teildatum im gedruckten Format; es wird kein Jahr ergänzt.
  Einlasszeiten verwenden `HH:mm`. Weitere Uhrzeiten stehen mit Terminbezug in `extraInfo`.
- `artists` enthält je Künstler `name` und `genre`; Genres werden nur übernommen,
  wenn sie angegeben sind. Aus Städten werden keine Länder abgeleitet.
- `tickets` enthält `price` als String, `currency`, `presale` als Boolean und `url`.
  `presale` wird nur bei eindeutig angegebenem Vorverkauf `true`.
- Veranstalter, Altersregeln, Websites und Socials werden nur aus sichtbaren Angaben
  übernommen. Links werden nicht aus Namen oder Handles erzeugt.
- `description` fasst ausschließlich erkannte Fakten kurz zusammen. `extraInfo`
  enthält sonstige Angaben wie Camping, VIP, Afterparty oder Shuttle.

Beispiele: [Festival](example-analysis.json), [Tour](tests/fixtures/tour.json).
Das [JSON-Schema](analysis.schema.json) beschreibt das Standardformat.

Unter **„Eigene JSON-Vorlage“** lassen sich Felder, verschachtelte Objekte,
Listen und Auswahllisten frei definieren. Beispiel für eine kompakte Tourvorlage:

```json
{
  "tourTitle": "verbatim-string",
  "artists": ["verbatim-string"],
  "shows": [
    {
      "date": "date",
      "city": "verbatim-string",
      "venue": "verbatim-string",
      "time": "time",
      "price": "number"
    }
  ]
}
```

Die Werte der Vorlage sind **Typen, keine Beispieldaten**. `verbatim-string`
fordert den Wortlaut an, `number` eine Zahl, `date` ein Datum. Weitere Typen:
`string`, `integer`, `boolean`, `time`, `date-time`, `email-address` und andere
[NuExtract-Typen](https://huggingface.co/numind/NuExtract3/blob/main/TYPES.md).
Eine Liste enthält genau eine Elementvorlage. Eine Auswahl ist beispielsweise
`["Vorverkauf", "Abendkasse"]`, eine Mehrfachauswahl `[["Rock", "Pop"]]`.
Auch Auswahlwerte dürfen unbekannt bleiben.

Die Form einer eigenen Vorlage bleibt erhalten; ein Array mit einem Ergebnis
bleibt ein Array. Eigene Vorlagen verwenden weiterhin `null` für unbekannte Werte
und `[]` für fehlende Listen. Nur die unveränderte Standard-Event-Vorlage erhält
die Event-Validierung und die Leerwerte des obigen Formats. Eigene Vorlagen werden
auf Felder, Struktur und Grundtypen geprüft. Sie sind kein JSON Schema.
Maximal 50.000 Zeichen und 20 Verschachtelungsebenen pro Vorlage.

Die Prompts verlangen ausschließlich belegte Informationen. Das verhindert
Halluzinationen nicht garantiert: Lesefehler und falsche Zuordnungen sind weiterhin
möglich. Die Validierung prüft Struktur und beim Standardformat auch Datums- und
Event-Konsistenz, aber nicht, ob jedes Detail tatsächlich im Bild steht.
Das Ergebnis deshalb mit dem Original abgleichen.

## Reasoning und Laufzeit

Die App verwendet NuExtracts native Parameter `mode="structured"`, `template`
und `instructions` sowie `enable_thinking=True`. Das Modell erhält die
Extraktionsvorlage als dafür vorgesehenen Chat-Template-Parameter.
Siehe [Modellkarte](https://huggingface.co/numind/NuExtract3-mlx-4bits) und
[MLX-VLM](https://github.com/Blaizzy/mlx-vlm).

Die lokale Brücke verwendet die Python-API von MLX-VLM, weil der mit Version
0.7.3 gelieferte allgemeine HTTP-Server die NuExtract-Vorlagenparameter nicht
vollständig durchreicht. Sie hält das Modell im Speicher und verarbeitet jeweils
eine Analyse. Weitere parallele Anfragen erhalten HTTP 429.

Der Reasoning-Text wird vor dem JSON-Parsing entfernt und weder in der Oberfläche
noch beim Export oder beim Backend-Versand ausgegeben. Unfertige Denkblöcke,
abgeschnittene Antworten, zusätzliche Felder und ungültiges JSON werden abgelehnt.
Es gibt einen Modellaufruf je Analyse und keine automatischen Reparaturdurchläufe.
Reasoning kostet zusätzliche Rechenzeit; kleinere Vorlagen reduzieren die Ausgabe.

Dein direkter CLI-Aufruf mit Bild und Reasoning lautet beispielsweise:

```bash
~/nuextract-env/bin/mlx_vlm.generate \
  --model numind/NuExtract3-mlx-4bits \
  --image 'Bsp Poster/testposter_1.jpg' \
  --prompt 'Extrahiere den Inhalt dieses Dokuments.' \
  --enable-thinking --thinking-budget 2048 --max-tokens 16384
```

Dieser allgemeine CLI-Aufruf verwendet noch nicht die Event-Vorlage der App.
Die Web-App übergibt zusätzlich die native Strukturvorlage und Extraktionsregeln.

## Konfiguration

[`.env.example`](.env.example) kann als `.env` kopiert werden. Compose liest diese
Datei; danach `docker compose up -d --build` ausführen. Alte `OLLAMA_*`-Variablen
werden nicht mehr ausgewertet. `/health` zeigt Modell und Reasoning-Konfiguration.

| Einstellung | Standard | Bedeutung |
| --- | --- | --- |
| `MLX_BASE_URL` | `http://host.docker.internal:8081` in Docker | Nativer MLX-Dienst |
| `MLX_MODEL` | `numind/NuExtract3-mlx-4bits` | Erwartetes Modell |
| `MLX_ENABLE_THINKING` | `true` | Reasoning aktivieren |
| `MLX_THINKING_BUDGET` | `2048` | Budget für Reasoning |
| `MLX_MAX_TOKENS` | `16384` | Gesamte Generierung einschließlich Reasoning |
| `MLX_TIMEOUT_SECONDS` | `600` | Zeitlimit in Sekunden |
| `MLX_TEMPERATURE` | `0.2` | Sampling-Temperatur |
| `IMAGE_MAX_EDGE` | `1280` | Längste Bildkante vor der Analyse |
| `MAX_UPLOAD_MB` | `10` | Upload-Limit in MiB |
| `BACKEND_URL` | leer | Vollständiger Ziel-POST-Endpunkt |
| `BACKEND_TOKEN` | leer | Optionales Bearer-Token nur für das Backend |
| `BACKEND_TIMEOUT_SECONDS` | `30` | Backend-Zeitlimit |
| `CORS_ORIGINS` | leer | Erlaubte zusätzliche Browser-Origins |

Bilder: JPEG, PNG oder WebP, nicht animiert, höchstens 20 Megapixel. Die App
korrigiert die EXIF-Ausrichtung, verkleinert proportional und überträgt JPEG mit
Qualität 90. Für kleine Schrift kann `IMAGE_MAX_EDGE=1920` helfen; dies erhöht
den Rechenaufwand. Lange Touren benötigen mehr Ausgabe-Tokens und Laufzeit.

Das Host-Skript liest `.env` nicht ein. Bei einem Modellwechsel `MLX_MODEL` auch
im Terminal des MLX-Dienstes setzen. Für ein anderes Generierungszeitlimit dort
`MLX_TIMEOUT_SECONDS` setzen. Die übrigen Generierungsoptionen werden pro Anfrage
von der Web-App übertragen. `MLX_HOST` und `MLX_PORT` steuern die Bindung des
Host-Dienstes (Standard `127.0.0.1:8081`).

## API

[Interaktive API-Dokumentation](http://localhost:8000/docs).

```bash
# Standard-Event-Vorlage
curl --fail-with-body http://localhost:8000/api/analyze \
  -F 'file=@Bsp Poster/testposter_1.jpg'

# Eigene Vorlage
curl --fail-with-body http://localhost:8000/api/analyze \
  -F 'file=@Bsp Poster/testposter_1.jpg' \
  -F 'template={"title":"verbatim-string","date":"date"}'
```

`GET /api/template` liefert die Standardvorlage und unterstützte Grundtypen.
`POST /api/forward` sendet das angezeigte JSON unverändert in einem POST an
`BACKEND_URL`. Das Backend muss das neue Poster-Objekt mit `events` und gegebenenfalls eigene Vorlagen unterstützen.
Leere Ergebnisse werden nicht verschickt; es gibt keine automatischen Wiederholungen.

## Fehlerbehebung und Tests

- **MLX nicht erreichbar:** `sh scripts/start-mlx.sh` auf dem Mac starten und
  `MLX_BASE_URL` kontrollieren. `curl http://127.0.0.1:8081/health` prüft den Dienst,
  lädt aber das Modell noch nicht.
- **Modell kann nicht geladen werden:** Die benötigten Dateien mit dem obigen
  `hf download` vervollständigen und `requirements-mlx.txt` in der richtigen Umgebung installieren.
- **Zeitlimit oder abgeschnittene Antwort:** Vorlage verkleinern oder passende
  Token-/Zeitlimits erhöhen. Teilantworten werden nicht als vollständige Ergebnisse übernommen.
- **Port 8081 belegt:** `MLX_PORT` beim Host-Start und `MLX_BASE_URL` in Compose anpassen.

Tests laufen ohne Modell, Metal oder Netzwerk:

```bash
docker compose run --build --rm --no-deps concert-ai python -m unittest discover -s tests -v
```

Die Tests decken native Vorlagenübergabe, Reasoning, Tourstopps, leere Angaben,
Schema-Validierung, Bildvorbereitung, eigene Vorlagen und Backend-Weitergabe ab.
Sie können die inhaltliche Genauigkeit eines echten Modellaufrufs nicht beweisen.
