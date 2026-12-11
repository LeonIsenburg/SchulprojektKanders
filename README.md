# SchulprojektKanders

## Projektstruktur

| Ordner            | Inhalt                                                        |
| ----------------- | ------------------------------------------------------------- |
| `Backend/`        | ASP.NET Core Web API (.NET 10, EF Core, SQLite)               |
| `Frontend/`       | Vue 3 + Vite                                                  |
| `OllamaFlyerAnalyser/` | Flyer-/Poster-Analyse mit KI (FastAPI + NuExtract3), eigene Weboberfläche |
| `deploy/`         | Produktiv-Setup für einen Linux-Server, siehe [DEPLOYMENT.md](DEPLOYMENT.md) |
| `AppHost/`        | .NET Aspire: startet Backend, Frontend und Datenbank zusammen |
| `ServiceDefaults/`| Gemeinsame Aspire-Einstellungen (Logging, Tracing, Health-Checks) |

## Voraussetzungen

- .NET SDK 10
- Node.js 22.18+ oder 24.12+
- Docker Desktop (nur für den Docker-Export)
- Aspire-CLI: `dotnet tool install -g Aspire.Cli`
- Einmalig: `dotnet dev-certs https --trust`

## Starten mit Aspire (Entwicklung)

```sh
aspire run
```

oder in VS Code mit **F5** und der Startkonfiguration **„Aspire (Backend + Frontend + DB)“**.
Das Dashboard öffnet sich dann automatisch im Browser.
Breakpoints im Backend: während Aspire läuft zusätzlich **„Aspire: an Backend anhängen“** starten
und den Prozess `Backend.exe` auswählen.

Wichtig:
- Vorher eine laufende Backend-Debug-Session beenden (sonst ist Port 5284 belegt und `Backend.dll` gesperrt).
- Das Dashboard nur über den Link **mit `?t=...`** aus dem Terminal öffnen – das ist der Login-Token.
  Ohne Token landet man auf der Login-Seite.
- Beenden mit `Strg+C` bzw. `aspire stop`.

Im Dashboard siehst du alle Ressourcen, ihre URLs, Logs und Traces:

- `appdb` – SQLite-Datenbank (`Backend/app.db`)
- `backend` – Web API
- `frontend` – Vite-Dev-Server; Aufrufe von `/api/...` werden an das Backend weitergeleitet

Das Backend lässt sich weiterhin auch alleine starten (`dotnet run --project Backend`).

## Starten mit Docker

```sh
aspire deploy
```

Baut die Images und startet alles per Docker Compose:

- Frontend: http://localhost:8080 (leitet `/api/...` an das Backend weiter)
- Backend: http://localhost:8081
- Die Datenbank liegt im Docker-Volume `appdb-data` und bleibt bei Neustarts erhalten.

Nur die Compose-Dateien erzeugen, ohne zu starten: `aspire publish` (Ausgabe in `aspire-output/`).

## Frontend, Backend und Flyer-Analyser mit Docker Compose starten

Dieser Abschnitt ist für den eigenen Rechner. Für einen Server mit Domain und HTTPS
siehe [DEPLOYMENT.md](DEPLOYMENT.md).

Voraussetzung ist nur **Docker Desktop**. .NET, Node und Python braucht man dafür nicht.

Die [`compose.yaml`](compose.yaml) im Hauptordner startet **drei Container** in einem
gemeinsamen Docker-Netzwerk `kanders`:

| Container        | URL                              | Inhalt                                              |
| ---------------- | -------------------------------- | --------------------------------------------------- |
| `frontend`       | http://localhost:8080            | Vue-App, ausgeliefert von nginx                     |
| `backend`        | http://localhost:8081/api/events | ASP.NET-API + SQLite, Swagger: http://localhost:8081/swagger |
| `flyer-analyser` | http://localhost:8000            | KI-Modell (llama.cpp), Bridge und Weboberfläche     |

So hängen sie zusammen:

```text
                     Docker-Netzwerk "kanders"
Browser ──► frontend :8080 ──/api/...──► backend:8080 ──► SQLite (Volume appdb-data)
                                            ▲
Browser ──► flyer-analyser :8000 ───────────┘  "Ans Backend senden"
                                               POST http://backend:8080/api/events/import
```

