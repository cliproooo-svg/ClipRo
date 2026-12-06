# ClipRo pe un server cloud privat

Ghid pentru acces de pe telefon, fără ca PC-ul personal să rămână pornit. ClipRo rulează pe o mașină virtuală ARM64 în Oracle Cloud, cu Ubuntu; Tailscale Serve publică interfața numai către dispozitivele conectate la rețeaua ta Tailscale.

## Ce păstrează serverul

ClipRo descarcă sursa și randă clipurile în directorul `CLIPRO_DATA`. Acest director rămâne pe discul VM-ului până când ștergi jobul din istoricul ClipRo. Butonul de ștergere a unui job elimină sursa, clipurile, coperțile și datele acelui job. Descarcă fișierul dorit pe telefon înainte să ștergi jobul.

## Cost și limite

Oracle Always Free oferă în limita eligibilă până la 2 OCPU Arm, 12 GB RAM și 200 GB de stocare totală ([limitele Oracle](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)). Folosește numai resurse etichetate „Always Free”. Disponibilitatea A1 diferă între regiuni. Oracle poate recupera instanțele dacă, timp de 7 zile, CPU-ul, memoria (pentru A1) și rețeaua rămân sub pragurile lor de utilizare. ClipRo lucrează pe CPU în această configurație, deci Whisper și randarea pot dura mai mult.

Tailscale Personal este gratuit pentru uz personal și oferă acces privat pentru până la 6 utilizatori ([planul Personal](https://tailscale.com/docs/account/manage-plans/free-plans-discounts)). Nu este necesar un domeniu propriu.

## 1. Creează mașina virtuală

În contul Oracle Cloud:

1. Alege regiunea de acasă și creează o instanță **VM.Standard.A1.Flex** cu Ubuntu ARM64, maximum 2 OCPU și 12 GB RAM.
2. Începe cu un disc de boot de 50 GB. Nu depăși limita totală Always Free de stocare.
3. Configurează cheia SSH proprie pentru conectarea inițială.
4. În regulile de rețea, permite SSH numai cât este necesar pentru configurare și nu deschide portul 7777. Aplicația va asculta doar pe localhost și va fi servită privat prin Tailscale.

Verifică eticheta **Always Free Eligible** pentru resurse înainte să creezi instanța. Nu activa servicii de probă sau opțiuni plătite.

## 2. Instalează dependențele

Conectează-te prin SSH la VM și instalează Git, Python cu `venv`, FFmpeg și Node.js LTS. Node.js este necesar și pentru runtime-ul JavaScript folosit de yt-dlp la extragerea YouTube. Pentru versiunile actuale, folosește instrucțiunile oficiale pentru [Node.js](https://nodejs.org/en/download) și [Tailscale Linux](https://tailscale.com/download/linux).

Pe Ubuntu, pachetele de bază sunt:

```sh
sudo apt update
sudo apt install -y git ffmpeg python3 python3-venv python3-dev build-essential
```

Instalează separat versiunea LTS curentă de Node.js din sursa oficială și verifică `node --version`, `ffmpeg -version` și `ffprobe -version`.

## 3. Instalează ClipRo

```sh
sudo useradd --system --user-group --create-home --home-dir /var/lib/clipro --shell /usr/sbin/nologin clipro
sudo mkdir -p /opt/clipro /var/lib/clipro/data /var/lib/clipro/home
sudo chown -R clipro:clipro /opt/clipro /var/lib/clipro
sudo -u clipro git clone https://github.com/cliproooo-svg/ClipRo.git /opt/clipro
sudo -u clipro python3 -m venv /opt/clipro/.venv
sudo -u clipro /opt/clipro/.venv/bin/python -m pip install --upgrade pip
sudo -u clipro /opt/clipro/.venv/bin/python -m pip install -r /opt/clipro/requirements.txt
cd /opt/clipro/frontend
sudo -u clipro npm ci
sudo -u clipro npm run build
```

Instalează serviciul care pornește ClipRo după repornirea VM-ului:

```sh
sudo cp /opt/clipro/deploy/oracle/clipro.service /etc/systemd/system/clipro.service
sudo systemctl daemon-reload
sudo systemctl enable --now clipro
sudo systemctl status clipro --no-pager
```

## 4. Leagă telefonul prin Tailscale

Instalează Tailscale pe VM și pe telefon și conectează-le la același cont Tailscale. La `sudo tailscale up`, deschide linkul de autentificare afișat și aprobă VM-ul în contul tău. Nu trimite cheia SSH, codurile de autentificare sau cheile Tailscale în chat.

Pornește HTTPS privat către ClipRo:

```sh
sudo tailscale serve --bg 7777
sudo tailscale serve status
```

Tailscale afișează adresa privată HTTPS `*.ts.net`. Instalează aplicația Tailscale pe telefon, conectează-te la același cont și deschide acea adresă în browser. Tailscale Serve este accesibil numai din tailnet; nu folosi `tailscale funnel` pentru această configurare.

## Coperți locale cu AI

Generarea coperților din aplicație cere Ollama și modelul `qwen2.5:3b` să ruleze pe VM. Este opțională, consumă RAM și CPU și poate încetini randarea pe instanța gratuită. ClipRo fără Ollama poate procesa și descărca clipuri, dar funcția de copertă locală nu va fi disponibilă.

## Depanare și ștergerea datelor

- `sudo journalctl -u clipro -f` afișează jurnalul serviciului.
- `sudo systemctl restart clipro` repornește aplicația.
- Dacă telefonul nu deschide ClipRo, verifică `sudo tailscale status`, `sudo tailscale serve status` și dacă Tailscale este conectat și pe telefon.
- Șterge joburile din istoricul aplicației după ce ai descărcat clipul dorit. Datele fiecărui job se păstrează în `/var/lib/clipro/data/jobs/` până la ștergere.

