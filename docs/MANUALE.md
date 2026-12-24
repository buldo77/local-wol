# Local-WoL – Manuale d'uso

[English version](MANUAL.md)

Versione 1.6.0. Questo manuale spiega come usare l'applicazione. Per installarla e configurarla sul NAS vedi il [README](../README.it.md).

L'interfaccia è in italiano e in inglese (vedi [Lingua e aspetto](#lingua-e-aspetto)). In questo manuale i nomi di pagine, pulsanti e campi sono scritti in *corsivo*, come compaiono in italiano. La versione installata è indicata in fondo a ogni pagina, anche in quella di accesso. Accanto a ogni campo c'è un pulsante **?** che mostra la spiegazione direttamente nella pagina; sul computer la stessa spiegazione compare anche passando sopra il pulsante con il mouse.

## Indice

1. [A cosa serve](#1-a-cosa-serve)
2. [Primo accesso](#2-primo-accesso)
3. [Accessi successivi](#3-accessi-successivi)
4. [Host: le macchine da accendere](#4-host-le-macchine-da-accendere)
5. [Accendere un host con il pulsante WoL](#5-accendere-un-host-con-il-pulsante-wol)
6. [Importare ed esportare gli host](#6-importare-ed-esportare-gli-host)
7. [Pianificazioni: accensioni programmate](#7-pianificazioni-accensioni-programmate)
8. [Storico](#8-storico)
9. [Account: lingua, tema, password, 2FA e Telegram](#9-account-lingua-tema-password-2fa-e-telegram)
10. [Amministrazione](#10-amministrazione)
11. [Risoluzione dei problemi](#11-risoluzione-dei-problemi)

---

## 1. A cosa serve

Local-WoL accende i computer della rete locale inviando il pacchetto Wake-on-LAN ("magic packet") alla loro scheda di rete. Ogni utente ha una propria lista di host, privata: nessun altro utente la vede, nemmeno gli amministratori.

Perché un computer si accenda, deve essere predisposto:

- Wake-on-LAN attivo nel BIOS/UEFI (la voce si chiama spesso *Wake on LAN*, *Power On By PCI-E* o *Resume by LAN*).
- Wake-on-LAN attivo nelle proprietà della scheda di rete del sistema operativo. Su Windows: *Gestione dispositivi > scheda di rete > Risparmio energia* e *Avanzate > Wake on Magic Packet*. Su Windows conviene anche disattivare l'*Avvio rapido*.
- Collegamento via cavo: le schede Wi-Fi raramente si accendono con il WoL.
- Il computer deve essere spento correttamente o in sospensione, e ancora alimentato.

## 2. Primo accesso

L'amministratore crea il tuo account e ti comunica un nome utente e una **password temporanea**.

1. Apri l'indirizzo di Local-WoL (per esempio `https://192.168.1.50`). Al primo accesso il browser segnala che il certificato non è attendibile: è normale, perché il certificato è generato da Local-WoL. Prosegui.
2. In *Accedi* inserisci *Nome utente* e la password temporanea.
3. In *Scegli la tua password* scegli una password personale di almeno 10 caratteri. *Password attuale* è la password temporanea.
4. Configura l'autenticazione a due fattori (2FA):
   1. Installa sul telefono un'app di autenticazione, per esempio Google Authenticator, Microsoft Authenticator o 2FAS.
   2. Inquadra il codice QR con l'app. Se non puoi inquadrarlo (per esempio perché stai usando il telefono stesso), apri *Inserisci la chiave a mano* e copia la chiave nell'app.
   3. Nell'app compare la voce **Local-WoL (tuo nome utente)**. Inserisci in *Codice* le 6 cifre mostrate in quel momento e premi *Attiva*.
5. Compaiono 8 **codici di recupero**. Ognuno permette un accesso senza telefono. Salvali in un posto sicuro (per esempio un gestore di password): non verranno più mostrati. Premi *Li ho salvati*.

Se il codice viene rifiutato, il messaggio rosso spiega il motivo:

- *Il codice non è valido*: controlla di leggere la voce giusta nell'app e di inserire il codice attuale.
- *Il codice è giusto, ma l'orologio del NAS è avanti/indietro di circa N minuti...*: l'orologio del NAS e quello del telefono non coincidono. Va corretta l'ora (vedi [Risoluzione dei problemi](#11-risoluzione-dei-problemi)). La chiave non cambia, quindi non serve inquadrare di nuovo il QR.

## 3. Accessi successivi

1. *Accedi*: nome utente e password.
2. *Inserisci il codice*: il codice a 6 cifre dell'app, oppure un codice di recupero (formato `abcde-12345`).

Da sapere:

- Ogni codice vale una volta sola. Se accedi due volte in pochi secondi, al secondo accesso attendi il codice successivo (*Questo codice è già stato usato*).
- Ogni codice di recupero vale una volta sola. Quanti ne restano è indicato in *Account*.
- Dopo 5 password sbagliate in 15 minuti, l'accesso a quell'account dallo stesso indirizzo di rete viene bloccato per 15 minuti; dopo 30 errori da uno stesso indirizzo, per qualsiasi account. Dopo 8 codici sbagliati il blocco riguarda l'account.
- La sessione dura 12 ore dall'accesso (valore predefinito), anche se la pagina resta aperta. Poi bisogna accedere di nuovo.
- Cambiando la password, gli altri dispositivi collegati vengono scollegati.

## 4. Host: le macchine da accendere

La pagina *Host* è la pagina principale. Per ogni host mostra:

| Elemento | Significato |
|---|---|
| Spia rotonda | Vuota = spento o sconosciuto, verde = acceso, gialla lampeggiante = accensione in corso |
| Nome | Clic sul nome per modificare l'host |
| Testo sotto il nome | Lo stato attuale (vedi tabella seguente) |
| Indirizzo e MAC | Se l'indirizzo è un nome, tra parentesi compare l'IP trovato |
| Pulsante *WoL* | Invia il comando di accensione |

Testi di stato possibili:

| Testo | Significato |
|---|---|
| *Verifica in corso* | Primo controllo in corso, appena aperta la pagina |
| *Acceso* | L'host risponde al controllo |
| *Spento* | L'host non risponde al controllo |
| *Nessun controllo* | Per questo host non è impostato un controllo: lo stato non è noto |
| *In accensione, N s* | Accensione in corso da N secondi |
| *Acceso dopo N secondi* | L'ultima accensione è riuscita dopo N secondi |
| *Pacchetto inviato* | Pacchetto inviato a un host senza controllo: non si sa se si è acceso |
| *Nessuna risposta entro N secondi* | L'ultima accensione non ha avuto risposta |
| *Il nome ... non è noto al server DNS* | Il nome host non si risolve: vedi [Risoluzione dei problemi](#11-risoluzione-dei-problemi) |

Lo stato si aggiorna da solo ogni 10 secondi finché la pagina è aperta e visibile, ogni 2 secondi durante un'accensione. A pagina chiusa nessun controllo viene eseguito.

### Aggiungere o modificare un host

Premi *Aggiungi host*, oppure il nome di un host esistente.

| Campo | Obbligatorio | Spiegazione |
|---|---|---|
| *Nome* | Sì | Nome mostrato nella lista, nello storico e nei messaggi Telegram. Fino a 60 caratteri. |
| *Indirizzo MAC* | Sì | Indirizzo fisico della scheda di rete, 12 cifre esadecimali, con o senza separatori (`00:11:22:aa:bb:cc`, `00-11-22-AA-BB-CC` o `001122aabbcc`). Su Windows: `ipconfig /all`, voce *Indirizzo fisico*. Su Linux: `ip link`. Ogni MAC può comparire una sola volta nella tua lista. |
| *Indirizzo IP o nome host* | Solo con un controllo | Serve solo al controllo acceso/spento, non all'invio del pacchetto. Un indirizzo IPv4 oppure un nome noto al DNS della rete, come `pc-ufficio.casa.lan`. Il nome viene risolto a ogni controllo, quindi funziona anche se il DHCP cambia l'indirizzo. |
| *Controllo acceso/spento* | Sì | Come capire se l'host è acceso. *Nessuno*: nessun controllo. *Ping*: l'host risponde al ping. *Porta TCP*: un servizio dell'host accetta connessioni. Vedi la tabella seguente. |
| *Porta TCP* | Con *Porta TCP* | Una porta aperta quando l'host è acceso: 3389 Desktop remoto di Windows, 22 SSH, 445 condivisione file Windows, 8006 Proxmox. Una porta chiusa conta come spento. |
| *Indirizzo di broadcast* | No | Dentro *Opzioni di rete*. Vuoto = il pacchetto viene inviato su tutte le reti a cui Local-WoL è collegato (sono suggerite nel campo). Per un host in una VLAN a cui Local-WoL non è collegato, inserisci il broadcast di quella VLAN, es. `192.168.20.255`: il router deve essere configurato per inoltrarlo. |
| *Porta WoL* | Sì | Dentro *Opzioni di rete*. Porta UDP del pacchetto: 9 va bene quasi sempre, alcuni dispositivi vogliono la 7. |
| *Attesa massima (secondi)* | No | Solo con un controllo. Quanto attendere la risposta di questo host prima di segnalare *KO*, da 10 a 900. Vuoto = il valore generale dell'applicazione (180, se l'amministratore non l'ha cambiato). La decide il proprietario dell'host e vale solo per quell'host. Aumentala per i server lenti ad avviarsi. |
| *Note* | No | Testo libero mostrato sotto l'host. Fino a 200 caratteri. |

Quale controllo scegliere:

| | *Ping* | *Porta TCP* |
|---|---|---|
| Cosa fa | Una richiesta ICMP echo, attesa massima 1 secondo | Apre una connessione alla porta, attesa massima 1,5 secondi |
| Acceso se | L'host risponde | La porta accetta la connessione |
| Pro | Funziona con quasi tutti i dispositivi Linux, NAS e stampanti | Indica che il sistema ha finito di avviarsi e il servizio è pronto |
| Contro | Windows e molti firewall bloccano il ping | Serve una porta realmente aperta |
| Consigliato per | Server Linux, apparati di rete | PC Windows (3389), server con SSH (22) |

Al salvataggio possono comparire avvisi gialli:

- *... è in una rete a cui Local-WoL non è collegato*: l'host è in una rete diversa e il pacchetto non lo raggiungerà. Inserisci l'*Indirizzo di broadcast* della sua rete oppure chiedi all'amministratore di collegare Local-WoL a quella VLAN.
- *Il nome ... non è noto al server DNS*: Local-WoL non riesce a risolvere il nome. Usa il nome completo o l'indirizzo IP.

### Eliminare un host

Apri l'host e premi *Elimina host*. Viene tolto anche da gruppi e pianificazioni; una pianificazione rimasta senza nulla da accendere viene eliminata. Le righe dello storico restano.

### Gruppi

Un gruppo accende più host insieme, per esempio tutti i PC di un laboratorio. Come gli host, i gruppi sono privati.

1. In *Host* premi *Aggiungi gruppo*, inserisci il *Nome*, spunta gli *Host del gruppo* e premi *Salva gruppo*.
2. Il gruppo compare sopra l'elenco con un proprio pulsante *WoL*, che accende tutti i suoi host.
3. Fai clic sul nome del gruppo per modificarlo o eliminarlo. *Elimina gruppo* non elimina gli host.

Un host può stare in più gruppi. Ogni host ha il proprio esito nello storico; quelli già in accensione vengono saltati.

## 5. Accendere un host con il pulsante WoL

Premi *WoL* accanto all'host. Succede questo:

1. Se l'host ha un controllo, Local-WoL verifica se è già acceso.
2. Invia il pacchetto Wake-on-LAN (tre volte, a distanza di 0,1 secondi).
3. Se l'host ha un controllo e non era già acceso, lo ricontrolla ogni 3 secondi fino a 180 secondi (valore predefinito), oppure per l'*Attesa massima* di quell'host.
4. Scrive l'esito nello storico e, se hai collegato Telegram, ti invia i messaggi.

Mentre l'accensione è in corso, il pulsante resta disattivato. Un secondo comando sullo stesso host, anche da un altro dispositivo o da una pianificazione, viene ignorato finché il primo non è terminato.

| Esito | Significato |
|---|---|
| *OK* | L'host ha risposto entro il tempo massimo, oppure era già acceso |
| *KO* | Nessuna risposta entro il tempo massimo, oppure il pacchetto non è stato inviato. Il dettaglio dice quale dei due. |
| *Inviato* | Pacchetto inviato a un host senza controllo: l'esito non è verificabile |

## 6. Importare ed esportare gli host

- *Esporta* scarica la tua lista in un file CSV (`wol-hosts.csv`), utile come copia di sicurezza o per modificarla con un foglio di calcolo.
- *Importa* carica un file CSV. La prima riga deve contenere i nomi delle colonne: `name,mac,ip,broadcast,port,check_method,check_port,notes,wake_timeout`. Sono obbligatorie solo `name` e `mac`.

Il separatore del file esportato è quello scelto in [Account](#lingua-e-aspetto). In importazione virgola, punto e virgola, tabulazione, barra verticale e il tuo separatore vengono riconosciuti senza cambiare nulla.

Regole dell'importazione:

- Un host con un MAC già presente viene **aggiornato**; le colonne assenti dal file mantengono il valore attuale.
- Se anche una sola riga è sbagliata, **non viene importato nulla** e il messaggio indica le righe da correggere.
- `wake_timeout` è l'attesa massima in secondi; vuoto = valore generale.
- I gruppi non sono compresi nel file.
- `check_method` vale `none`, `ping` o `tcp`. La colonna `ip` accetta anche un nome host.
- Massimo 1 MB e 1000 host per file.

## 7. Pianificazioni: accensioni programmate

La pagina *Pianificazioni* elenca le accensioni programmate. Premi *Aggiungi pianificazione* per crearne una (serve almeno un host).

| Campo | Spiegazione |
|---|---|
| *Cosa accendere* | Uno o più host, gruppi o entrambi. Un gruppo accende gli host che contiene in quel momento; un host scelto due volte viene acceso una volta sola. |
| *Ripetizione* | *Nei giorni scelti*: ogni settimana nei giorni selezionati. *Una volta*: solo alla data scelta, poi la pianificazione si disattiva. |
| Giorni | Con *Nei giorni scelti*: tocca i giorni desiderati (evidenziati in giallo) |
| *Data* | Con *Una volta*: il giorno dell'accensione, non nel passato |
| *Ora* | L'ora dell'accensione, nel fuso orario di Local-WoL (indicato sotto l'elenco) |

Come funzionano:

- Local-WoL controlla le pianificazioni ogni 10 secondi, anche con il browser chiuso, purché il container sia acceso. L'accensione parte entro 10 secondi dall'orario.
- L'accensione funziona come il pulsante *WoL*: esito nello storico con origine *Pianificazione* e messaggi Telegram con "(pianificata)". Con più host arriva un solo messaggio di avvio, poi un esito per ogni host.
- Se attivi o salvi una pianificazione settimanale dopo l'orario di oggi, partirà dal prossimo giorno scelto.
- *Disattiva* sospende una pianificazione senza eliminarla; *Attiva* la riattiva. Una pianificazione *Una volta* già eseguita si riattiva scegliendo una nuova data.
- **Ora legale**: un orario che a marzo non esiste (es. 02:30) viene eseguito un'ora dopo; quello che a ottobre si ripete viene eseguito una volta sola.

**Accensioni saltate.** Se Local-WoL è fermo all'orario previsto (NAS spento, aggiornamento, container fermo):

- Se riparte entro 5 minuti, l'accensione viene eseguita comunque.
- Altrimenti viene registrata nello storico come *KO* con il dettaglio *Saltata l'accensione...* e notificata su Telegram. Se nello stesso periodo sono state saltate più accensioni della stessa pianificazione, compare una sola riga, anche per una pianificazione con più host, con il numero e il periodo (es. *Saltate 4 accensioni, da Ven 01 mar 07:30 a Lun 04 mar 07:30*). Vengono considerati al massimo gli ultimi 31 giorni.

## 8. Storico

La pagina *Storico* elenca le tue accensioni, dalla più recente: esito, host, dettaglio, data e origine (*Pulsante WoL* o *Pianificazione*). *Mostra precedenti* carica le righe precedenti, 50 alla volta. Le righe sono conservate per 365 giorni (valore predefinito) e sono visibili solo a te.

## 9. Account: lingua, tema, password, 2FA e Telegram

### Lingua e aspetto

In *Account > Lingua e aspetto* scegli e poi premi *Salva preferenze*:

| Campo | Valori | Spiegazione |
|---|---|---|
| *Lingua* | *Automatico*, *English*, *Italiano* | Lingua delle pagine e dei tuoi messaggi Telegram. *Automatico* segue la lingua del browser; se non è né italiano né inglese, usa l'inglese. |
| *Tema* | *Automatico*, *Chiaro*, *Scuro* | Colori delle pagine. *Automatico* segue l'impostazione del telefono o del computer. |
| *Separatore CSV* | *Automatico*, *Virgola*, *Punto e virgola*, *Tabulazione*, *Barra verticale*, *Altro carattere* | Separatore del file esportato. *Automatico* usa il punto e virgola in italiano e la virgola in inglese, come si aspetta Excel. Con *Altro carattere* inserisci un solo *Carattere*, per esempio `#`: non si possono usare lettere, cifre, spazi, virgolette, apostrofi e `_`. |

Le preferenze sono personali e valgono su tutti i tuoi dispositivi. Il browser le ricorda anche per la pagina di accesso. In fondo alla pagina *Accedi* puoi cambiare lingua prima di entrare: la scelta diventa la tua preferenza.

Cambiando lingua cambiano anche gli esiti già presenti nello storico. Restano in inglese il log del container, i comandi di ripristino, i nomi delle colonne CSV e i messaggi di errore che arrivano dal sistema o da Telegram.

### Password

*Account > Cambia password*. Servono la password attuale e la nuova (almeno 10 caratteri), da ripetere due volte.

### Autenticazione a due fattori

*Account > Autenticazione a due fattori* mostra quanti codici di recupero restano. Se cambi telefono o finisci i codici di recupero, premi *Cambia app di autenticazione*, inserisci la password e configura la nuova app come al primo accesso: la vecchia voce nell'app e i vecchi codici di recupero smettono di funzionare.

Se hai perso il telefono e i codici di recupero, chiedi all'amministratore di usare *Reimposta 2FA*.

### Notifiche Telegram

Per riceverle, l'amministratore deve aver configurato il bot (vedi [Impostazioni](#impostazioni)). I passi principali di tutta la configurazione sono nel [README, sezione Telegram](../README.it.md#5-telegram).

1. *Account > Collega Telegram*.
2. Premi il link *Apri @nomebot in Telegram* e poi *Avvia* (*Start*) nella chat del bot. Se non succede nulla, invia al bot il messaggio `/start` seguito dal codice indicato nella pagina.
3. Torna in Local-WoL e premi *Completa il collegamento*. Il bot ti scrive *Local-WoL è collegato a questa chat*.

In *Messaggi da ricevere* scegli e poi premi *Salva scelta*:

| Scelta | Cosa arriva |
|---|---|
| *Tutti* | Avvio ed esito di ogni accensione |
| *Solo errori* | Solo le accensioni non riuscite e quelle pianificate che sono saltate |
| *Solo pianificazioni* | Avvio ed esito delle accensioni pianificate, non di quelle avviate con il pulsante |

*Account* mostra anche l'ultimo messaggio consegnato oppure, in rosso, l'ultimo non consegnato con il motivo. Vedi solo gli errori dei tuoi messaggi, e nessun altro li vede: gli amministratori vedono solo i problemi generali del bot.

Messaggi che puoi ricevere:

| Messaggio | Quando |
|---|---|
| ⏳ *Nome: pacchetto di accensione inviato* | Pacchetto inviato a un host spento con controllo |
| ⏳ *Accensione di N host: ...* | Più host accesi insieme, da un gruppo o da una pianificazione |
| ✅ *OK Nome: Acceso dopo N secondi* | L'host ha risposto |
| ✅ *OK Nome: Già acceso* | L'host era già acceso |
| ❌ *KO Nome: Nessuna risposta entro N secondi* | Nessuna risposta |
| ❌ *KO Nome (pianificata): Saltata l'accensione...* | Pianificazione saltata |
| 📨 *Inviato Nome: Pacchetto inviato a ...* | Host senza controllo |

*Invia messaggio di prova* verifica il collegamento; *Scollega* interrompe le notifiche.

## 10. Amministrazione

Le pagine *Utenti*, *Impostazioni* e *Backup* compaiono solo agli amministratori.

### Utenti

- **Creare un utente**: inserisci *Nuovo nome utente* (2-40 caratteri tra lettere, cifre e `. _ - @`), spunta *Amministratore* se serve, premi *Crea utente*. Compare la password temporanea da comunicare all'utente: viene mostrata solo in quel momento.
- **Gestisci**, per ogni altro utente:

| Azione | Effetto |
|---|---|
| *Reimposta password* | Nuova password temporanea; l'utente la cambia al primo accesso. Scollega i suoi dispositivi. |
| *Reimposta 2FA* | Rimuove l'app di autenticazione e i codici di recupero; l'utente la configura di nuovo all'accesso. |
| *Rendi amministratore* / *Togli amministratore* | Assegna o toglie il ruolo |
| *Disabilita* / *Abilita* | Blocca o riattiva l'accesso. Le sue pianificazioni non partono finché è disabilitato. |
| *Elimina* | Elimina l'utente con host, pianificazioni e storico. Non si può annullare. |

Il proprio account non si gestisce da questa pagina, per evitare di chiudersi fuori. L'elenco mostra per ogni utente ruolo, stato, password temporanea o 2FA mancante e ultimo accesso, mai i suoi host.

Se tutti gli amministratori restano chiusi fuori, il ripristino si fa dal NAS: vedi *Manutenzione* nel [README](../README.it.md).

### Impostazioni

- **Bot Telegram**: crea un bot scrivendo a @BotFather in Telegram (`/newbot`) e incolla il token in *Token del bot*. Il token viene verificato con Telegram e non viene più mostrato. Cambiando bot, tutti gli utenti devono ricollegare la propria chat. *Rimuovi bot* disattiva le notifiche per tutti. Un avviso rosso segnala i problemi generali del bot, come un token non valido o Telegram non raggiungibile; non mostra mai host o dati degli altri utenti.
- **Reti in cui Local-WoL può accendere direttamente**: le reti a cui Local-WoL è collegato, con il relativo broadcast. Gli host di queste reti si accendono senza configurazioni aggiuntive. Se compare solo un indirizzo `172.x.x.x`, il container non è collegato alla LAN.
- Un avviso rosso segnala se il ping non funziona nel container.

### Backup

Un backup è un solo file con i dati di tutti gli utenti, le impostazioni e i certificati. All'inizio viene eseguito ogni giorno alle 03:00 nella cartella del NAS, conservando 7 copie.

La pagina mostra l'esito dell'*Ultimo backup* per ogni destinazione e la data del prossimo. *Esegui backup ora* ne crea uno subito, con le impostazioni salvate: usalo per verificare una nuova destinazione.

| Campo | Spiegazione |
|---|---|
| *Backup automatico* | Attiva o disattiva il backup programmato. *Esegui backup ora* funziona sempre. |
| *Ripetizione*, *Ora* | Ogni giorno o un giorno alla settimana. Se a quell'ora Local-WoL è fermo, il backup viene eseguito appena riparte. |
| *Copie da conservare* | Da 1 a 365, in ogni destinazione. I backup più vecchi vengono eliminati; gli altri file non vengono mai toccati. |
| *Password di cifratura* | Facoltativa, almeno 12 caratteri. Senza, chi ha il file può leggere i dati. **Se la perdi, il backup non si può aprire.** Consigliata per condivisioni e S3. |
| *Cartella del NAS* | `/data/backups`, oppure `/backup` se è collegata un'altra cartella (README, sezione Backup) |
| *Condivisione di rete* | *Server*, *Cartella condivisa*, *Sottocartella* facoltativa, *Nome utente* e *Password* di un utente che può scriverci |
| *Storage S3* | *Indirizzo* senza il bucket, *Regione*, *Bucket* esistente, *Sottocartella* facoltativa, *Chiave di accesso* e *Chiave segreta*. La chiave deve poter scrivere, elencare ed eliminare. |
| *La tua password* | Quella con cui accedi, chiesta a ogni salvataggio |

Puoi usare più destinazioni insieme: se una non funziona, le altre ricevono comunque il backup. Le password salvate non vengono mai mostrate: lascia vuoto il campo per mantenerle. Se un backup non riesce, gli amministratori collegati a Telegram ricevono un messaggio.

**Ripristinare un backup.** Si fa dal NAS in SSH e sostituisce i dati di tutti gli utenti:

1. Copia il file nella cartella `backups`, dentro la cartella `local-wol`. Se si trova sulla condivisione di rete o su S3, prima scaricalo.
2. Esegui `docker exec -it local-wol python -m localwol.cli restore NOME_FILE`. Se il file è cifrato, inserisci la sua password. Se il file è danneggiato o la password è sbagliata, non cambia nulla. Se compare *Permission denied*, riavvia il container, che sistema i permessi, e ripeti.
3. Riavvia il container. I dati precedenti restano nella cartella `before-restore-<data>`: eliminala quando sei sicuro che non serva più.

## 11. Risoluzione dei problemi

| Problema | Causa probabile | Soluzione |
|---|---|---|
| Il browser segnala il certificato non valido | Certificato generato da Local-WoL | Prosegui; per eliminare l'avviso l'amministratore può installare un certificato proprio (README, sezione HTTPS) |
| *Apri questa pagina con https://* | Pagina aperta in http | Usa l'indirizzo che inizia con `https://` |
| Codice 2FA rifiutato con *orologio ... avanti/indietro* | Ora del NAS o del telefono sbagliata | Sul NAS: *Pannello di controllo > Sistema > Ora*, sincronizzazione automatica con un server NTP. Sul telefono: data e ora automatiche. |
| Codice 2FA rifiutato con *non è valido* | Voce sbagliata nell'app o codice scaduto | Usa la voce *Local-WoL (tuo nome utente)* e il codice attuale |
| *Troppi tentativi non riusciti* | Troppi tentativi sbagliati | Attendi 15 minuti |
| L'host non si accende (esito *KO*) | Computer non predisposto | Verifica WoL nel BIOS e nella scheda di rete, collegamento via cavo, Avvio rapido disattivato su Windows |
| L'host non si accende ed è in un'altra VLAN | Il broadcast non attraversa il router | Inserisci l'*Indirizzo di broadcast* della VLAN e abilita l'inoltro sul router, oppure collega Local-WoL a quella VLAN |
| L'host si accende ma l'esito è *KO* | Il controllo non riesce a raggiungerlo | Con *Ping* su Windows: passa a *Porta TCP* 3389. Verifica che il firewall tra le reti permetta il controllo. Se l'avvio è lento aumenta l'*Attesa massima* dell'host. |
| Stato *Spento* su un host acceso | Come sopra, o porta chiusa | Scegli una porta realmente aperta o il ping |
| *Il nome ... non è noto al server DNS* | Nome non registrato nel DNS, nome breve, nome `.local` o NetBIOS | Usa il nome completo registrato nel DNS del router o l'IP. Per i nomi brevi l'amministratore può impostare `dns_search` nel compose. |
| *Saltata l'accensione...* nello storico | Local-WoL era fermo all'orario programmato | Verifica che il NAS e il container restino accesi a quell'ora |
| Nessun messaggio Telegram | Chat non collegata, bot rimosso o NAS senza accesso a Internet | *Account > Invia messaggio di prova*; se fallisce, il messaggio indica il motivo. Controlla anche la scelta in *Messaggi da ricevere*. |
| Excel mostra il CSV in una sola colonna | Separatore diverso da quello atteso da Excel | Cambia *Separatore CSV* in *Account* ed esporta di nuovo |
| Backup: *La cartella ... non è utilizzabile* | Cartella non collegata o senza permessi | Controlla la riga `/backup` del file compose e ricrea l'applicazione |
| Backup: *La condivisione di rete non è utilizzabile* o *ha rifiutato il nome utente o la password* | Dati sbagliati o server spento | Controlla server, nome della condivisione, nome utente e password, e che SMB 2 o 3 sia attivo |
| Backup: *Lo storage S3 non è utilizzabile* | Indirizzo, regione, bucket o chiave sbagliati | Verificali presso il fornitore, insieme ai permessi della chiave |
| *Questa pagina è scaduta* | Pagina aperta da molto tempo | Ricarica la pagina e ripeti l'operazione |
