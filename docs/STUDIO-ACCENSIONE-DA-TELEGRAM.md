# Studio di fattibilità: accendere gli host dalla chat Telegram

Versione di riferimento: Local-WoL 1.4.0. Data: 24 dicembre 2026. Stato: **solo studio**, nessuna modifica al codice.

## 1. Sintesi

**È fattibile**, senza esporre Local-WoL su Internet e senza servizi aggiuntivi, ricevendo i comandi con il *long polling* della Bot API di Telegram: è il container a interrogare Telegram, nessuna connessione entra dall'esterno.

Il punto critico non è tecnico ma di **sicurezza**: oggi accendere un host richiede password e codice 2FA; dalla chat basterebbe avere accesso all'account Telegram dell'utente. Per questo la funzione va proposta disattivata per impostazione predefinita, attivabile dall'amministratore e da ciascun utente, con le contromisure descritte al paragrafo 6.

Stima dell'impegno: 2-3 giorni di sviluppo e test, più la documentazione.

## 2. Come funzionerebbe per l'utente

1. L'utente ha già collegato la propria chat in *Account* (come oggi per le notifiche) e ha attivato l'opzione *Allow waking from Telegram*.
2. Nella chat del bot invia `/hosts` (oppure lo sceglie dal menu dei comandi).
3. Il bot risponde con l'elenco dei suoi host, uno per riga, ciascuno con il pulsante *⚡ Wake* e lo stato acceso/spento se disponibile.
4. L'utente preme il pulsante. A scelta (da decidere, paragrafo 9): l'accensione parte subito, oppure il bot chiede conferma con *Confirm* / *Cancel*.
5. Partono la stessa procedura e le stesse notifiche del pulsante *WoL* (⏳, poi ✅ OK o ❌ KO). Lo storico registra l'origine *Telegram*.

Comandi proposti:

| Comando | Effetto |
|---|---|
| `/hosts` | Elenco degli host con pulsanti di accensione |
| `/status` | Stato acceso/spento degli host con un controllo configurato |
| `/wake nome` | Accende l'host con quel nome (alternativa ai pulsanti) |
| `/help` | Elenco dei comandi |

## 3. Come ricevere i comandi: long polling o webhook

La Bot API offre due modi per ricevere i messaggi degli utenti.

| | Long polling (`getUpdates`) | Webhook (`setWebhook`) |
|---|---|---|
| Direzione | Local-WoL chiama Telegram (in uscita) | Telegram chiama Local-WoL (in ingresso) |
| Esposizione su Internet | Nessuna | Serve un indirizzo HTTPS pubblico raggiungibile da Telegram, sulle porte 443, 80, 88 o 8443 |
| Certificato | Non serve | Valido, oppure autofirmato caricato su Telegram |
| Compatibile con "solo LAN o VPN" | **Sì** | No |
| Latenza | Circa 1 secondo | Immediata |

**Scelta: long polling.** Il webhook contraddice il requisito di non esporre l'app su Internet.

Vincoli del long polling da rispettare:

- **Un solo lettore per bot.** `getUpdates` non funziona se è impostato un webhook, e due programmi che leggono con lo stesso token entrano in conflitto: Telegram risponde con l'errore 409 *Conflict: terminated by other getUpdates request*. Quindi: un solo Local-WoL per bot; un'istanza di prova deve usare un bot diverso; il bot non va condiviso con altri programmi (Home Assistant, Node-RED...).
- **Conferma degli aggiornamenti.** Un aggiornamento è considerato ricevuto quando si chiama `getUpdates` con un `offset` maggiore del suo identificativo. L'ultimo offset va salvato nel database, per non rielaborare i comandi dopo un riavvio.
- **Comandi vecchi.** Telegram conserva gli aggiornamenti non letti fino a 24 ore. Se il NAS resta spento, alla ripartenza arriverebbero comandi di ore prima: vanno scartati quelli più vecchi di una soglia (proposta: 2 minuti), avvisando l'utente.
- **Collegamento della chat.** Oggi il collegamento in *Account* legge `getUpdates` su richiesta. Con un lettore permanente le due letture entrerebbero in conflitto: il collegamento va spostato dentro il lettore (gestione di `/start codice`).

