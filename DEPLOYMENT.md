# Deployment auf einem Linux-Server

Diese Anleitung bringt Frontend, Backend und Flyer-Analyser mit Docker auf einen Linux-Server.
Am Ende gibt es zwei Adressen, beide mit HTTPS:

| Adresse                          | Was                                         | Zugriff                 |
| -------------------------------- | ------------------------------------------- | ----------------------- |
| `https://events.example.de`      | Webseite mit Event-Liste (Frontend + API)   | öffentlich, nur lesen   |
| `https://flyer.events.example.de`| Flyer-Analyser zum Importieren neuer Events | mit Benutzer + Passwort |

Alle Dateien dafür liegen im Ordner [`deploy/`](deploy/).

## So ist es aufgebaut

```text
Internet ──► Caddy :80/:443 (HTTPS)
               ├── DOMAIN        ──► frontend (nginx) ──/api──► backend ──► SQLite (Volume)
               └── FLYER_DOMAIN  ──► flyer-analyser (KI-Modell + Weboberfläche)
                   (Passwort)          └── "Ans Backend senden" ──► backend (intern)
```

- Nur **Caddy** ist von außen erreichbar. Caddy holt die HTTPS-Zertifikate automatisch von
  Let's Encrypt und leitet die Anfragen an die anderen Container weiter.
- Backend, Modell und Analyser haben **keine offenen Ports**. Sie sprechen nur im internen
  Docker-Netz miteinander.
- Das Backend hat noch keine Anmeldung. Deshalb lässt Caddy von außen nur **lesende**
  API-Aufrufe (`GET`) durch. Neue Events kommen über den Flyer-Analyser, der intern direkt
  mit dem Backend spricht.

## 1. Voraussetzungen

**Server**

- Linux mit Docker, z. B. Ubuntu 24.04 LTS oder Debian 12 (getestet mit x86_64/amd64).
- Mit Flyer-Analyser: mindestens **8 GB RAM** und **4 CPU-Kerne**. Das Modell allein belegt
  etwa 4,2 GB RAM. Ohne Analyser reichen 2 GB RAM.
- Etwa **20 GB freier Speicher** (Docker-Images + 3,4 GB Modell).
- Root-Zugang oder ein Benutzer mit `sudo`.

**Domain**

Zwei DNS-Einträge (Typ `A`), die auf die öffentliche IP des Servers zeigen, z. B.:

```text
events.example.de        A   203.0.113.10
flyer.events.example.de  A   203.0.113.10
```

