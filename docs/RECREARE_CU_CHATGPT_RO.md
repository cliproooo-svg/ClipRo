# Recreează și continuă ClipRo cu ajutorul ChatGPT

Acest ghid îi ajută pe prieteni să obțină **aceeași aplicație ClipRo**, cu funcțiile publicate în acest depozit. Sursa completă și actualizările se află în depozitul GitHub: <https://github.com/cliproooo-svg/ClipRo>.

## Calea recomandată: pornește versiunea exactă

Nu e nevoie să reconstruiești aplicația dintr-un prompt. Descarcă codul acestui depozit, apoi urmează [instalarea pentru Windows din README](../README.md#instalare-pe-windows). Astfel primești exact codul și actualizările versionate aici.

1. Instalează Python 3.11, Node.js LTS și FFmpeg cu FFprobe în `PATH`.
2. Descarcă ZIP-ul depozitului sau clonează-l:

   ```powershell
   git clone https://github.com/cliproooo-svg/ClipRo.git
   cd ClipRo
   ```

3. Pregătește aplicația și interfața:

   ```powershell
   .\setup-clipro.ps1
   ```

4. Pornește aplicația:

   ```powershell
   .\start-clipro.ps1
   ```

5. Deschide <http://127.0.0.1:7777>.

Prima instalare descarcă bibliotecile necesare. Prima transcriere Whisper poate descărca modelul local ales. Funcțiile opționale de copertă cu titlu generat au nevoie de Ollama și de modelul `qwen2.5:3b`; Postiz este opțional.

## Ce include versiunea publicată

- Selectarea momentelor potrivite din video și export vertical 9:16, până la 1080 × 1920.
- Linkuri video publice YouTube, Instagram Reels/postări și Facebook Reels/video; dacă platforma cere autentificare sau nu permite preluarea, poți încărca fișierul local.
- Subtitrări în română: folosirea pistei oferite de sursă când yt-dlp o poate citi, Whisper local ca alternativă automată sau alegerea explicită a transcrierii Whisper.
- Reglaj pentru sincronizarea subtitrării și editarea stilului înainte de re-randare. Verifică rezultatul față de sunet; precizia depinde de pista sursă și de transcriere.
- Hook în primele 3 secunde, cu text editabil după randare și opțiunile mare, clasic sau dezactivat. Hook-ul este ghidat de transcript, ca să evite formulări generice ori afirmații inventate.
- Titluri relevante pentru clipuri, stiluri vizuale, coperți locale bazate pe un cadru din video și exporturi pentru publicare.
- Descărcare MP4 și arhivă ZIP. Pentru folosirea pe telefon prin Codespaces este disponibil și încărcarea directă a unui fișier video.
- Integrare opțională Postiz pentru pregătirea sau programarea postărilor.

Consultă README-ul principal pentru dependențe, confidențialitate, licențe, Postiz și depanare. Disponibilitatea linkurilor Instagram/Facebook depinde de setările postării, autentificare și schimbările platformelor; linkurile private nu sunt ocolite. ClipRo nu garantează viralitate ori sincronizare perfectă; verifică imaginea, textul și audio înainte de publicare.

## Cum continui proiectul cu ChatGPT

1. Deschide acest depozit pe GitHub și descarcă sursa sau deschide folderul local al proiectului într-un instrument ChatGPT/Codex care poate citi și edita fișiere.
2. Dă promptul de mai jos. Într-un chat care nu are acces la fișiere, atașează ZIP-ul proiectului; doar linkul GitHub poate să nu fie suficient pentru citirea codului.
3. Spune clar ce vrei schimbat. Cere să păstreze funcțiile existente și să explice fișierele modificate.
4. Pornește aplicația și verifică funcția în interfață, apoi publică modificările în propriul fork sau branch. Nu încărca niciodată `.env`, chei API, `data/`, clipuri private sau materiale pentru care nu ai drepturi.

### Prompt de copiat în ChatGPT

```text
Vreau să continui proiectul ClipRo din acest depozit GitHub:
https://github.com/cliproooo-svg/ClipRo

Scopul este să lucrezi pe proiectul existent și să păstrezi exact funcțiile deja implementate, nu să creezi o aplicație nouă, simplificată sau doar un mockup. Dacă nu poți accesa fișierele din link, cere-mi să atașez ZIP-ul proiectului. Înainte de modificări, citește README.md, docs/RECREARE_CU_CHATGPT_RO.md, structura backend/frontend și instrucțiunile de instalare.

ClipRo este o aplicație locală care transformă video-uri în clipuri verticale. Păstrează: interfața și API-ul existente; linkurile video publice YouTube, Instagram și Facebook plus încărcarea unui fișier local; selecția momentelor și titlurile clipurilor; exporturile verticale; subtitrările în română cu opțiunile Automat, pistă disponibilă din sursă sau Whisper local; sincronizarea și editarea stilului subtitrărilor; coperțile locale bazate pe un cadru și opțional Ollama; hook-ul editabil din primele 3 secunde cu variante mare/clasic/dezactivat; descărcarea video-urilor, ZIP-ul de publicare și integrarea opțională Postiz; instalarea și pornirea pe Windows prin setup-clipro.ps1 și start-clipro.ps1.

Cererea mea concretă este:
[DESCRIE AICI CE VREI SĂ SCHIMBI]

Mai întâi inspectează codul și identifică exact fișierele și fluxurile implicate. Fă schimbarea completă, potrivită arhitecturii actuale, păstrează datele utilizatorilor și nu șterge funcționalități. Nu inventa că o integrare sau o verificare a reușit. Dacă ai acces la terminal, rulează verificările/build-ul relevante și spune rezultatul real; dacă nu, oferă pașii exacți de verificare. Actualizează README-ul sau ghidul dacă s-a schimbat instalarea ori comportamentul.

La final, rezumă ce s-a schimbat, ce fișiere au fost atinse, cum pornesc și verific funcția și orice limitare. Nu include secrete, fișiere din data/ sau clipuri private în Git.
```

## Actualizări și contribuții

Pentru a primi actualizările publicate de proiectul original:

```powershell
git pull
.\setup-clipro.ps1
```

Dacă ai făcut modificări proprii, salvează-le înainte de `git pull` sau folosește un fork și un branch separat. Citește `LICENSE` și `THIRD_PARTY_NOTICES.md` înainte să redistribui proiectul ori componentele sale.