## 4. Requisiti tecnici

**Rete e sistema**

- Il container deve raggiungere `api.telegram.org` sulla porta 443 in uscita (già necessario oggi per le notifiche), con DNS funzionante.
- Ora del NAS sincronizzata (già necessaria per la 2FA e per scartare i comandi vecchi).
- Una sola istanza di Local-WoL per bot (vedi sopra).

**Applicazione** (componenti da aggiungere)

| Componente | Descrizione |
|---|---|
| Lettore Telegram | Thread in background con `getUpdates` in long polling (timeout circa 50 secondi), offset persistente, ripresa con attesa crescente dopo errori di rete, gestione degli errori 409 e 429 |
| Gestione comandi | `/start codice`, `/hosts`, `/status`, `/wake`, `/help`; solo chat private; `setMyCommands` per il menu dei comandi |
| Pulsanti | Tastiera *inline* sotto il messaggio; ogni pulsante porta un dato di massimo 64 byte, per esempio `w:42:9f3a` (host e codice monouso). Dopo la pressione, `answerCallbackQuery` chiude l'indicatore di attesa e il messaggio viene aggiornato. |
| Autorizzazione | A ogni comando: chat → utente collegato, utente attivo, opzione attiva, host di proprietà dell'utente. Il controllo va fatto sempre lato server, mai fidandosi dei dati del pulsante. |
| Impostazioni | Interruttore globale per l'amministratore; opzione per utente, disattivata di default; eventuale conferma obbligatoria |
| Storico | Nuova origine *Telegram*; il dettaglio indica la chat |
| Interfaccia web | Testi e aiuti per le nuove opzioni; indicazione dello stato del lettore in *Settings* (attivo, ultimo contatto, ultimo errore) |
| Test | Simulazione della Bot API: comandi, pulsanti, autorizzazioni, comandi vecchi, conflitti, riavvii |
| Documentazione | Manuale d'uso e README |

**Già disponibile e riutilizzabile**: collegamento utente ↔ chat, invio dei messaggi, procedura di accensione con esito e notifiche, protezione contro accensioni doppie dello stesso host, storico.

**Limiti di Telegram**: circa un messaggio al secondo per chat e circa 30 al secondo in totale. Per un uso personale non sono un problema, ma il lettore deve rispettare le risposte 429 (attesa indicata da Telegram).

## 5. Prerequisiti lato utente e amministratore

- Bot già configurato in *Settings* e chat collegata in *Account*.
- Bot dedicato a Local-WoL, non usato da altri programmi.
- Verifica in due passaggi attiva sull'account Telegram di ogni utente (*Impostazioni > Privacy e sicurezza > Verifica in due passaggi*) e blocco con codice dell'app Telegram.
- Decisioni sulle politiche (paragrafo 9).

## 6. Sicurezza

### Rischi

| Rischio | Descrizione |
|---|---|
| Aggiramento della 2FA | Chi controlla l'account Telegram o il telefono sbloccato dell'utente può accendere i suoi host senza password né codice Local-WoL |
| Furto del token del bot | Con il token si possono leggere i comandi diretti al bot (rubandoli a Local-WoL) e scrivere agli utenti fingendosi il bot. Non si possono però inviare a Local-WoL comandi a nome di un utente. |
| Riservatezza | Le chat con i bot non sono cifrate end-to-end: sono "cloud chat" con cifratura tra client e server, quindi Telegram può leggerne il contenuto |
| Comandi ritardati | Comandi in coda durante un'interruzione eseguiti ore dopo |
| Abuso | Pressioni ripetute o comandi automatici |

### Contromisure proposte

