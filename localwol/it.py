"""Italian texts. The key is the English text as written in the code and in the templates."""

DATES = {
    "Mon": "Lun", "Tue": "Mar", "Wed": "Mer", "Thu": "Gio", "Fri": "Ven", "Sat": "Sab", "Sun": "Dom",
    "Jan": "gen", "Feb": "feb", "Mar": "mar", "Apr": "apr", "May": "mag", "Jun": "giu",
    "Jul": "lug", "Aug": "ago", "Sep": "set", "Oct": "ott", "Nov": "nov", "Dec": "dic",
}

TEXTS = {
    # Navigation and common words
    "Main menu": "Menu principale",
    "Hosts": "Host",
    "Schedules": "Pianificazioni",
    "History": "Storico",
    "Account": "Account",
    "Users": "Utenti",
    "Settings": "Impostazioni",
    "Sign out": "Esci",
    "Help": "Aiuto",
    "Cancel": "Annulla",
    "Never": "Mai",
    "Automatic": "Automatico",
    "Problem": "Problema",
    "This did not work": "Operazione non riuscita",
    "Go to hosts": "Vai agli host",

    # Sign in
    "Sign in": "Accedi",
    "Username": "Nome utente",
    "The name the administrator created for you. Upper and lower case count as the same letter.":
        "Il nome che l'amministratore ha creato per te. Maiuscole e minuscole sono equivalenti.",
    "Password": "Password",
    "After 5 wrong passwords in 15 minutes, signing in to this account is blocked for 15 minutes. If you forgot it, ask an administrator to reset it.":
        "Dopo 5 password sbagliate in 15 minuti, l'accesso a questo account viene bloccato per 15 minuti. Se l'hai dimenticata, chiedi a un amministratore di reimpostarla.",
    "Open this page with https://. Over http:// the browser does not keep you signed in.":
        "Apri questa pagina con https://. Con http:// il browser non mantiene l'accesso.",
    "Enter code": "Inserisci il codice",
    "Enter your code": "Inserisci il codice",
    "Open your authenticator app and enter the 6-digit code for Local-WoL. Without your phone, use one of your recovery codes.":
        "Apri l'app di autenticazione e inserisci il codice a 6 cifre di Local-WoL. Se non hai il telefono, usa uno dei codici di recupero.",
    "Code": "Codice",
    "The 6 digits shown now for Local-WoL (your user name) in the authenticator app, or a recovery code like abcde-12345. Every code works only once; app codes change every 30 seconds.":
        "Le 6 cifre mostrate in questo momento per Local-WoL (il tuo nome utente) nell'app di autenticazione, oppure un codice di recupero come abcde-12345. Ogni codice vale una sola volta; quelli dell'app cambiano ogni 30 secondi.",
    "Continue": "Continua",
    "Use another account": "Usa un altro account",
    "Wrong username or password.": "Nome utente o password errati.",
    "Too many failed attempts. Wait 15 minutes and try again.":
        "Troppi tentativi non riusciti. Attendi 15 minuti e riprova.",
    "Too many wrong codes. Wait 15 minutes and try again.": "Troppi codici sbagliati. Attendi 15 minuti e riprova.",
    "That code is not valid. Enter the code shown now for Local-WoL and your user name.":
        "Il codice non è valido. Inserisci quello mostrato in questo momento per Local-WoL e il tuo nome utente.",
    "That recovery code is not valid, or it was already used.":
        "Il codice di recupero non è valido o è già stato usato.",
    "This code was already used. Wait for the next one.": "Questo codice è già stato usato. Attendi il successivo.",
    "1 minute": "1 minuto",
    "{count} minutes": "{count} minuti",
    "The code is right, but the clock of the NAS is about {span} ahead of the clock of your phone. {advice}":
        "Il codice è giusto, ma l'orologio del NAS è avanti di circa {span} rispetto a quello del telefono. {advice}",
    "The code is right, but the clock of the NAS is about {span} behind the clock of your phone. {advice}":
        "Il codice è giusto, ma l'orologio del NAS è indietro di circa {span} rispetto a quello del telefono. {advice}",
    "Correct the time (on the NAS: Control Panel, System, Time; set it to synchronize automatically) and try again.":
        "Correggi l'ora (sul NAS: Pannello di controllo, Sistema, Ora; imposta la sincronizzazione automatica) e riprova.",
    "The page had expired. Try again.": "La pagina era scaduta. Riprova.",

    # Account
    "Language and appearance": "Lingua e aspetto",
    "Language": "Lingua",
    "Language of the pages and of your Telegram messages. Automatic follows the language of the browser.":
        "Lingua delle pagine e dei tuoi messaggi Telegram. Automatico segue la lingua del browser.",
    "Theme": "Tema",
    "Colours of the pages. Automatic follows the setting of the phone or computer you are using.":
        "Colori delle pagine. Automatico segue l'impostazione del telefono o del computer che stai usando.",
    "Light": "Chiaro",
    "Dark": "Scuro",
    "Save preferences": "Salva preferenze",
    "Preferences saved.": "Preferenze salvate.",
    "Change password": "Cambia password",
    "Choose your password": "Scegli la tua password",
    "The current password is temporary. Choose one that only you know.":
        "La password attuale è temporanea. Scegline una che conosci solo tu.",
    "Current password": "Password attuale",
    "The password you used to sign in: the temporary one, if an administrator has just created or reset your account.":
        "La password con cui hai effettuato l'accesso: quella temporanea, se un amministratore ha appena creato o reimpostato il tuo account.",
    "New password": "Nuova password",
    "At least {count} characters, different from the current one. A short sentence is easy to remember and hard to guess. Other devices are signed out after the change.":
        "Almeno {count} caratteri, diversa da quella attuale. Una breve frase è facile da ricordare e difficile da indovinare. Dopo il cambio gli altri dispositivi vengono scollegati.",
    "Repeat new password": "Ripeti la nuova password",
    "Type the new password again, to rule out typing mistakes.":
        "Scrivi di nuovo la nuova password, per escludere errori di battitura.",
    "The current password is wrong.": "La password attuale è sbagliata.",
    "The new password must have at least {count} characters.": "La nuova password deve avere almeno {count} caratteri.",
    "The two new passwords are different.": "Le due nuove password sono diverse.",
    "The new password must be different from the current one.":
        "La nuova password deve essere diversa da quella attuale.",
    "Password changed. Other devices have been signed out.":
        "Password cambiata. Gli altri dispositivi sono stati scollegati.",

    # Two-factor authentication
    "Two-factor authentication": "Autenticazione a due fattori",
    "On, with {count} recovery codes left.": "Attiva, codici di recupero rimasti: {count}.",
    "Off.": "Disattivata.",
    "Change authenticator": "Cambia app di autenticazione",
    "Turn on": "Attiva",
    "Turn off": "Disattiva",
    "Signed in as <strong>{name}</strong>. In the authenticator app this account appears as Local-WoL ({name}).":
        "Accesso effettuato come <strong>{name}</strong>. Nell'app di autenticazione questo account compare come Local-WoL ({name}).",
    "Scan this code with an authenticator app on your phone, for example Google Authenticator, Microsoft Authenticator or 2FAS.":
        "Inquadra questo codice con un'app di autenticazione sul telefono, per esempio Google Authenticator, Microsoft Authenticator o 2FAS.",
    "QR code for the authenticator app": "Codice QR per l'app di autenticazione",
    "Enter the key by hand": "Inserisci la chiave a mano",
    "Enter the 6-digit code that the app shows. The time on the NAS was {clock} when this page opened: if your phone is more than about 30 seconds ahead or behind, codes are refused.":
        "Inserisci il codice a 6 cifre mostrato dall'app. All'apertura di questa pagina l'ora del NAS era {clock}: se il telefono è avanti o indietro di più di 30 secondi circa, i codici vengono rifiutati.",
    "The 6 digits shown now under Local-WoL ({name}) in the app. If the code is refused, wait for the next one: the page keeps the same key, so you do not need to scan again.":
        "Le 6 cifre mostrate in questo momento sotto Local-WoL ({name}) nell'app. Se il codice viene rifiutato, attendi il successivo: la pagina mantiene la stessa chiave, quindi non serve inquadrare di nuovo il codice QR.",
    "Two-factor authentication is on. If you change phone, set up a new authenticator: the old one and the old recovery codes stop working.":
        "L'autenticazione a due fattori è attiva. Se cambi telefono, configura una nuova app di autenticazione: quella vecchia e i vecchi codici di recupero smettono di funzionare.",
    "Needed to confirm that it is you before the authenticator is replaced or turned off.":
        "Serve a confermare che sei tu, prima di sostituire o disattivare l'app di autenticazione.",
    "Set up new authenticator": "Configura una nuova app",
    "Two-factor authentication is off.": "Autenticazione a due fattori disattivata.",
    "Recovery codes": "Codici di recupero",
    "Save your recovery codes": "Salva i codici di recupero",
    "Two-factor authentication is on. If you lose your phone, each of these codes lets you sign in once. They are shown only now.":
        "L'autenticazione a due fattori è attiva. Se perdi il telefono, ognuno di questi codici permette un solo accesso. Vengono mostrati solo adesso.",
    "I have saved them": "Li ho salvati",

    # Telegram
    "Telegram notifications": "Notifiche Telegram",
    "Connected through @{bot}.": "Collegato tramite @{bot}.",
    "Connected.": "Collegato.",
    "You receive a message for every wake and its result.":
        "Ricevi un messaggio per ogni accensione e per il suo esito.",
    "Send test message": "Invia messaggio di prova",
    "Disconnect": "Scollega",
    "Set up the bot first, in <a href=\"{url}\">Settings</a>.":
        "Prima configura il bot nelle <a href=\"{url}\">Impostazioni</a>.",
    "Not available yet: an administrator has to set up the bot.":
        "Non ancora disponibili: un amministratore deve configurare il bot.",
    "Open @{bot} in Telegram": "Apri @{bot} in Telegram",
    "and press Start. If nothing happens, send it this message:":
        "e premi Avvia. Se non succede nulla, inviagli questo messaggio:",
    "Come back here.": "Torna qui.",
    "Finish connecting": "Completa il collegamento",
    "Get a message when a host is woken and when it answers, or does not.":
        "Ricevi un messaggio quando un host viene acceso e quando risponde, o non risponde.",
    "Connect Telegram": "Collega Telegram",
    "Telegram disconnected.": "Telegram scollegato.",
    "An administrator has to set up the Telegram bot first.":
        "Prima un amministratore deve configurare il bot Telegram.",
    "Local-WoL is connected to this chat.": "Local-WoL è collegato a questa chat.",
    "Telegram connected. You will receive every wake and its result.":
        "Telegram collegato. Riceverai ogni accensione e il suo esito.",
    "No message from you yet. Open the bot, press Start, then try again.":
        "Non è ancora arrivato un tuo messaggio. Apri il bot, premi Avvia e riprova.",
    "Test message from Local-WoL.": "Messaggio di prova da Local-WoL.",
    "Test message sent.": "Messaggio di prova inviato.",
    "Telegram answered: {reason}": "Risposta di Telegram: {reason}",
    "Telegram cannot be reached from the NAS": "Telegram non è raggiungibile dal NAS",
    "That does not look like a bot token from BotFather": "Non sembra il token di un bot creato con BotFather",

    # Hosts
    "Import": "Importa",
    "Export": "Esporta",
    "Add host": "Aggiungi host",
    "Edit host": "Modifica host",
    "Edit {name}": "Modifica {name}",
    "You have no hosts yet. Add the first machine to wake: you need its MAC address.":
        "Non hai ancora nessun host. Aggiungi la prima macchina da accendere: ti serve il suo indirizzo MAC.",
    "Checking": "Verifica in corso",
    "No online check": "Nessun controllo",
    "No address": "Nessun indirizzo",
    "WoL: wake {name}": "WoL: accendi {name}",
    "On": "Acceso",
    "Off": "Spento",
    "Waking, {seconds} s": "In accensione, {seconds} s",
    "Packet sent": "Pacchetto inviato",
    "Sending packet": "Invio del pacchetto",
    "The application cannot be reached. Check your connection or VPN":
        "L'applicazione non è raggiungibile. Controlla la connessione o la VPN",
    "Name": "Nome",
    "How the host appears in the list, in the history and in Telegram messages. Up to 60 characters.":
        "Come compare l'host nell'elenco, nello storico e nei messaggi Telegram. Fino a 60 caratteri.",
    "MAC address": "Indirizzo MAC",
    "Physical address of the network card that must receive the wake packet: 12 hexadecimal digits, with or without separators. On Windows run ipconfig /all and read Physical Address; on Linux run ip link. Use the wired card: Wi-Fi cards rarely wake up.":
        "Indirizzo fisico della scheda di rete che deve ricevere il pacchetto di accensione: 12 cifre esadecimali, con o senza separatori. Su Windows esegui ipconfig /all e leggi Indirizzo fisico; su Linux esegui ip link. Usa la scheda via cavo: quelle Wi-Fi raramente si accendono.",
    "IP address": "Indirizzo IP",
    "IP address or host name": "Indirizzo IP o nome host",
    "Used only by the online check, not to send the wake packet. Enter an IPv4 address or a name known to your DNS server, such as pc-office.home.lan. A name is looked up at every check, so it keeps working when the address changes. Leave empty if you do not need to know whether the host is on.":
        "Usato solo per il controllo acceso/spento, non per inviare il pacchetto. Inserisci un indirizzo IPv4 o un nome noto al server DNS, come pc-ufficio.casa.lan. Il nome viene cercato a ogni controllo, quindi funziona anche quando l'indirizzo cambia. Lascia vuoto se non ti serve sapere se l'host è acceso.",
    "192.168.1.20 or pc-office.home.lan": "192.168.1.20 o pc-ufficio.casa.lan",
    "Online check": "Controllo acceso/spento",
    "How Local-WoL finds out whether the host is on. None: no check, so a wake can only report Sent. Ping: the host answers to ping, which Windows blocks by default. TCP port: a service on the host accepts connections, which also shows that the system has finished starting.":
        "Come Local-WoL capisce se l'host è acceso. Nessuno: nessun controllo, quindi un'accensione può risultare solo Inviato. Ping: l'host risponde al ping, che Windows blocca per impostazione predefinita. Porta TCP: un servizio dell'host accetta connessioni, segno anche che il sistema ha finito di avviarsi.",
    "None": "Nessuno",
    "Ping": "Ping",
    "TCP port": "Porta TCP",
    "A port that accepts connections when the host is on: 3389 for Windows Remote Desktop, 22 for SSH, 445 for Windows file sharing, 8006 for Proxmox. A closed port counts as off.":
        "Una porta che accetta connessioni quando l'host è acceso: 3389 per Desktop remoto di Windows, 22 per SSH, 445 per la condivisione file di Windows, 8006 per Proxmox. Una porta chiusa conta come spento.",
    "Network options": "Opzioni di rete",
    "Broadcast address": "Indirizzo di broadcast",
    "Where the wake packet is sent. Leave empty to send it on every network Local-WoL is attached to{networks}. For a host on a VLAN that Local-WoL is not attached to, enter the broadcast address of that VLAN, for example 192.168.20.255: the router must be set to forward it.":
        "Dove viene inviato il pacchetto di accensione. Lascia vuoto per inviarlo su tutte le reti a cui Local-WoL è collegato{networks}. Per un host in una VLAN a cui Local-WoL non è collegato, inserisci l'indirizzo di broadcast di quella VLAN, per esempio 192.168.20.255: il router deve essere configurato per inoltrarlo.",
    "WoL port": "Porta WoL",
    "UDP port of the wake packet. 9 works with almost every network card; a few devices expect 7.":
        "Porta UDP del pacchetto di accensione. La 9 va bene per quasi tutte le schede di rete; alcuni dispositivi vogliono la 7.",
    "Notes": "Note",
    "Free text shown under the host, for example where it is or who uses it. Up to 200 characters.":
        "Testo libero mostrato sotto l'host, per esempio dove si trova o chi lo usa. Fino a 200 caratteri.",
    "Save host": "Salva host",
    "Delete host": "Elimina host",
    "Delete this host and its schedules?": "Eliminare questo host e le sue pianificazioni?",
    "Waking {name}.": "Accensione di {name} avviata.",
    "{name} is already being woken.": "{name} è già in fase di accensione.",
    "{name} saved.": "{name} salvato.",
    "{name} deleted, together with its schedules.": "{name} eliminato, insieme alle sue pianificazioni.",
    "You already have a host with this MAC address.": "Hai già un host con questo indirizzo MAC.",
    "{problem}, as seen from Local-WoL, so the online check will show it as off. Use the full name (for example pc.home.lan) or the IP address. See DNS in the guide.":
        "{problem}. Per Local-WoL l'host risulterà quindi sempre spento: usa il nome completo (per esempio pc.casa.lan) o l'indirizzo IP. Vedi DNS nella guida.",
    "{name} is on a network Local-WoL is not attached to, so the packet will not reach it. Enter the broadcast address of that network and allow it on the router.":
        "{name} è in una rete a cui Local-WoL non è collegato, quindi il pacchetto non lo raggiungerà. Inserisci l'indirizzo di broadcast di quella rete e consentine l'inoltro sul router.",

    # Errors in the values of a host
    "Name must have 1 to 60 characters": "Il nome deve avere da 1 a 60 caratteri",
    "MAC address must have 12 hexadecimal digits, for example 00:11:22:aa:bb:cc":
        "L'indirizzo MAC deve avere 12 cifre esadecimali, per esempio 00:11:22:aa:bb:cc",
    "That MAC address does not belong to a single network card":
        "Questo indirizzo MAC non appartiene a una singola scheda di rete",
    "{label} must be a number from 1 to 65535": "{label}: inserisci un numero da 1 a 65535",
    "{label} must be an IPv4 address, for example 192.168.1.20":
        "{label}: inserisci un indirizzo IPv4, per esempio 192.168.1.20",
    "IP address must belong to a machine on your network":
        "L'indirizzo IP deve appartenere a una macchina della tua rete",
    "Address must be an IPv4 address, for example 192.168.1.20, or a host name, for example pc-office.home.lan":
        "L'indirizzo deve essere un IPv4, per esempio 192.168.1.20, o un nome host, per esempio pc-ufficio.casa.lan",
    "Address must belong to a machine on your network": "L'indirizzo deve appartenere a una macchina della tua rete",
    "Broadcast address is not usable, for example enter 192.168.1.255":
        "L'indirizzo di broadcast non è utilizzabile: inserisci per esempio 192.168.1.255",
    "Online check must be none, ping or tcp": "Il controllo acceso/spento deve essere none, ping o tcp",
    "The online check needs the IP address or the host name":
        "Il controllo acceso/spento richiede l'indirizzo IP o il nome host",
    "Enter the TCP port to check, for example 3389 or 22":
        "Inserisci la porta TCP da controllare, per esempio 3389 o 22",
    "Notes can have up to 200 characters": "Le note possono avere fino a 200 caratteri",

    # Import
    "Import hosts": "Importa host",
    "Choose a CSV file whose first line has these column names. Only <code>name</code> and <code>mac</code> are required. The <code>ip</code> column also accepts a host name.":
        "Scegli un file CSV la cui prima riga contiene questi nomi di colonna. Solo <code>name</code> e <code>mac</code> sono obbligatorie. La colonna <code>ip</code> accetta anche un nome host.",
    "Office PC": "PC ufficio",
    "Desk by the window": "Scrivania vicino alla finestra",
    "A host whose MAC address you already have is updated; columns missing from the file keep their value. If any line is wrong, nothing is imported.":
        "Un host con un indirizzo MAC già presente viene aggiornato; le colonne assenti dal file mantengono il loro valore. Se anche una sola riga è sbagliata, non viene importato nulla.",
    "CSV file": "File CSV",
    "A file exported from Local-WoL or made with a spreadsheet and saved as CSV. Comma, semicolon and tab separators are all recognised. Up to 1 MB and 1000 hosts.":
        "Un file esportato da Local-WoL oppure creato con un foglio di calcolo e salvato come CSV. Sono riconosciuti i separatori virgola, punto e virgola e tabulazione. Fino a 1 MB e 1000 host.",
    "Choose a CSV file": "Scegli un file CSV",
    "The first line must contain the column names, at least name and mac":
        "La prima riga deve contenere i nomi delle colonne, almeno name e mac",
    "A file can contain up to {count} hosts": "Un file può contenere fino a {count} host",
    "same MAC address as line {line}": "stesso indirizzo MAC della riga {line}",
    "line {line}: {error}": "riga {line}: {error}",
    "The file is not a valid CSV: {error}": "Il file non è un CSV valido: {error}",
    "Nothing was imported. {errors}": "Non è stato importato nulla. {errors}",
    "Nothing was imported. {errors} (and {count} more)": "Non è stato importato nulla. {errors} (e altri {count})",
    "The file contains no hosts": "Il file non contiene host",
    "Import finished: {added} added, {updated} updated.":
        "Importazione completata: {added} aggiunti, {updated} aggiornati.",

    # Schedules
    "Add schedule": "Aggiungi pianificazione",
    "Edit schedule": "Modifica pianificazione",
    "Every day": "Ogni giorno",
    "Monday to Friday": "Dal lunedì al venerdì",
    "(off)": "(disattivata)",
    "Delete": "Elimina",
    "Delete this schedule?": "Eliminare questa pianificazione?",
    "No schedules yet. Add one to wake a host at a set time.":
        "Nessuna pianificazione. Aggiungine una per accendere un host a un'ora stabilita.",
    "Add a host first, then you can schedule when to wake it.":
        "Prima aggiungi un host, poi potrai pianificare quando accenderlo.",
    "Times are in the {zone} time zone, where it is now {now}.":
        "Gli orari sono nel fuso orario {zone}, dove ora sono le {now}.",
    "Host": "Host",
    "The host to wake. The wake works like the WoL button: the result goes to the history and, if connected, to Telegram.":
        "L'host da accendere. L'accensione funziona come il pulsante WoL: l'esito va nello storico e, se collegato, su Telegram.",
    "Repeat": "Ripetizione",
    "On chosen days: every week, on the days you select. Once: only on the chosen date; afterwards the schedule turns off and you can reuse it by choosing a new date.":
        "Nei giorni scelti: ogni settimana, nei giorni selezionati. Una volta: solo nella data scelta; poi la pianificazione si disattiva e puoi riusarla scegliendo una nuova data.",
    "On chosen days": "Nei giorni scelti",
    "Once": "Una volta",
    "Days": "Giorni",
    "Date": "Data",
    "The day of the single wake. It cannot be in the past.":
        "Il giorno dell'accensione singola. Non può essere nel passato.",
    "Time": "Ora",
    "Time of the wake, in the {zone} time zone. It starts within 10 seconds of that time. If Local-WoL is not running then, the wake is recorded as missed and notified on Telegram; it is still done if Local-WoL starts again within 5 minutes.":
        "Ora dell'accensione, nel fuso orario {zone}. Parte entro 10 secondi da quell'ora. Se in quel momento Local-WoL non è in funzione, l'accensione viene registrata come saltata e notificata su Telegram; viene comunque eseguita se Local-WoL riparte entro 5 minuti.",
    "Save schedule": "Salva pianificazione",
    "Enter a time, for example 07:30": "Inserisci un'ora, per esempio 07:30",
    "Enter the date": "Inserisci la data",
    "Date and time must be in the future": "Data e ora devono essere nel futuro",
    "Choose when to repeat": "Scegli quando ripetere",
    "Choose at least one day": "Scegli almeno un giorno",
    "Schedule for {name} saved.": "Pianificazione per {name} salvata.",
    "Choose a new date to use this schedule again.": "Scegli una nuova data per riusare questa pianificazione.",
    "Schedule deleted.": "Pianificazione eliminata.",

    # History, results and Telegram messages
    "Nothing here yet. Every wake you start or schedule is listed with its result.":
        "Ancora nulla. Qui compare ogni accensione avviata o pianificata, con il suo esito.",
    "Entries are kept for {count} days. Only you can see yours.":
        "Le righe sono conservate per {count} giorni. Le tue sono visibili solo a te.",
    "Show older": "Mostra precedenti",
    "Sent": "Inviato",
    "Waking": "In corso",
    "Waiting for an answer": "In attesa di risposta",
    "Schedule": "Pianificazione",
    "WoL button": "Pulsante WoL",
    "Already on": "Già acceso",
    "On after {seconds} seconds": "Acceso dopo {seconds} secondi",
    "Packet sent to {targets}. Result not verified: no online check set":
        "Pacchetto inviato a {targets}. Esito non verificato: nessun controllo impostato",
    "No answer within {seconds} seconds": "Nessuna risposta entro {seconds} secondi",
    "No answer within {seconds} seconds. {problem}": "Nessuna risposta entro {seconds} secondi. {problem}",
    "Packet not sent. {error}": "Pacchetto non inviato. {error}",
    "Unexpected error, see the container log": "Errore imprevisto, vedi il log del container",
    "Interrupted: the application restarted": "Interrotta: l'applicazione è stata riavviata",
    "Missed the wake of {when}: the application was not running":
        "Saltata l'accensione di {when}: l'applicazione non era in funzione",
    "Missed {count} wakes, from {first} to {last}: the application was not running":
        "Saltate {count} accensioni, da {first} a {last}: l'applicazione non era in funzione",
    "The name {name} is not known to the DNS server": "Il nome {name} non è noto al server DNS",
    "The name {name} points to {ip}, which is not a machine on your network":
        "Il nome {name} corrisponde a {ip}, che non è una macchina della tua rete",
    " (scheduled)": " (pianificata)",
    "⏳ {name}: wake packet sent{origin}": "⏳ {name}: pacchetto di accensione inviato{origin}",
    "📨 Sent": "📨 Inviato",

    # Users
    "New username": "Nuovo nome utente",
    "From 2 to 40 letters, digits or . _ - @. After creating the user you see a temporary password to give them: at the first sign-in they choose their own and set up two-factor authentication.":
        "Da 2 a 40 lettere, cifre o . _ - @. Dopo la creazione compare una password temporanea da comunicare all'utente: al primo accesso ne sceglierà una propria e configurerà l'autenticazione a due fattori.",
    "Administrator": "Amministratore",
    "Administrators create and manage users and set up the Telegram bot. Like everyone else, they cannot see the hosts, schedules or history of other users.":
        "Gli amministratori creano e gestiscono gli utenti e configurano il bot Telegram. Come tutti, non vedono gli host, le pianificazioni e lo storico degli altri utenti.",
    "Create user": "Crea utente",
    "User": "Utente",
    "disabled": "disabilitato",
    "temporary password": "password temporanea",
    "no two-factor": "senza 2FA",
    "Last sign-in: {when}": "Ultimo accesso: {when}",
    "Manage": "Gestisci",
    "You": "Tu",
    "Reset password": "Reimposta password",
    "Replace the password of {name}?": "Sostituire la password di {name}?",
    "Reset two-factor": "Reimposta 2FA",
    "Remove the authenticator of {name}?": "Rimuovere l'app di autenticazione di {name}?",
    "Make administrator": "Rendi amministratore",
    "Remove administrator": "Togli amministratore",
    "Disable": "Disabilita",
    "Enable": "Abilita",
    "Delete {name} with all their hosts, schedules and history?":
        "Eliminare {name} con tutti i suoi host, le pianificazioni e lo storico?",
    "Hosts, schedules and history are private: this page does not show them, not even to administrators.":
        "Host, pianificazioni e storico sono privati: questa pagina non li mostra, nemmeno agli amministratori.",
    "Temporary password": "Password temporanea",
    "{name} created": "{name}: utente creato",
    "{name} has a new password": "{name} ha una nuova password",
    "Give them this temporary password. It is shown only now, and they choose their own at the next sign-in.":
        "Comunica all'utente questa password temporanea. Viene mostrata solo adesso; al prossimo accesso ne sceglierà una propria.",
    "Back to users": "Torna agli utenti",
    "The username must have 2 to 40 letters, digits or . _ - @":
        "Il nome utente deve avere da 2 a 40 lettere, cifre o . _ - @",
    "The username {name} is already in use.": "Il nome utente {name} è già in uso.",
    "You cannot change your own account here. Use the Account page.":
        "Qui non puoi modificare il tuo account. Usa la pagina Account.",
    "Authenticator removed for {name}.": "App di autenticazione rimossa per {name}.",
    "{name} disabled.": "{name} disabilitato.",
    "{name} enabled.": "{name} abilitato.",
    "{name} is now an administrator.": "{name} ora è amministratore.",
    "{name} is no longer an administrator.": "{name} non è più amministratore.",
    "{name} deleted, with all their hosts, schedules and history.":
        "{name} eliminato, con tutti i suoi host, le pianificazioni e lo storico.",

    # Settings
    "Telegram bot": "Bot Telegram",
    "In use: @{bot}. Each user connects their own chat from the Account page.":
        "In uso: @{bot}. Ogni utente collega la propria chat dalla pagina Account.",
    "In Telegram, write to @BotFather, send <code>/newbot</code> and paste here the token you receive. Use a bot dedicated to this application.":
        "In Telegram scrivi a @BotFather, invia <code>/newbot</code> e incolla qui il token che ricevi. Usa un bot dedicato a questa applicazione.",
    "Bot token": "Token del bot",
    "New bot token": "Token del nuovo bot",
    "The token that @BotFather gives when you create the bot, like 123456789:AAE-... It is checked with Telegram before it is saved and it is never shown again. A different bot disconnects the chats of all users, who connect again from Account.":
        "Il token che @BotFather fornisce alla creazione del bot, come 123456789:AAE-... Viene verificato con Telegram prima di essere salvato e non viene più mostrato. Un bot diverso scollega le chat di tutti gli utenti, che le ricollegano da Account.",
    "Save bot": "Salva bot",
    "Remove bot": "Rimuovi bot",
    "Remove the bot? All users stop receiving notifications.":
        "Rimuovere il bot? Tutti gli utenti smetteranno di ricevere notifiche.",
    "Telegram bot @{bot} saved.": "Bot Telegram @{bot} salvato.",
    "Telegram bot removed.": "Bot Telegram rimosso.",
    "Networks Local-WoL can wake directly": "Reti in cui Local-WoL può accendere direttamente",
    "{interface}, address {address}": "{interface}, indirizzo {address}",
    "If your LAN is missing and you only see an address like 172.x.x.x, the container is on the NAT network and cannot wake anything: connect it to the LAN.":
        "Se la tua LAN non compare e vedi solo un indirizzo come 172.x.x.x, il container è sulla rete NAT e non può accendere nulla: collegalo alla LAN.",
    "No network found. Connect the container to the LAN with a bridge (qnet) network.":
        "Nessuna rete trovata. Collega il container alla LAN con una rete bridge (qnet).",
    "Ping does not work in this container, so hosts checked with ping always look off. Add the <code>NET_RAW</code> capability, or check a TCP port instead.":
        "Il ping non funziona in questo container, quindi gli host controllati con il ping risultano sempre spenti. Aggiungi la capability <code>NET_RAW</code> oppure usa il controllo su una porta TCP.",

    # Errors
    "This page has expired. Reload it and try again.": "Questa pagina è scaduta. Ricaricala e riprova.",
    "This page is for administrators only.": "Questa pagina è riservata agli amministratori.",
    "This page or item does not exist, or it was deleted.":
        "Questa pagina o questo elemento non esiste, oppure è stato eliminato.",
    "This address only accepts the buttons of the application.":
        "Questo indirizzo accetta solo i pulsanti dell'applicazione.",
    "The file is larger than 1 MB.": "Il file supera 1 MB.",
    "Something went wrong. The details are in the container log.":
        "Qualcosa è andato storto. I dettagli sono nel log del container.",
}
