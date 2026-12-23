# Local-WoL

Applicazione web multiutente per inviare comandi Wake-on-LAN, pensata per QNAP Container Station (x86-64). Un solo container, dati in SQLite. Interfaccia in inglese, usabile anche da smartphone.

## 1. Installare su Container Station

1. Crea la cartella `local-wol` nella condivisa `Container`. Usala solo per questa app: all'avvio il container ne cambia il proprietario.
2. In `compose.yaml` sostituisci `YOUR_GITHUB_USER` con il tuo utente, in minuscolo.
3. In Container Station apri *Applications > Create*, incolla il contenuto di `compose.yaml` e crea l'applicazione.
4. Nel log del container trovi la password temporanea di `local-admin`.

## 2. HTTPS

Per impostazione predefinita l'app ascolta solo su `127.0.0.1:8099`, quindi si raggiunge esclusivamente dal reverse proxy del NAS (QTS 5.0 o successivo). In *Pannello di controllo > Servizi di rete e file > Accesso alla rete > Reverse Proxy* aggiungi una regola:

| | Protocollo | Host | Porta |
|---|---|---|---|
| Origine | HTTPS | il nome con cui apri il NAS, es. `nas.casa.lan` | una porta libera, es. `8443` |
| Destinazione | HTTP | `127.0.0.1` | `8099` |

Poi apri `https://nas.casa.lan:8443`. Se il proxy del NAS non raggiunge `127.0.0.1`, o se usi un proxy su un'altra macchina, imposta `BIND_ADDRESS` con l'indirizzo LAN del NAS.

Con `COOKIE_SECURE: "true"` l'accesso funziona solo in HTTPS. Per una prova veloce in HTTP metti `COOKIE_SECURE: "false"` e `BIND_ADDRESS: 0.0.0.0`, poi ripristina i valori. Non esporre l'app su Internet: da fuori usa la VPN.

## 3. Host su altre VLAN

Il pacchetto WoL è un broadcast e non attraversa i router. Ci sono due strade.

**A. Collegare il NAS alla VLAN (più semplice e affidabile).** Aggiungi al NAS un'interfaccia con un indirizzo su quella VLAN e configura la porta dello switch come trunk. Lascia vuoto *Broadcast address*: l'app invia su tutte le reti collegate, elencate in *Settings*. Attenzione: così il NAS è raggiungibile da quella VLAN, quindi limita i servizi esposti.

**B. Far inoltrare il broadcast al router.** In *Network options* dell'host inserisci il broadcast della sua VLAN, es. `192.168.20.255`. Su un router Linux/OpenWrt (kernel 5.0 o successivo) abilita l'inoltro sull'interfaccia **da cui arriva** il pacchetto, cioè quella della rete del NAS:

```sh
sysctl -w net.ipv4.conf.all.bc_forwarding=1
sysctl -w net.ipv4.conf.br-lan.bc_forwarding=1     # br-lan = interfaccia verso il NAS
```

Rendi permanenti i valori in `/etc/sysctl.conf` e consenti nel firewall solo UDP porta 9 dall'IP del NAS verso quella VLAN.

In entrambi i casi il controllo acceso/spento richiede che il NAS possa raggiungere l'host con ping o sulla porta TCP scelta. Windows di solito blocca il ping: usa la porta 3389 se Desktop remoto è attivo.

Per verificare l'arrivo del pacchetto, su una macchina della VLAN di destinazione: `tcpdump -ni eth0 udp port 9`.

## 4. Telegram

1. L'amministratore crea un bot con @BotFather e incolla il token in *Settings*. Usa un bot dedicato, non condiviso con altri programmi.
2. Ogni utente collega la propria chat da *Account > Connect Telegram*.

Arriva un messaggio all'invio e uno con l'esito. Se l'host è già acceso o non ha un controllo configurato, il messaggio è uno solo. Il NAS deve poter raggiungere `api.telegram.org`.

## Come si comporta

- **Esito**: *OK* se l'host risponde entro il tempo massimo o era già acceso, *KO* se non risponde o l'invio fallisce, *Sent* se manca il controllo online e l'esito non è verificabile.
- **Riservatezza**: ciascuno vede solo i propri host, pianificazioni e storico. L'app non li mostra nemmeno all'amministratore; chi amministra il NAS può però leggere il file del database.
- **Pianificazioni**: se il container è fermo all'ora prevista, l'accensione viene recuperata solo entro 5 minuti. Un orario che non esiste per il passaggio all'ora legale (es. 02:30) viene eseguito un'ora dopo.
- **CSV**: gli host con un MAC già presente vengono aggiornati, e le colonne assenti dal file mantengono il valore attuale; se una riga è sbagliata non viene importato nulla.

## Variabili

| Nome | Predefinito | Significato |
|---|---|---|
| `PORT`, `BIND_ADDRESS` | `8099`, `127.0.0.1` | Dove ascolta l'app |
| `TZ` | `UTC` | Fuso orario delle pianificazioni |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | `local-admin`, generata | Usate solo al primo avvio: cambiarle dopo non modifica gli account esistenti |
| `REQUIRE_2FA` | `true` | Se `false`, il codice TOTP è facoltativo |
| `COOKIE_SECURE` | `true` | Accesso solo in HTTPS |
| `TRUST_PROXY` | `true` | Legge l'IP del client dal reverse proxy. Metti `false` se l'app è raggiungibile direttamente |
| `WAKE_TIMEOUT_SECONDS` | `180` | Attesa massima della risposta |
| `SESSION_HOURS` | `12` | Dopo quanto tempo bisogna accedere di nuovo |
| `LOG_RETENTION_DAYS` | `365` | Conservazione dello storico |
| `WOL_INTERFACES` | tutte | Limita l'invio automatico, es. `qvs0,qvs1` |
| `PUID`, `PGID` | `1000` | Utente proprietario dei dati |

## Manutenzione

- **Aggiornamento**: pubblica la nuova immagine, scaricala dal NAS e ricrea l'applicazione. I dati restano nella cartella.
- **Passaggio da WoL Panel 1.0.0**: elimina la vecchia applicazione da Container Station, rinomina la cartella dati `wol-panel` in `local-wol` e crea quella nuova. Utenti, host e storico restano. Gli utenti dovranno solo accedere di nuovo.
- **Backup**: ferma il container e copia la cartella `local-wol`. Contiene il token Telegram e i segreti TOTP in chiaro: trattala come riservata.
- **Amministratore bloccato fuori** (password o telefono persi):

  ```sh
  docker exec local-wol python -m localwol.cli reset-user local-admin
  ```

- **Test**: `pip install -r requirements.txt pytest && python -m pytest`
