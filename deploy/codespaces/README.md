# ClipRo în GitHub Codespaces

Această variantă rulează ClipRo pe o mașină temporară GitHub, astfel încât să-l poți deschide pe telefon fără să lași calculatorul de acasă pornit. Portul aplicației este configurat privat: linkul funcționează numai pentru contul GitHub care a creat Codespace-ul și după autentificare.

## Pornire

1. Autentifică-te în contul GitHub care are acces la depozitul ClipRo.
2. Deschide pagina depozitului și alege **Code → Codespaces → Create codespace on main**. Dacă depozitul nu are ramura `main`, alege ramura afișată implicit.
3. La prima pornire, Codespaces instalează FFmpeg și pachetele aplicației și construiește interfața. Prima configurare poate dura câteva minute.
4. Când apare notificarea pentru portul **7777**, deschide aplicația. Dacă nu se deschide automat, apasă fila **Ports**, apoi linkul de la portul `7777`.
5. Salvează linkul privat pe telefon și autentifică-te în GitHub când ți se cere.

La pornirea sau repornirea Codespace-ului, ClipRo pornește automat. După ce Codespace-ul a fost oprit, linkul nu va funcționa până când îl repornești și pornește din nou aplicația.

## Folosire și fișiere

ClipRo folosește un spațiu de lucru de 2 nuclee; pentru transcriere setează implicit două fire Whisper. Randarea și descărcarea din YouTube pot dura mai mult decât pe un calculator puternic. Descarcă MP4-ul pe telefon cât timp Codespace-ul rulează, apoi șterge jobul din istoric.

Fișierele joburilor sunt în `~/.clipro/data` în Codespace, în afara depozitului Git. Nu le adăuga în commituri. Le poți șterge din interfața ClipRo după ce ai salvat clipul. Dacă ștergi Codespace-ul, pierzi și toate fișierele rămase în el.

Ollama nu este instalat automat în Codespaces; funcțiile care depind de modelul Ollama local pot să nu fie disponibile în acest mediu. Randarea clipurilor și subtitrările Whisper rulează pe mașina Codespaces.

## Dacă YouTube refuză descărcarea

YouTube poate recunoaște adresa IP a unui server cloud și poate cere verificarea „not a bot”. Acesta este un blocaj impus de YouTube pentru acel server, nu o problemă cu linkul sau cu Node.js. Nu încărca cookie-uri de autentificare YouTube. Pentru un video pe care ai dreptul să-l folosești, alege fișierul din telefon în ClipRo și încarcă-l direct; limita este 1 GB. ClipRo va transcrie audio cu Whisper. Video-ul rămâne în spațiul privat al Codespace-ului până când ștergi jobul.

## Cost și limite

GitHub Free oferă pentru conturile personale o cotă lunară Codespaces (în prezent 120 ore de calcul și 15 GB-lună de stocare). Pe mașina de 2 nuclee configurată aici, 120 ore de calcul corespund la aproximativ 60 ore de funcționare. Codespace-ul se oprește implicit după 30 de minute fără activitate și are o durată maximă de 12 ore. Fără metodă de plată în cont, GitHub blochează Codespaces la epuizarea cotei, fără să factureze peste limită. Verifică pagina **Settings → Billing and licensing → Usage** din GitHub.

Consultă [cota gratuită Codespaces](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces), [oprirea automată](https://docs.github.com/en/codespaces/setting-your-user-preferences/setting-your-timeout-period-for-github-codespaces) și [securitatea porturilor](https://docs.github.com/en/codespaces/reference/security-in-github-codespaces) pentru detalii actualizate.

Nu este un server pornit permanent. Repornește Codespace-ul când vrei să creezi alte clipuri; șterge-l când nu mai ai nevoie de spațiul cloud.

## Oprire și ștergere

- Pentru a opri temporar: în GitHub, deschide **Codespaces**, apoi meniul Codespace-ului și selectează **Stop**.
- Pentru a șterge complet mașina și datele rămase: din meniul Codespace-ului selectează **Delete**.
- Ștergerea unui job din aplicație elimină materialele acelui job, fără să fie nevoie să ștergi tot Codespace-ul.

## Probleme frecvente

- **Portul nu se deschide:** repornește Codespace-ul, verifică fila **Ports** și asigură-te că portul `7777` are vizibilitatea **Private**.
- **Aplicația nu răspunde:** în terminal rulează `tail -n 100 /tmp/clipro-codespaces.log`.
- **Pachetele nu s-au instalat:** în terminal rulează `bash .devcontainer/setup.sh`, apoi repornește Codespace-ul.
- **YouTube nu descarcă sursa:** actualizează depozitul/pachetele ClipRo și încearcă din nou; extragerea YouTube se poate schimba independent de Codespaces.

## Confidențialitate

Portul privat se bazează pe autentificarea GitHub. Nu schimba portul la **Public**. Evită să pui chei, tokenuri sau parole în cod, terminale partajate ori depozit. Acest ghid nu configurează publicarea clipurilor pe platforme.
