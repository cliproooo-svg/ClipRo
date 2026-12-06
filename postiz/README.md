# Postiz + ClipRo

ClipRo poate trimite fiecare clip randat direct în **Postiz**, ca draft, programat sau publicat imediat. Integrarea folosește API-ul public Postiz (`/api/public/v1`), deci merge la fel cu:

- **Postiz Cloud** — `https://api.postiz.com/public/v1`
- **Postiz self-hosted** — `http://127.0.0.1:4007/api/public/v1`

## Varianta 1 — Postiz Cloud (fără Docker, cel mai rapid)

1. Intră pe [platform.postiz.com](https://platform.postiz.com) și creează un cont.
2. Conectează TikTok / YouTube din **Channels → Add channel**.
3. Mergi la **Settings → Developers → API** și copiază cheia.
4. În ClipRo, în panoul **Postiz** din dreapta:
   - Adresă: `https://api.postiz.com`
   - Cheie API: cheia copiată
5. Apasă **Salvează și verifică**. Canalele conectate apar imediat.

> Postiz Cloud are planuri gratuite și plătite, în funcție de volum. Pentru control complet și cost zero folosește self-hosting cu Docker.

## Varianta 2 — Postiz self-hosted cu Docker

### Cerințe

- **Docker Desktop** + WSL2 (Windows 10/11). Pe acest calculator Docker nu este instalat momentan.
- ~6 GB RAM liberi. Stack-ul ridică Postiz, Postgres, Redis, Temporal, Elasticsearch și Postgres pentru Temporal.
- Portul `4007` liber.

### Pornire

```powershell
cd C:\Users\rasca\Desktop\claude\clipro\postiz
Copy-Item .env.example .env
# editează .env: înlocuiește JWT_SECRET și POSTGRES_PASSWORD cu valori aleatoare unice
.\start-postiz.ps1
```

Sau manual:

```powershell
docker compose up -d
docker compose logs -f postiz
```

Deschide [http://localhost:4007](http://localhost:4007), creează primul cont (devine admin), apoi:

1. **Settings → Developers → API** → copiază cheia.
2. **Channels → Add channel** → conectează TikTok / YouTube.
3. În ClipRo: adresă `http://127.0.0.1:4007`, cheia API, **Salvează și verifică**.

Oprire fără ștergerea datelor:

```powershell
.\stop-postiz.ps1
```

Reset complet (șterge și volumele):

```powershell
docker compose down -v
```

## TikTok — ce trebuie pregătit înainte

TikTok nu permite conectarea unui cont fără o aplicație de dezvoltator proprie.

1. Creează aplicația la [developers.tiktok.com/apps](https://developers.tiktok.com/apps).
2. Adaugă **Login Kit** + **Content Posting API** (Direct Post).
3. Setează **Redirect URI**:
   - self-hosted public: `https://domeniul-tau/integrations/social/tiktok`
   - local cu tunel: `https://<subdomeniu>.trycloudflare.com/integrations/social/tiktok`
4. Scopuri: `user.info.basic`, `user.info.profile`, `video.publish`, `video.upload`, `video.list`.
5. Completează Terms of Service + Privacy Policy pe un domeniu public HTTPS.
6. Pune `TIKTOK_CLIENT_ID` și `TIKTOK_CLIENT_SECRET` în `postiz/.env`, apoi `docker compose up -d`.

### De ce am nevoie de HTTPS pentru TikTok?

TikTok respinge redirect URI de tip `http://localhost`. Pentru test local ai două opțiuni:

**A. Tunel Cloudflare** (gratuit, fără cont):

```powershell
winget install Cloudflare.cloudflared
cloudflared tunnel --url http://localhost:4007
```

Primești un URL de forma `https://ceva.trycloudflare.com`. Setează în `postiz/.env`:

```env
POSTIZ_URL=https://ceva.trycloudflare.com
```

repornește stack-ul (`docker compose up -d`), iar în TikTok Developer pune redirect URI:

```text
https://ceva.trycloudflare.com/integrations/social/tiktok
```

**B. Postiz Cloud** — TikTok este deja configurat acolo.

> Important: până când aplicația TikTok trece de auditul TikTok, TikTok forțează postările la vizibilitate **SELF_ONLY** (privat), indiferent ce alegi în Postiz. După audit se deblochează toate nivelurile de privacy.

## Cum trimite ClipRo clipul

1. `POST /api/public/v1/upload` — fișierul MP4 1080×1920, H.264/AAC, fără ajustări suplimentare.
2. `POST /api/public/v1/posts` — postarea cu `type` = `draft`, `schedule` sau `now`.

Setări TikTok trimise: `privacy_level`, `duet`, `stitch`, `comment`, `video_made_with_ai`, `content_posting_method` (`DIRECT_POST` sau `UPLOAD` pentru inbox). Pentru YouTube: titlu, vizibilitate (`public` / `unlisted` / `private`), tags.

## Setări ClipRo

- `CLIPRO_POSTIZ_URL` — adresa API implicită (opțional).
- `CLIPRO_POSTIZ_API_KEY` — cheia API implicită (opțional).
- Ce completezi în UI se salvează în `clipro/data/postiz.json`.

Cheia este stocată local, în clar. Nu o publica și nu urca fișierul într-un repo public. Docker Compose refuză pornirea dacă JWT_SECRET sau POSTGRES_PASSWORD lipsesc din postiz/.env.

## Probleme frecvente

| Simptom | Cauză / fix |
| - | - |
| `401` | Cheie greșită sau revocată. Generează alta în Postiz → Settings → Developers. |
| `404` | Adresa nu se termină cu `/api/public/v1`. În ClipRo poți pune doar `http://127.0.0.1:4007`, se normalizează automat. |
| `Nu pot ajunge la Postiz` | Containerul încă pornește. Așteaptă 1–2 minute și apasă **Reîmprospătează**. |
| Postiz nu pornește | Verifică `docker compose logs postiz`, RAM liber și că Docker Desktop rulează. |
| TikTok nu apare la canale | Lipsesc credențialele TikTok sau redirect URI-ul nu e HTTPS / nu corespunde. |
| Upload respins | Clipul trebuie să fie MP4 H.264/AAC. ClipRo produce deja acest format. |
| Postarea TikTok e privată | Aplicația TikTok nu a trecut auditul; TikTok forțează `SELF_ONLY`. |
