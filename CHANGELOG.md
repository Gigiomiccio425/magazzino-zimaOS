# Changelog

## 2.8.1 — 2026-12

- Collegamento del connettore: dopo "Autorizza" il browser bloccava il ritorno al client (regola
  `form-action` della Content Security Policy, che Chrome applica anche al redirect). La pagina di consenso
  ora permette solo l'indirizzo di ritorno registrato dal client.
- La pagina di consenso usa i file in `/static/`: vanno pubblicati nel tunnel insieme agli altri percorsi
  (su Umbrel sono già fuori dal login). Sono solo grafica e script, nessun dato.

## 2.8.0 — 2026-12

- Foto principale per ogni componente: si sceglie o si scatta già nel modulo di creazione e di modifica, e
  dalla scheda con i pulsanti "Carica"/"Cambia" e "Scatta" sotto la foto. Compare in grande nella scheda e
  in miniatura nell'elenco. Tra le foto allegate si può scegliere quale usare ("Usa come principale"); se
  quella scelta va nel cestino si usa l'ultima foto rimasta. Solo immagini (jpg, png, webp, gif).
- Claude (MCP): `create_component` accetta direttamente la foto, `add_photo` la rende principale se il pezzo
  non ne ha ancora una (o con `set_as_main`), nuovi strumenti `set_main_photo` e `get_photo` (Claude vede la
  foto in miniatura). 30 strumenti in tutto.
- Migrazione 8: solo una colonna nuova (`components.photo_id`), nessun dato toccato.

## 2.7.1 — 2026-12

- Immagine base presa dal mirror pubblico AWS invece che da Docker Hub (la build si bloccava per limite di richieste). Nessun cambiamento funzionale rispetto alla 2.7.0.

## 2.7.0 — 2026-12

- Connettore MCP per Claude: dalle chat di claude.ai (web e app), da Claude Desktop o Claude Code si può
  cercare, aggiungere e modificare pezzi, spostarli, cambiare quantità e stati, registrare test, allegare
  foto, mettere in coda le etichette, spostare nel cestino; e lato server scrivere il changelog dei servizi
  (aggiornando la versione del modulo), aprire e aggiornare incidenti, cambiare lo stato dei servizi,
  programmare manutenzioni, creare servizi, posizioni e macchine. 28 strumenti in tutto.
- Accesso con OAuth 2.1 (registrazione automatica del client, PKCE): quando colleghi il connettore si apre
  una pagina del magazzino dove scegli l'operatore e firmi con la password. Le modifiche di Claude finiscono
  nel registro a nome di quell'operatore, segnate come "Claude". Token di accesso da 1 ora, rinnovo da
  60 giorni ruotato a ogni uso, tutto salvato solo come impronta.
- Foto dal telefono: Claude crea un link valido 30 minuti per caricare foto su un pezzo senza login.
- Nuova pagina "Claude" (menu Sistema): istruzioni, indirizzo pubblico del tunnel, accessi attivi con
  revoca, ultime azioni fatte da Claude, elenco degli strumenti.
- Solo /mcp, /oauth/, /.well-known/ e /u/ sono lasciati fuori dal login di Umbrel, per poterli pubblicare
  con Cloudflare Tunnel; il resto dell'app resta protetto.
- Dati: la migrazione 7 aggiunge solo le tabelle degli accessi e dei link foto.


- Scelta dopo ricerca o scansione: dopo un codice, un QR o un testo letto (OCR) che non è un pezzo
  già etichettato si apre una finestra con i pezzi che hai già in magazzino (apri la scheda o
  "aggiungine uno uguale") e i modelli del catalogo (nuovo componente già compilato). Vale per la
  scansione generale, per "Scansiona l'etichetta del pezzo" e per la ricerca nel nuovo componente.
