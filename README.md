# ClipRo

ClipRo este o aplicație locală care transformă linkuri YouTube în clipuri verticale 9:16, cu subtitrări sincronizate, stiluri editabile și coperți generate local.

Capturi reale din aplicația ClipRo; coperta a fost generată local dintr-un clip demonstrativ, fără materiale personale.

| Ecranul aplicației | Copertă generată de ClipRo |
| --- | --- |
| ![Ecranul principal ClipRo](docs/images/clipro-home-real.jpg) | ![Copertă demonstrativă generată de ClipRo](docs/images/clipro-cover-demo.jpg) |

## Funcții

- Găsește momente scurte dintr-un video și exportă clipuri 1080 × 1920.
- Folosește subtitrări YouTube sau transcrie local cu Whisper; poți edita și stilul subtitrării.
- Creează coperți pe baza unui cadru din clip, cu text propus local de Ollama.
- Descarcă MP4-urile și un ZIP cu materiale pentru postare.
- Opțional, trimite clipurile la Postiz pentru programare sau publicare.

ClipRo este un instrument local. Tu alegi materialul sursă și răspunzi de drepturile și permisiunile necesare pentru folosirea și publicarea lui.

## Cerințe

- Windows 10/11, PowerShell
- [Python 3.11](https://www.python.org/downloads/windows/)
- [Node.js LTS](https://nodejs.org/en/download) și npm
- [FFmpeg](https://ffmpeg.org/download.html) și FFprobe disponibile în PATH

Whisper descarcă modelul ales la prima transcriere (implicit small, aproximativ 500 MB). Coperțile cu titlu generat necesită Ollama și modelul qwen2.5:3b. Coperta folosește un cadru din clip; nu este generator text-to-image.

## Instalare pe Windows

1. Instalează Python 3.11, Node.js LTS și FFmpeg. Deschide un PowerShell nou și verifică comenzile ffmpeg -version și ffprobe -version.
2. Descarcă ZIP-ul din GitHub și extrage-l, sau clonează depozitul.
3. În folderul proiectului rulează:

    .\setup-clipro.ps1

Scriptul pregătește mediul Python, instalează pachetele și construiește interfața. Prima instalare poate dura câteva minute.

4. Pornește aplicația:

    .\start-clipro.ps1

5. Deschide http://127.0.0.1:7777.

## Instalare manuală

    py -3.11 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    cd frontend
    npm ci
    npm run build
    cd ..
    .\start-clipro.ps1

Dacă Windows blochează scripturile, rulează în acea fereastră Set-ExecutionPolicy -Scope Process Bypass. Nu schimba permanent politica sistemului.

## macOS și Linux

Scriptul de instalare automată este pentru Windows. Pe macOS/Linux instalează Python 3.11, Node.js LTS, FFmpeg și FFprobe din managerul de pachete al sistemului, apoi rulează din folderul proiectului:

    python3.11 -m venv .venv
    . .venv/bin/activate
    python -m pip install -r requirements.txt
    cd frontend && npm ci && npm run build
    cd .. && python -m uvicorn backend.main:app --host 127.0.0.1 --port 7777

Deschide http://127.0.0.1:7777. Păstrează procesul pornit cât timp folosești aplicația.
## Subtitrări

Alege opțiunea din setările jobului:

- Automat: încearcă subtitrările YouTube și folosește Whisper local dacă pista lipsește.
- Din sursa YouTube: folosește timpii pistei disponibile și o traduce când e nevoie; nu pornește Whisper dacă pista lipsește.
- Whisper local: transcrie audio cu modelul ales local.

Sincronizarea depinde de calitatea pistei sursă sau a transcrierii. Poți regla subtitrările și stilul după generare înainte de exportul final.

## Coperți locale

Instalează Ollama de la ollama.com și descarcă modelul:

    ollama pull qwen2.5:3b

Pornește Ollama înainte de a cere o copertă. Imaginea folosește un cadru selectat din clip, iar titlul este propus de modelul local.

## Confidențialitate și date

- Interfața ascultă implicit numai pe 127.0.0.1.
- Video-urile, subtitrările, clipurile randate, setările și exporturile se păstrează local în data/.
- Ștergerea folderului data/ elimină joburile și fișierele locale.
- Descărcarea video-ului folosește yt-dlp și YouTube; respectă termenii serviciilor și legea aplicabilă.
- Pentru selecția momentelor și unele traduceri/sugestii text, aplicația poate trimite text la Pollinations. Revizuiește politica serviciului înainte de a folosi material sensibil.
- Transcrierea Whisper și generarea de titlu pentru copertă se fac pe calculatorul tău.

## Postiz

Ghidul pentru Postiz Cloud și instalarea separată cu Docker este în postiz/README.md. Configurația self-hosted folosește postiz/.env.example; copiază-l în .env și înlocuiește secretele înainte de pornire. Nu încărca niciodată .env sau chei API.

## API local

FastAPI documentează endpointurile la http://127.0.0.1:7777/docs. Rutele principale: POST /api/jobs, GET /api/jobs/{id}, GET /api/styles și GET /api/jobs/{id}/clips/{clip}.

## Probleme frecvente

- FFmpeg indisponibil: instalează FFmpeg și verifică ffmpeg și ffprobe într-un PowerShell nou.
- yt-dlp nu extrage YouTube: actualizează pachetele; YouTube își schimbă frecvent sistemele; păstrează Node.js instalat, fiindcă yt-dlp îl folosește ca runtime JavaScript.
- Prima transcriere este lentă: Whisper descarcă modelul implicit la prima utilizare.
- Coperta nu apare: pornește Ollama și rulează ollama pull qwen2.5:3b.
- Postiz nu pornește: verifică Docker Desktop, secretele din postiz/.env și portul 4007.

## Licență și credite

Codul ClipRo este oferit sub licența MIT; vezi LICENSE. Componentele terțe și fonturile au licențe proprii, enumerate în THIRD_PARTY_NOTICES.md. Postiz este separat și are licență AGPL-3.0.

Coperta de mai jos este o ilustrație de exemplu; aplicația folosește un cadru din propriul tău video.

![Exemplu abstract de copertă verticală](docs/images/cover-example.svg)