Ohne eigene Domain geht [sslip.io](https://sslip.io): `203-0-113-10.sslip.io` und
`flyer.203-0-113-10.sslip.io` zeigen automatisch auf die IP `203.0.113.10`.
Dafür muss man keinen DNS-Eintrag anlegen.

## 2. Server vorbereiten

Per SSH auf den Server verbinden, dann Docker installieren:

```sh
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER     # Docker ohne sudo nutzen
sudo systemctl enable --now docker
```

Danach einmal ab- und wieder anmelden, damit die Gruppe `docker` aktiv wird.
Test: `docker run --rm hello-world`.

Firewall öffnen (falls `ufw` aktiv ist):

```sh
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw enable
```

Läuft auf dem Server schon ein Webserver (Apache, nginx) auf Port 80/443, muss dieser
gestoppt werden: z. B. `sudo systemctl disable --now apache2`.

## 3. Projekt auf den Server holen

```sh
cd ~
git clone https://github.com/LeonIsenburg/SchulprojektKanders.git
cd SchulprojektKanders
```

Ist das Repository privat, fragt Git nach Benutzername und Passwort. Als Passwort ein
GitHub-[Personal Access Token](https://github.com/settings/tokens) mit Leserechten verwenden.

## 4. KI-Modell herunterladen (nur mit Flyer-Analyser)

Das Modell ist nicht im Git (ca. 3,4 GB):

```sh
mkdir -p OllamaFlyerAnalyser/models
cd OllamaFlyerAnalyser/models
curl -fLC - -O https://huggingface.co/numind/NuExtract3-GGUF/resolve/main/NuExtract3-Q4_K_M.gguf
curl -fLC - -O https://huggingface.co/numind/NuExtract3-GGUF/resolve/main/mmproj-NuExtract3-BF16.gguf
cd ../..
```

Bricht der Download ab, denselben Befehl erneut ausführen: `-C -` setzt ihn fort.

## 5. Konfiguration anlegen

```sh
cd deploy
cp .env.example .env
```

Passwort-Hash für den Flyer-Analyser erzeugen (Passwort selbst wählen):

```sh
docker run --rm caddy:2 caddy hash-password --plaintext 'MeinSicheresPasswort'
```

Dann `.env` bearbeiten (`nano .env`):

```ini
DOMAIN=events.example.de
FLYER_DOMAIN=flyer.events.example.de
FLYER_USER=team
FLYER_PASSWORD_HASH='$2a$14$....der.ausgegebene.Hash....'
COMPOSE_PROFILES=flyer
```

- Den Hash **in einfache Anführungszeichen** setzen, weil er `$`-Zeichen enthält.
- Ohne Flyer-Analyser die Zeile `COMPOSE_PROFILES=flyer` löschen. `FLYER_PASSWORD_HASH`
  muss trotzdem gesetzt sein, sonst startet Caddy nicht.

## 6. Starten

Im Ordner `deploy`:

```sh
docker compose up -d --build
```

Der erste Start dauert einige Minuten, weil die Images auf dem Server gebaut werden.
Danach:

```sh
docker compose ps                 # alle Container "Up", flyer-analyser "healthy"
docker compose logs -f caddy      # zeigt, ob die Zertifikate geholt wurden
```

Der `flyer-analyser` braucht nach dem Start etwa eine Minute, bis das Modell geladen ist.

## 7. Prüfen

```sh
curl https://events.example.de/api/events                          # JSON-Liste (anfangs [])
curl -u team:MeinSicheresPasswort https://flyer.events.example.de/health
```

Im Browser:

1. `https://flyer.events.example.de` öffnen und mit `team` und dem Passwort anmelden.
2. Ein Poster hochladen (Beispiele in `OllamaFlyerAnalyser/Bsp Poster/`) und analysieren.
   Auf der CPU dauert das **1–4 Minuten**.
3. Ergebnis prüfen und **„Ans Backend senden“** klicken.
4. `https://events.example.de` öffnen: Das Event steht in der Liste.

Die Datenbank ist beim ersten Start leer. Die Daten aus der Entwicklung (`Backend/app.db`
bzw. dem lokalen Docker-Volume) werden nicht mitgenommen.

## Neue Version einspielen

```sh
cd ~/SchulprojektKanders
git pull
cd deploy
docker compose up -d --build
docker image prune -f             # alte Images aufräumen
```

Die Datenbank bleibt dabei erhalten. Neue EF-Core-Migrationen wendet das Backend beim
Start automatisch an.

## Backup der Datenbank

Die SQLite-Datenbank liegt im Docker-Volume `kanders_appdb-data`. Backup (im Ordner `deploy`):

```sh
mkdir -p ~/backups
docker compose stop backend
docker run --rm -v kanders_appdb-data:/data -v ~/backups:/backup alpine \
  tar czf /backup/appdb-$(date +%F).tar.gz -C /data .
docker compose start backend
```

Wiederherstellen (Datum anpassen):

```sh
docker compose stop backend
docker run --rm -v kanders_appdb-data:/data -v ~/backups:/backup alpine \
  sh -c 'rm -f /data/* && tar xzf /backup/appdb-2026-12-11.tar.gz -C /data'
docker compose start backend
```

## Wichtige Befehle

| Was                       | Befehl (im Ordner `deploy`)        |
| ------------------------- | ---------------------------------- |
| Status                    | `docker compose ps`                |
| Logs eines Dienstes       | `docker compose logs -f backend`   |
| Alles neu starten         | `docker compose restart`           |
| Alles stoppen             | `docker compose down`              |
| Stoppen **und Daten löschen** | `docker compose down -v` ⚠️ löscht alle Events und Zertifikate |

Die Container starten nach einem Server-Neustart von selbst (`restart: unless-stopped`).

## Häufige Probleme

- **Keine HTTPS-Verbindung / Zertifikatsfehler:** `docker compose logs caddy` ansehen.
  Fast immer zeigt der DNS-Eintrag noch nicht auf den Server (prüfen mit
  `nslookup events.example.de`) oder Port 80/443 ist in der Firewall bzw. beim Hoster gesperrt.
  Nach der Korrektur `docker compose restart caddy`.
- **`port is already allocated` beim Start:** Ein anderer Webserver belegt Port 80/443
  (siehe Schritt 2).
- **Flyer-Seite zeigt „502“:** Der Analyser läuft nicht. Ist `COMPOSE_PROFILES=flyer` in
  der `.env` gesetzt? Ist `flyer-analyser` schon `healthy`? Liegen die Modelldateien in
  `OllamaFlyerAnalyser/models/`?
- **`flyer-analyser` startet immer wieder neu:** Fehlende Modelldateien oder zu wenig RAM. `docker compose logs flyer-analyser` und
  `free -h` prüfen.
- **„Ans Backend senden“ schlägt fehl:** `docker compose logs backend` ansehen.
- **Im Frontend Events anlegen/löschen gibt 403:** Das ist Absicht (siehe oben). Erst wenn
  das Backend eine Anmeldung hat, den `@write`-Block in [`deploy/Caddyfile`](deploy/Caddyfile)
  entfernen.

## Was in `deploy/` liegt

| Datei          | Inhalt                                                              |
| -------------- | ------------------------------------------------------------------- |
| `compose.yaml` | Alle Container fürs Produktivsystem (Backend im `Production`-Modus, ohne Swagger) |
| `Caddyfile`    | HTTPS, Weiterleitungen, Schreibschutz der API, Passwort für den Analyser |
| `.env.example` | Vorlage für `.env` (Domains, Passwort, Analyser an/aus)             |