- "Aggiungine uno uguale": il nuovo componente parte dai dati di un pezzo esistente (senza seriale,
  codici e dati d'acquisto).
- La ricerca generale (Ctrl K) mostra anche i modelli del catalogo.
- Catalogo a 306 modelli: nuove categorie (schede madri AM4/AM5/LGA1700/1200/1151, schede di rete
  2,5/10 GbE e Wi-Fi, ventole, case, periferiche, cavi HDMI/DisplayPort/USB/Ethernet/SATA/alimentazione
  in varie lunghezze, gestiti come scorta), altre CPU e GPU di più generazioni (anche Intel Arc), RAM in
  più frequenze e marche (TeamGroup, G.Skill Trident Z, Corsair LPX da 2400 a 3600, Kingston FURY 3000).
- Ricerca nei modelli più precisa: le parole uguali contano di più.
- Telefono, proporzioni rifatte: elenco componenti a schede compatte (nome e stato, sotto codice,
  categoria, quantità e posizione); filtri a scomparsa con in vista solo ricerca, Filtri, Scan e Nuovo;
  scheda del pezzo senza doppio titolo, pulsanti a griglia e caratteristiche su due colonne; contatori
  della dashboard tre per riga; moduli più compatti con "Salva" sempre in vista; tolta l'ombra del menu
  chiuso sul bordo sinistro.


Magazzino e controllo
- Fornitori (codice articolo, prezzo, link, preferito) e ordini d'acquisto numerati (ODA-anno-NNNN):
  bozza, ordinato, arrivato in parte, ricevuto. All'arrivo gli articoli a scorta aumentano di quantità
  e per quelli con seriale si crea una scheda per pezzo, da testare.
- Riordino: elenco degli articoli sotto la scorta minima per fornitore preferito, con la quantità
  suggerita (meno quanto è già in ordine) e un clic per creare l'ordine.
- Prenotazioni: dalla scheda di un pezzo lo riservi per un progetto; la scheda mostra per chi è riservato.
- Controllo compatibilità sulla macchina: socket CPU/scheda madre, generazione RAM e socket,
  SO-DIMM/DIMM, slot RAM, potenza dell'alimentatore.
- Ammortamento lineare con vita utile per categoria (modificabile in Categorie): valore attuale nella
  scheda e nei report.
- Avvisi: garanzie in scadenza (30 giorni) e manutenzioni del giorno dopo, in dashboard e via webhook,
  una volta sola.
- Report stampabili in PDF: valore per categoria (acquisto e attuale), consumi degli ultimi 90 giorni,
  guasti e test falliti per marca e modello, pezzi fermi da più di 6 mesi.
- Sedi: casa, ufficio, cantina… raggruppano posizioni principali e macchine; filtro dei componenti per sede.

Telefono, stampa e dati
- Lettura del testo dell'etichetta (OCR) nello scanner, quando manca un codice: Tesseract.js incluso
  nell'app (licenza Apache 2.0), caricato solo al primo uso.
- Schede tecniche da Icecat (account gratuito, nome utente nelle Impostazioni): solo quando premi il
  pulsante, propone titolo, descrizione e specifiche da copiare.
- Senza rete: si consultano le ultime pagine aperte; le modifiche sono bloccate fino al ritorno della rete.
- Stampanti di etichette a rotolo: Brother QL (62 mm continuo, 62 × 29, 29 × 90), Dymo 89 × 36,
  Zebra 102 × 51, Niimbot e generiche 50 × 30 e 40 × 30. Una pagina per etichetta, della misura giusta.

Modelli, scanner e codici (già pronti per la 2.3)

- Modelli pronti: 209 modelli fra RAM da DDR1 a DDR5 (soprattutto Kingston ValueRAM, HyperX e FURY,
  poi Corsair, Crucial, G.Skill, Samsung, SK Hynix), CPU, SSD, dischi, schede video e alimentatori. Nel nuovo
  componente si cercano per nome o sigla e compilano il modulo (caratteristiche comprese).
- Riconoscimento del modello: scansionando l'etichetta del pezzo (QR o codice a barre) la sigla viene
  riconosciuta anche dentro altro testo; se non è in elenco viene decodificata dalle regole di sigla
  delle marche principali. Dallo scanner generale, un modello non ancora in magazzino propone
  "Nuovo componente".
- Scanner: quando QR e codici a barre sono vicini lo scanner si ferma, li numera sull'immagine e fa
  scegliere quello giusto; torcia e zoom dove il telefono li supporta; risoluzione più alta; a tutto
  schermo sul telefono.
- Seriale di magazzino (es. RAM-KIN-D4-16G-0007) e codice di riferimento unico (GD-XXXX-XXXX con
  cifra di controllo) generati in automatico per ogni componente, anche per quelli già presenti;
  si trovano con la ricerca e con lo scanner.
- Tag automatici dalle specifiche alla creazione (categoria, marca, tipo, capacità, velocità, formato...).
- Telefono e tablet: menu a scomparsa fino a 1024 px con ricerca nel menu, pulsante di chiusura e
  sfondo scuro; bersagli da 48 px al tocco e campi a 16 px; barra in basso Home, Pezzi, Scansiona,
  Stampa (con il numero di etichette in coda), Menu.
- Tipi RAM da DDR a DDR5 (anche SO-DIMM) nella categoria RAM.

Dati: migrazioni 5 e 6 aggiungono solo tabelle e colonne nuove; nessun dato esistente cambia.

## 2.2.0 — 2026-11

Nuovo design e zona stampa etichette.
- Stile "Banco + Etichetta": barra laterale chiara, ricerca e "Scansiona etichetta" sempre in alto,
  giallo sicurezza per le azioni principali, rosso solo per guasti e incidenti, titoli stretti,
  codici in monospace. Tema scuro e telefono aggiornati. Font Archivo e DM Mono inclusi nell'app (licenza OFL).
- Zona stampa (menu "Stampa etichette"): coda con più pezzi insieme; per ognuno si sceglie
  etichetta 70 × 37 mm, solo QR o bandiera per cavi, e il numero di copie.
- Foglio unico ottimizzato (predefinito): su carta adesiva A4 intera etichette, QR e bandiere
  finiscono insieme sullo stesso foglio, dal più grande al più piccolo, riempiendo ogni spazio
  libero con 2 mm per il taglio: meno fogli sprecati. In alternativa, fogli pretagliati per formato
  con "parti dalla casella" per riusare fogli già iniziati. Anteprima A4, linee di taglio,
  stampa di tutti i fogli in una volta (o "Salva come PDF").
- Bandiera per cavi: lato A, zona di giro e lato B con QR su entrambe le facce; la zona di giro si
  calcola dal diametro del cavo. I cavi entrano in coda già come bandiera.
- "Aggiungi alla stampa" dalla selezione multipla dei componenti e dalle schede di componenti,
  posizioni e macchine. La coda resta salvata (migrazione 4: solo una tabella nuova).
- La barra laterale resta allo stesso punto quando si cambia pagina e mostra sempre la voce aperta.
- Mobile: nelle tabelle trasformate in schede i valori tornano visibili.
- Dashboard: le etichette dell'attività recente non si allargano più a tutta la riga.

## 2.0.3 — 2026-11

- Dopo un salvataggio la pagina resta dove eri, invece di tornare in cima; i messaggi di conferma
  compaiono come avviso in basso.
- Su PC la barra laterale resta ferma e scorre per conto suo: non allunga più la pagina.
  Menu più compatto.
- Filtri dei componenti su una riga sola.
- CSS e JS con l'impronta del contenuto nell'indirizzo: dopo un aggiornamento il browser usa subito
  la versione nuova.

## 2.0.2 — 2026-11

- Servizi: nuova pagina "Importa" per creare in un colpo solo i servizi di un server (per esempio
  tutte le app di Umbrel) da un file JSON, con moduli e macchina collegata.
  I servizi già presenti non vengono modificati (al massimo collegati alla macchina se non ne hanno una),
  la macchina viene creata solo se manca, niente viene cancellato. Richiede la firma per azioni importanti.

## 2.0.1 — 2026-11

Correzioni dalla revisione della 2.0.0.
- Import CSV: una macchina inesistente ora è un errore in anteprima (prima smontava il pezzo in silenzio);
  gli attributi restano testo ("007" non diventa 7).
- Export CSV protetto dalle formule di Excel (celle che iniziano con = + - @).
- Cambio di stato di massa con la stessa regola della scheda ("In uso" solo se montato).
- Webhook gestibili solo dagli amministratori.
- Firma: un token di azione importante non si riusa neanche ripresentando un cookie vecchio; "Esci" non si annulla.
- Impronta: una credenziale sconosciuta viene sempre rifiutata.
- Date scritte male, immagini enormi e allegati verso elementi inesistenti: messaggio chiaro invece di errore 500;
  nessun file orfano se un caricamento viene rifiutato.
- Nomi operatore con accenti scritti in modi diversi riconosciuti come lo stesso operatore.
- Un database di una versione più recente dell'app viene rifiutato invece di essere aperto.

## 2.0.0 — 2026-11

Gestionale e centro di comando completo. I dati della 1.1.x vengono migrati in automatico,
con backup del database prima della migrazione.

### Accesso e sicurezza
- Rimossa la password dell'app (era rotta su Umbrel per un conflitto con la variabile `APP_PASSWORD`).
  Su Umbrel l'accesso è protetto dal login Umbrel.
- Operatori con nome: alla prima firma si registra l'impronta/passkey e/o una password.
- Ogni modifica è firmata. Le azioni importanti (eliminazioni, ripristini, impostazioni, webhook,
  operatori) chiedono sempre una firma nuova.
- Audit log di tutte le modifiche con catena di hash e pagina di verifica integrità.
- Protezione CSRF, Content-Security-Policy, nessuna risorsa da CDN.

### Magazzino
- Articoli a seriale o a quantità (scorte, scorta minima, variazioni con motivo).
- Posizioni ad albero (stanza › scaffale › box) e QR su ogni prodotto, posizione e macchina.
- Etichette stampabili (25×25, 50×25, A4).
- Campi per categoria con filtri (es. VRAM ≥ 8 GB, cavo HDMI 2 m).
- Foto e allegati (metadati GPS rimossi), dati di acquisto e garanzia, tag, stati estesi.
- Scanner con fotocamera anche su iPhone, modalità a raffica.
- Modifica di massa, import/export CSV, progetti/build con prenotazione dei pezzi, cestino.

### Verifica
- Registro test con modelli per categoria ed esito suggerito.
- Inventari fisici per posizione: trovati, mancanti, fuori posto.

### Centro di comando
- Servizi, moduli (app PC, app telefono, bot, API) con versione, changelog con link GitHub.
- Incidenti con gravità, cronologia e post-mortem; problemi noti; manutenzioni programmate.
- Pagina di stato.
- Avvisi Discord (o webhook JSON) solo quando un operatore spunta "Pubblica su Discord".

### Interfaccia
- Dashboard centro di comando, ricerca globale Ctrl+K, tema scuro, barra in basso su mobile,
  app installabile (PWA), accessibilità WCAG 2.2 AA.

### Backup
- Backup automatico prima di ogni aggiornamento e ogni notte alle 03:00 (14 conservati).
- Export zip completo e ripristino dall'interfaccia.
