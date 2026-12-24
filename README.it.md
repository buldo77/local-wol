# Local-WoL

[English](README.md) · **Italiano**

**Documentazione:** [Manuale d'uso](docs/MANUALE.md) · [User manual](docs/MANUAL.md) · [Studio: accensione da Telegram](docs/STUDIO-ACCENSIONE-DA-TELEGRAM.md)

Applicazione web multiutente per inviare comandi Wake-on-LAN, pensata per QNAP Container Station (x86-64). Un solo container, dati in SQLite. Interfaccia in italiano e inglese, tema chiaro e scuro, usabile anche da smartphone. La versione è indicata in fondo a ogni pagina.

## 1. Pubblicare l'immagine

**Con GitHub (consigliato).** Crea un repository chiamato `local-wol`, carica questi file nel branch `main` (compresa la cartella nascosta `.github`) e attendi il workflow *Publish image*: esegue i test e pubblica `ghcr.io/TUO_UTENTE/local-wol:latest`. Il pacchetto nasce privato: rendilo pubblico dalle sue impostazioni su GitHub, oppure aggiungi `ghcr.io` ai registry di Container Station con un token che abbia il permesso `read:packages`.

**A mano, da un PC con Docker** (vale anche per Docker Hub, cambiando il nome):

```sh
docker build --platform linux/amd64 -t ghcr.io/TUO_UTENTE/local-wol:latest .
docker push ghcr.io/TUO_UTENTE/local-wol:latest
```

## 2. Installare su Container Station

1. Crea la cartella `local-wol` nella condivisa `Container`. Usala solo per questa app: all'avvio il container ne cambia il proprietario.
2. Scegli il file compose:

| File | Indirizzo dell'app | Quando usarlo |
|---|---|---|
| `compose.yaml` | IP LAN proprio, scelto da te | Caso normale |
| `compose.dhcp.yaml` | IP LAN proprio, dal DHCP | Se riservi l'IP sul router |
| `compose.host.yaml` | IP del NAS, porta 8443 | Se il NAS è già su tutte le VLAN |

3. Modifica le righe `EDIT`: IP libero, scheda di rete del NAS, subnet e gateway.
4. In Container Station apri *Applications > Create*, incolla il contenuto e crea l'applicazione.
5. Il log del container riporta l'indirizzo da aprire e la password temporanea di `local-admin`. La password compare **solo al primo avvio con la cartella dati vuota**: ricreare il container o riscaricare l'immagine non la fa ricomparire. In quel caso il log elenca gli amministratori esistenti; usa il comando di ripristino descritto in *Manutenzione*.

**Quale scheda di rete?** La stessa usata dalle altre applicazioni in bridge. In SSH, `ip -4 addr` mostra quale interfaccia ha l'IP del NAS (`eth0`, `br0`, `bond0`, `qvs0`...); `docker network ls` mostra le reti `qnet` già create, che di solito contengono il nome della scheda. Se la creazione segnala una rete già esistente o sovrapposta, riusa quella esistente:

```yaml
networks:
  lan:
    external: true
    name: qnet-static-eth0-xxxxxx      # nome letto da docker network ls
```

## 3. HTTPS

L'app risponde in HTTPS con un certificato generato da lei, quindi al primo accesso il browser mostra un avviso: è normale, prosegui. Con `compose.yaml` e `compose.dhcp.yaml` anche `http://` porta alla pagina sicura.

Per eliminare l'avviso metti un tuo certificato in `local-wol/tls/` con i nomi `custom.crt` (catena completa) e `custom.key`, poi riavvia. Il certificato generato si rinnova a ogni avvio, se sta per scadere o se cambia l'indirizzo.

Non esporre l'app su Internet: da fuori usa la VPN.

`localhost` non funziona dalla Browser Station: anche lei è un container, e per lei `localhost` è sé stessa. Usa sempre l'indirizzo IP.

## 4. Host su altre VLAN

Il pacchetto WoL è un broadcast e non attraversa i router. Ci sono due strade.

**A. Collegare il container alla VLAN (consigliata).** In `compose.yaml` attiva i blocchi `vlan20`, uno per VLAN, con un IP libero di quella rete. Il NAS deve avere una scheda o un virtual switch su quella VLAN, con la porta dello switch in trunk. Lascia vuoto *Indirizzo di broadcast*: l'app invia su tutte le reti collegate, elencate in *Impostazioni*. L'app sarà raggiungibile anche da quella VLAN: limitala con il firewall se serve.

**B. Far inoltrare il broadcast al router.** In *Opzioni di rete* dell'host inserisci il broadcast della sua VLAN, es. `192.168.20.255`. Su un router Linux/OpenWrt (kernel 5.0 o successivo) abilita l'inoltro sull'interfaccia **da cui arriva** il pacchetto, cioè quella della LAN di Local-WoL:

```sh
sysctl -w net.ipv4.conf.all.bc_forwarding=1
sysctl -w net.ipv4.conf.br-lan.bc_forwarding=1     # br-lan = interfaccia verso Local-WoL
```

Rendi permanenti i valori in `/etc/sysctl.conf` e consenti nel firewall solo UDP porta 9 dall'IP di Local-WoL verso quella VLAN.

In entrambi i casi il controllo acceso/spento richiede che Local-WoL possa raggiungere l'host con ping o sulla porta TCP scelta. Windows di solito blocca il ping: usa la porta 3389 se Desktop remoto è attivo.

Per verificare l'arrivo del pacchetto, su una macchina della VLAN di destinazione: `tcpdump -ni eth0 udp port 9`.

## Controllo acceso/spento

Per ogni host si sceglie *Controllo acceso/spento*. L'indirizzo può essere un IP oppure un nome host: il nome viene chiesto al DNS a ogni controllo, quindi funziona anche se il DHCP cambia l'indirizzo.

| | Ping | TCP port |
|---|---|---|
| Cosa fa | Una richiesta ICMP echo, attesa massima 1 secondo | Apre una connessione verso la porta, attesa massima 1,5 secondi |
| Acceso se | L'host risponde al ping | La porta accetta la connessione |
| Limiti | Windows e molti firewall bloccano il ping in ingresso | Serve una porta davvero aperta: una porta chiusa conta come spento |
| Indica | La rete dell'host è attiva | Il servizio è pronto, es. 3389 = Desktop remoto, 22 = SSH |

**Quando avviene il controllo**
- **Dopo il WoL:** prima dell'invio controlla se l'host è già acceso. Poi invia il pacchetto e ricontrolla ogni 3 secondi, fino a `WAKE_TIMEOUT_SECONDS` (180). L'esito va nello storico e su Telegram.
- **Nella pagina Host:** finché la pagina è aperta e visibile, lo stato si aggiorna ogni 10 secondi, ogni 2 durante un'accensione. Le risposte vengono riusate per 8 secondi tra pagine aperte insieme.
- **A pagina chiusa** non avviene nessun controllo, e i cambi di stato non vengono registrati né notificati.

**DNS.** Con un IP LAN proprio il container usa i server DNS del NAS. Per i nomi brevi, come `pc-ufficio` invece di `pc-ufficio.casa.lan`, aggiungi nel compose `dns_search: [casa.lan]`. I nomi `.local` (mDNS) e i nomi NetBIOS di Windows non vengono risolti: usa il nome registrato nel DNS del router oppure l'IP.

## 5. Telegram

1. L'amministratore crea un bot con @BotFather e incolla il token in *Impostazioni*. Usa un bot dedicato, non condiviso con altri programmi.
2. Ogni utente collega la propria chat da *Account > Collega Telegram*.

Arriva un messaggio all'invio e uno con l'esito. Se l'host è già acceso o non ha un controllo configurato, il messaggio è uno solo. Il container deve poter raggiungere `api.telegram.org`.

## Come si comporta

- **Esito**: *OK* se l'host risponde entro il tempo massimo o era già acceso, *KO* se non risponde o l'invio fallisce, *Inviato* se manca il controllo online e l'esito non è verificabile.
- **Riservatezza**: ciascuno vede solo i propri host, pianificazioni e storico. L'app non li mostra nemmeno all'amministratore; chi amministra il NAS può però leggere il file del database.
- **Pianificazioni**: se il container è fermo all'ora prevista, l'accensione viene recuperata solo entro 5 minuti; altrimenti viene registrata come saltata nello storico e notificata su Telegram, anche se il fermo è durato più giorni (fino a 31). Un orario che non esiste per il passaggio all'ora legale (es. 02:30) viene eseguito un'ora dopo.
- **Lingua e tema**: ogni utente li sceglie in *Account*. In automatico seguono il browser e il dispositivo. Il log del container e i comandi di ripristino restano in inglese.
- **CSV**: gli host con un MAC già presente vengono aggiornati, e le colonne assenti dal file mantengono il valore attuale; se una riga è sbagliata non viene importato nulla.

## Variabili

| Nome | Predefinito | Significato |
|---|---|---|
| `PORT`, `BIND_ADDRESS` | `443`, `0.0.0.0` | Dove ascolta l'app |
| `HTTPS` | `true` | `false` solo dietro un reverse proxy HTTPS |
| `HTTP_REDIRECT_PORT` | spento | Porta che rimanda da `http://` a `https://` |
| `TLS_NAMES` | vuoto | Nomi DNS da includere nel certificato generato |
| `TZ` | `UTC` | Fuso orario delle pianificazioni |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | `local-admin`, generata | Usate solo al primo avvio: cambiarle dopo non modifica gli account esistenti |
| `REQUIRE_2FA` | `true` | Se `false`, il codice TOTP è facoltativo |
| `COOKIE_SECURE` | `true` | Accesso solo in HTTPS |
| `TRUST_PROXY` | `false` | `true` solo dietro un reverse proxy, per leggere l'IP del client |
| `WAKE_TIMEOUT_SECONDS` | `180` | Attesa massima della risposta |
| `SESSION_HOURS` | `12` | Dopo quanto tempo bisogna accedere di nuovo |
| `LOG_RETENTION_DAYS` | `365` | Conservazione dello storico |
| `WOL_INTERFACES` | tutte | Limita l'invio automatico, es. `qvs0,qvs1` |
| `PUID`, `PGID` | `1000` | Utente proprietario dei dati |

## Manutenzione

- **Aggiornamento**: pubblica la nuova immagine, scaricala dal NAS e ricrea l'applicazione. I dati restano nella cartella. Dopo l'aggiornamento controlla la versione in fondo alla pagina.
- **Passaggio da WoL Panel 1.0.0**: elimina la vecchia applicazione da Container Station, rinomina la cartella dati `wol-panel` in `local-wol` e crea quella nuova. Utenti, host e storico restano. Gli utenti dovranno solo accedere di nuovo.
- **Backup**: ferma il container e copia la cartella `local-wol`. Contiene la chiave HTTPS, il token Telegram e i segreti TOTP in chiaro: trattala come riservata.
- **Password temporanea non visibile, o amministratore bloccato fuori** (password o telefono persi): collegati al NAS in SSH ed esegui

  ```sh
  docker exec local-wol python -m localwol.cli list-users
  docker exec local-wol python -m localwol.cli reset-user local-admin
  ```

  Il primo comando elenca gli account. Il secondo stampa una nuova password temporanea e toglie la 2FA, che verrà configurata di nuovo all'accesso. Un account creato da una versione precedente alla 1.1.2 si chiama `admin`.
- **Ripartire da zero** (si perdono utenti, host e storico): elimina l'applicazione, svuota la cartella `local-wol` e crea di nuovo l'applicazione.
- **Aggiungere una lingua**: copia `localwol/it.py`, traduci i testi e registra la lingua in `localwol/i18n.py`. I test segnalano i testi mancanti.
- **Test**: `pip install -r requirements.txt pytest && python -m pytest`
