# ClipRo

ClipRo este o aplicație locală care transformă linkuri YouTube, Instagram și Facebook în clipuri verticale 9:16, cu subtitrări sincronizate, stiluri editabile și coperți generate local.

Capturi reale din aplicația ClipRo; coperta a fost generată local dintr-un clip demonstrativ, fără materiale personale.

| Ecranul aplicației | Copertă generată de ClipRo |
| --- | --- |
| ![Ecranul principal ClipRo](docs/images/clipro-home-real.jpg) | ![Copertă demonstrativă generată de ClipRo](docs/images/clipro-cover-demo.jpg) |

## Funcții

- Găsește momente scurte dintr-un video și exportă clipuri 1080 × 1920.
- Acceptă linkuri video publice YouTube, Instagram Reels/postări și Facebook Reels/video; dacă platforma blochează preluarea, poți încărca fișierul video.
- Adaugă un hook vizibil în primele 3 secunde; poți modifica textul și alege varianta mare, clasică sau fără hook înainte de re-randare.
- Folosește pista de subtitrare oferită de sursă când este disponibilă sau transcrie local cu Whisper; poți sincroniza cu audio și edita stilul subtitrării.
- Creează coperți pe baza unui cadru din clip, cu text propus local de Ollama.
- Descarcă MP4-urile și un ZIP cu materiale pentru postare.
- În cloud, poți încărca un fișier video de până la 1 GB de pe telefon dacă YouTube blochează descărcarea serverului.
- Opțional, trimite clipurile la Postiz pentru programare sau publicare.

## Exemplu video

[Deschide clipul vertical demonstrativ generat cu ClipRo (MP4)](docs/videos/clipro-demo.mp4). GitHub îl poate previzualiza sau descărca din pagina fișierului.

ClipRo este un instrument local. Tu alegi materialul sursă și răspunzi de drepturile și permisiunile necesare pentru folosirea și publicarea lui.

## Folosește ChatGPT pentru planul clipului

ChatGPT te poate ajuta să alegi momentele, să verifici subtitrarea și să pregătești titlul, descrierea și coperta. ClipRo face efectiv decuparea și randarea pe calculatorul tău. Dacă ChatGPT nu poate deschide linkul video, lipește și transcriptul sau subtitrarea; fără ele, nu îi cere să ghicească replici ori momente.

1. Dă-i lui ChatGPT linkul unui video pe care ai dreptul să-l folosești și publici, plus publicul și platforma dorite.
2. Dacă nu poate analiza video-ul, exportă transcriptul/subtitrarea sau lipește pasajele relevante.
3. Copiază recomandările de momente și textele în ClipRo, introdu linkul sursă și pornește generarea. Verifică rezultatul și sincronizarea înainte să-l publici.

Prompt de copiat în ChatGPT:

```text
Ajută-mă să pregătesc clipuri verticale din materialul de mai jos. Am dreptul să îl folosesc și să îl public.

Link video: [lipește linkul]
Transcript/subtitrare cu timpi (dacă există): [lipește aici]
Public: [descrie publicul]
Platformă: [TikTok / YouTube Shorts / Instagram Reels]
Ton: [educativ / amuzant / energic / calm]
Limba subtitrării: [limba]

Dacă poți analiza linkul, folosește doar ce se vede și se aude efectiv. Dacă nu poți accesa video-ul și nu ți-am dat transcript, spune-mi că ai nevoie de transcript; nu inventa replici, citate sau timestampuri.

Propune până la 3 momente independente, fiecare cu timestamp de început și sfârșit verificabil, prima replică exactă, motivul pentru care funcționează și un titlu scurt. Păstrează contextul și sensul; evită tăieturile care schimbă mesajul. Pentru fiecare moment, scrie o descriere scurtă și 3-5 hashtaguri relevante. Corectează textul subtitrării fără să rescrii replicile. Marchează cu [de verificat] orice cuvânt neclar. Nu promite sincronizare perfectă: indică replicile care trebuie verificate față de audio.

La final, recomandă un stil vizual simplu pentru subtitrări și un titlu de copertă de maximum 5 cuvinte. Răspunde în limba selectată și pune rezultatele într-un tabel.
```

Pentru a recrea și continua dezvoltarea **aplicației ClipRo complete**, folosește ghidul separat: [Recreează ClipRo cu ajutorul ChatGPT](docs/RECREARE_CU_CHATGPT_RO.md). Acesta pornește de la codul publicat aici și include un prompt care îi cere lui ChatGPT să păstreze funcțiile și actualizările existente.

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

## Acces privat de pe telefon

Pentru acces privat de pe telefon fără să lași calculatorul pornit, folosește [ghidul GitHub Codespaces](deploy/codespaces/README.md). Codespaces are o cotă gratuită lunară, se oprește automat și nu funcționează ca server permanent. Pentru acces permanent pe o mașină virtuală, vezi și [ghidul Oracle Always Free](deploy/oracle/README.md).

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

- Automat: încearcă subtitrările incluse în sursă și folosește Whisper local dacă pista lipsește.
- Din sursa video: folosește timpii pistei disponibile și o traduce când e nevoie; nu pornește Whisper dacă pista lipsește.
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
- Preluarea linkurilor folosește yt-dlp; respectă termenii YouTube, Instagram și Facebook, drepturile de autor și legea aplicabilă. Folosește doar videoclipuri la care ai acces și pe care ai permisiunea să le editezi.
- Pentru selecția momentelor și unele traduceri/sugestii text, aplicația poate trimite text la Pollinations. Revizuiește politica serviciului înainte de a folosi material sensibil.
- Transcrierea Whisper și generarea de titlu pentru copertă se fac pe calculatorul tău.

## Postiz

Ghidul pentru Postiz Cloud și instalarea separată cu Docker este în postiz/README.md. Configurația self-hosted folosește postiz/.env.example; copiază-l în .env și înlocuiește secretele înainte de pornire. Nu încărca niciodată .env sau chei API.

## API local

FastAPI documentează endpointurile la http://127.0.0.1:7777/docs. Rutele principale: POST /api/jobs, GET /api/jobs/{id}, GET /api/styles și GET /api/jobs/{id}/clips/{clip}.

## Probleme frecvente

- FFmpeg indisponibil: instalează FFmpeg și verifică ffmpeg și ffprobe într-un PowerShell nou.
- yt-dlp nu extrage un video: actualizează pachetele; platformele își schimbă frecvent sistemele. Linkurile private sau care cer autentificare nu sunt preluate automat; încearcă un video public sau încarcă fișierul video. Păstrează Node.js instalat, fiindcă yt-dlp îl folosește ca runtime JavaScript pentru unele surse.
- Prima transcriere este lentă: Whisper descarcă modelul implicit la prima utilizare.
- Coperta nu apare: pornește Ollama și rulează ollama pull qwen2.5:3b.
- Postiz nu pornește: verifică Docker Desktop, secretele din postiz/.env și portul 4007.

## Licență și credite

Codul ClipRo este oferit sub licența MIT; vezi LICENSE. Componentele terțe și fonturile au licențe proprii, enumerate în THIRD_PARTY_NOTICES.md. Postiz este separat și are licență AGPL-3.0.