1. Funzione **disattivata di default**, sia a livello globale (amministratore) sia per utente.
2. **Solo chat private** già collegate; gruppi e canali ignorati.
3. **Conferma** prima dell'accensione (consigliata), con pulsanti monouso che scadono dopo pochi minuti.
4. **Scarto dei comandi vecchi** e notifica all'utente.
5. **Limite di frequenza** per utente (es. 10 comandi al minuto) e protezione esistente contro le accensioni doppie.
6. **Messaggi minimi**: solo nome e stato degli host, mai MAC, indirizzi IP o dettagli di rete.
7. **Storico completo** con origine *Telegram*; ogni accensione resta notificata.
8. **Revoca immediata**: *Disconnect* in *Account*, disattivazione dell'utente o rimozione del bot.
9. Token del bot conservato come oggi (solo nel database, mai mostrato) e cartella dati protetta.

Non consigliato: chiedere un PIN nella chat. Resterebbe scritto nella cronologia della chat, salvata sui server di Telegram, e aggiungerebbe poca protezione.

## 7. Alternative valutate

| Alternativa | Valutazione |
|---|---|
| Webhook | Scartata: richiede di esporre Local-WoL su Internet |
| Telegram Mini App (pagina web dentro Telegram) | Scartata per ora: la pagina deve essere raggiungibile dal telefono in HTTPS con un certificato valido, quindi funzionerebbe solo in VPN e con un certificato riconosciuto |
| Interfaccia web tramite VPN (situazione attuale) | Più sicura (password + 2FA), ma richiede di attivare la VPN |
| Bot esterno separato da Local-WoL | Scartato: duplicherebbe utenti, host e autorizzazioni |

## 8. Casi limite da gestire

- Utente che blocca il bot: Telegram risponde 403, la chat va considerata scollegata.
- Bot sostituito in *Settings*: le chat vanno ricollegate (comportamento già presente).
- Nome host ambiguo con `/wake`: chiedere quale, mostrando i pulsanti.
- Host eliminato dopo l'invio dell'elenco: il pulsante risponde "host non più disponibile".
- Utente disabilitato o eliminato: comandi ignorati con un messaggio generico.
- Container riavviato durante un'accensione: comportamento già gestito (l'accensione viene chiusa come interrotta).

## 9. Decisioni da prendere prima dello sviluppo

1. Conferma obbligatoria prima di ogni accensione, facoltativa per utente, o assente?
2. Chi può usare la funzione: tutti gli utenti che la attivano, o solo quelli abilitati dall'amministratore?
3. Soglia per scartare i comandi vecchi (proposta: 2 minuti).
4. Comandi da includere nella prima versione (proposta: `/hosts`, `/status`, `/help`; `/wake nome` in seguito).
5. Mostrare lo stato acceso/spento nell'elenco (richiede un controllo per host a ogni `/hosts`)?

## 10. Piano di realizzazione proposto

1. Lettore Telegram con offset persistente e spostamento del collegamento chat al suo interno.
2. Comandi in sola lettura (`/hosts`, `/status`, `/help`).
3. Pulsanti di accensione con autorizzazione, conferma, scarto dei comandi vecchi e limite di frequenza.
4. Impostazioni globali e per utente, stato del lettore in *Settings*, origine *Telegram* nello storico.
5. Test automatici e prova con un bot di test; aggiornamento di manuale e README.

## Fonti

- Telegram Bot API, `getUpdates` e `setWebhook`: https://core.telegram.org/bots/api#getupdates
- Telegram Bot API, `InlineKeyboardButton` (limite di 64 byte): https://core.telegram.org/bots/api#inlinekeyboardbutton
- Telegram Bots FAQ (limiti di invio, polling e webhook insieme): https://core.telegram.org/bots/faq
- Funzioni dei bot (tastiere inline, comandi, deep link, verifica delle autorizzazioni): https://core.telegram.org/bots/features
- Cifratura delle cloud chat e delle secret chat: https://core.telegram.org/techfaq
- Errore 409 con due lettori sullo stesso token, esempio: https://community.openhab.org/t/telegram-exception-getupdates-failed-with-error-code-409/149661