Im Netzwerk erreichen sich die Container über ihren Namen (`http://backend:8080`).
Die Ports 8080/8081/8000 sind nur für den Zugriff vom eigenen Rechner aus nötig.

### 1. Einmalig: KI-Modell herunterladen

Das Modell (ca. 3,4 GB) ist nicht im Git und muss nach `OllamaFlyerAnalyser/models/`:

```sh
cd OllamaFlyerAnalyser
mkdir -p models && cd models
curl -fLC - -O https://huggingface.co/numind/NuExtract3-GGUF/resolve/main/NuExtract3-Q4_K_M.gguf
curl -fLC - -O https://huggingface.co/numind/NuExtract3-GGUF/resolve/main/mmproj-NuExtract3-BF16.gguf
cd ../..
```

### 2. Alles starten

Im Hauptordner:

```sh
docker compose up -d --build
```

- Der erste Start dauert einige Minuten, weil die Images gebaut werden.
- Der Flyer-Analyser braucht danach noch etwa eine Minute, bis das Modell geladen ist.
  `docker compose ps` zeigt dann `flyer-analyser ... (healthy)`.
- Das Backend wendet beim Start die EF-Core-Migrationen an. Die Datenbank liegt im Volume
  `schulprojektkanders_appdb-data` und bleibt bei Neustarts erhalten. Die lokale Datei
  `Backend/app.db` wird nicht übernommen.

Nur Frontend und Backend, ohne Analyser (z. B. wenn das Modell fehlt oder der RAM knapp ist):

```sh
docker compose up -d --build frontend backend
```

### 3. Benutzen

1. http://localhost:8000 öffnen und ein Poster hochladen (Beispiele in `OllamaFlyerAnalyser/Bsp Poster/`).
   Auf der CPU dauert eine Analyse 1–4 Minuten.
2. Ergebnis prüfen und **„Ans Backend senden“** klicken.
3. http://localhost:8080 öffnen: Das Event steht in der Liste.

### Prüfen, ob alles miteinander spricht

```sh
docker compose ps                          # alle drei "Up", flyer-analyser "healthy"
curl http://localhost:8080/api/events      # Frontend → Backend: JSON-Liste der Events
curl http://localhost:8000/health          # Flyer-Analyser: "backend_configured": true
```

### Logs, Stoppen, Neu bauen

```sh
docker compose logs -f flyer-analyser      # bzw. frontend / backend
docker compose down                        # alles stoppen (Daten bleiben erhalten)
docker compose up -d --build               # nach Code-Änderungen neu bauen und starten
```

Datenbank komplett zurücksetzen: `docker compose down -v` (löscht das Volume mit allen Events!).

### Häufige Probleme

- **Port belegt** (`port is already allocated`): Läuft noch `aspire run`, ein Vite-Server
  oder der alte Analyser-Stack (`OllamaFlyerAnalyser/compose.gguf.yaml`)? Diesen zuerst beenden.
- **`flyer-analyser` startet immer wieder neu:** `docker compose logs flyer-analyser` ansehen.
  Meist fehlen die Modelldateien (Meldung `Modelldatei ... fehlt`) oder Docker hat zu wenig
  RAM. Das Modell braucht etwa 4,5 GB, in Docker Desktop unter *Settings → Resources* prüfen.
- **Analyse bricht mit Zeitlimit ab:** Warten, bis `flyer-analyser` `healthy` ist.

**Mac mit Apple Silicon (MLX, schneller als in Docker):** Statt des `flyer-analyser`-Containers
kann das Modell nativ laufen, siehe [`OllamaFlyerAnalyser/README.md`](OllamaFlyerAnalyser/README.md).
Dann hier nur `docker compose up -d --build frontend backend` starten. Weil das Backend Port 8081
belegt, MLX auf einen anderen Port legen (`MLX_PORT=8083 sh scripts/start-mlx.sh`) und in
`OllamaFlyerAnalyser/.env` `MLX_BASE_URL=http://host.docker.internal:8083` sowie
`BACKEND_URL=http://host.docker.internal:8081/api/events/import` eintragen.

### Nur das Frontend lokal mit Vite (ohne Frontend-Container)

Um einen separat gestarteten Vite-Server mit dem Backend-Container zu verbinden,
vor dem Start `BACKEND_URL=http://localhost:8081` setzen. In PowerShell:

```powershell
$env:BACKEND_URL = 'http://localhost:8081'
cd Frontend
npm run dev
```
