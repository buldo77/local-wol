# Local-WoL

**English** · [Italiano](README.it.md)

**Documentation:** [User manual](docs/MANUAL.md) · [Manuale d'uso](docs/MANUALE.md) · [Study: waking hosts from Telegram (in Italian)](docs/STUDIO-ACCENSIONE-DA-TELEGRAM.md)

Multi-user web application that sends Wake-on-LAN commands, designed for QNAP Container Station (x86-64). A single container, data in SQLite. Interface in English and Italian, light and dark theme, also usable from a smartphone. The version is shown at the bottom of every page.

## 1. Publishing the image

**With GitHub (recommended).** Create a repository called `local-wol`, upload these files to the `main` branch (including the hidden `.github` folder) and wait for the *Publish image* workflow: it runs the tests and publishes `ghcr.io/YOUR_USER/local-wol:latest`. The package is created private: make it public from its settings on GitHub, or add `ghcr.io` to the registries of Container Station with a token that has the `read:packages` permission.

**By hand, from a PC with Docker** (also valid for Docker Hub, with a different name):

```sh
docker build --platform linux/amd64 -t ghcr.io/YOUR_USER/local-wol:latest .
docker push ghcr.io/YOUR_USER/local-wol:latest
```

## 2. Installing on Container Station

1. Create the folder `local-wol` in the `Container` shared folder. Use it only for this application: at startup the container changes its owner.
2. Choose the compose file:

| File | Address of the application | When to use it |
|---|---|---|
| `compose.yaml` | Its own LAN IP, chosen by you | Normal case |
| `compose.dhcp.yaml` | Its own LAN IP, from DHCP | If you reserve the IP on the router |
| `compose.host.yaml` | IP of the NAS, port 8443 | If the NAS is already on all the VLANs |

3. Change the lines marked `EDIT`: a free IP, the network adapter of the NAS, subnet and gateway.
4. In Container Station open *Applications > Create*, paste the content and create the application.
5. The container log shows the address to open and the temporary password of `local-admin`. The password appears **only at the first start with an empty data folder**: recreating the container or downloading the image again does not show it again. In that case the log lists the existing administrators; use the recovery command described in *Maintenance*.

**Which network adapter?** The same one used by your other applications in bridge mode. Over SSH, `ip -4 addr` shows which interface has the IP of the NAS (`eth0`, `br0`, `bond0`, `qvs0`...); `docker network ls` shows the `qnet` networks already created, whose name usually contains the adapter. If creation reports a network that already exists or overlaps, reuse the existing one:

```yaml
networks:
  lan:
    external: true
    name: qnet-static-eth0-xxxxxx      # name read from docker network ls
```

## 3. HTTPS

The application answers over HTTPS with a certificate it generates, so at the first visit the browser shows a warning: this is normal, go on. With `compose.yaml` and `compose.dhcp.yaml`, `http://` also leads to the secure page.

To remove the warning, put your own certificate in `local-wol/tls/` with the names `custom.crt` (full chain) and `custom.key`, then restart. The generated certificate is renewed at startup if it is about to expire or if the address changes.

Do not expose the application to the Internet: from outside, use a VPN.

`localhost` does not work from Browser Station: it is a container too, and for it `localhost` is itself. Always use the IP address.

## 4. Hosts on other VLANs

The WoL packet is a broadcast and does not cross routers. There are two ways.

**A. Attach the container to the VLAN (recommended).** In `compose.yaml` enable the `vlan20` blocks, one per VLAN, with a free IP of that network. The NAS must have an adapter or a virtual switch on that VLAN, with the switch port in trunk mode. Leave *Broadcast address* empty: the application sends on all the attached networks, listed in *Settings*. The application will also be reachable from that VLAN: restrict it with the firewall if needed.

**B. Let the router forward the broadcast.** In the *Network options* of the host enter the broadcast address of its VLAN, e.g. `192.168.20.255`. On a Linux/OpenWrt router (kernel 5.0 or later) enable forwarding on the interface the packet **comes from**, that is the one of the LAN of Local-WoL:

```sh
sysctl -w net.ipv4.conf.all.bc_forwarding=1
sysctl -w net.ipv4.conf.br-lan.bc_forwarding=1     # br-lan = interface towards Local-WoL
```

Make the values permanent in `/etc/sysctl.conf` and allow in the firewall only UDP port 9 from the IP of Local-WoL to that VLAN.

In both cases the online check requires that Local-WoL can reach the host with ping or on the chosen TCP port. Windows usually blocks ping: use port 3389 if Remote Desktop is on.

To verify that the packet arrives, on a machine of the destination VLAN: `tcpdump -ni eth0 udp port 9`.

## Online check

Each host has an *Online check*. The address can be an IP or a host name: the name is asked to the DNS at every check, so it also works if DHCP changes the address.

| | Ping | TCP port |
|---|---|---|
| What it does | One ICMP echo request, waits up to 1 second | Opens a connection to the port, waits up to 1.5 seconds |
| On if | The host answers the ping | The port accepts the connection |
| Limits | Windows and many firewalls block incoming ping | Needs a port that is really open: a closed port counts as off |
| Shows that | The network of the host is up | The service is ready, e.g. 3389 = Remote Desktop, 22 = SSH |

**When the check runs**
- **After a WoL:** before sending, it checks whether the host is already on. Then it sends the packet and checks again every 3 seconds, up to `WAKE_TIMEOUT_SECONDS` (180) or the *Longest wait* set for that host. The result goes to the history and to Telegram.
- **On the Hosts page:** while the page is open and visible, the state is updated every 10 seconds, every 2 during a wake. Answers are reused for 8 seconds across pages open at the same time.
- **With the page closed** no check runs, and changes of state are neither recorded nor notified.

**DNS.** With its own LAN IP the container uses the DNS servers of the NAS. For short names, such as `pc-office` instead of `pc-office.home.lan`, add `dns_search: [home.lan]` to the compose file. `.local` names (mDNS) and Windows NetBIOS names are not resolved: use the name registered in the DNS of the router, or the IP.

## 5. Telegram

Main steps to receive notifications:

1. In Telegram create a bot with @BotFather (`/newbot`) and copy the token. Use a dedicated bot, not shared with other programs.
2. In Local-WoL, as administrator, save the token in *Settings > Telegram bot*.
3. Each user connects their own chat from *Account > Connect Telegram*.
4. Verify with *Send test message*.

One message arrives when the packet is sent and one with the result. If the host is already on or has no check, there is only one message. Hosts woken together, by a group or a schedule, share the first message. In *Account* each user chooses whether to receive every message, errors only or schedules only.

Each user sees in *Account* only the errors of their own messages. Administrators see in *Settings* the general problems of the bot, such as an invalid token or Telegram not reachable, without hosts or data of other users. The container must be able to reach `api.telegram.org`.

## 6. Backup

Only administrators see the *Backup* page. A new installation, or one updated from an earlier version, makes a backup every day at 03:00 in `local-wol/backups` and keeps the last 7. From the page you change time, number of copies and places:

| Place | What it needs |
|---|---|
| Folder of the NAS | `/data/backups` (default) or another folder connected to `/backup` |
| Network share (SMB) | Server, share, username and password. Nothing has to be mounted on the NAS |
| S3 compatible storage | Address, region, an existing bucket, a key that can write, list and delete |

The default folder is on the same disk as the data: it helps after a mistake, not after a failure of the NAS. For that, add a share or an S3 storage.

**Another folder of the NAS.** Create it, for example `local-wol` in the `Backup` shared folder, remove the `#` from this line of the compose file, recreate the application and write `/backup` in the *Backup* page:

```yaml
      - /share/Backup/local-wol:/backup
```

At startup, if Local-WoL cannot write there, the container becomes the owner of that folder, but not of the files already in it.

**What it contains.** Data of all users, HTTPS key, Telegram token, 2FA keys and the passwords of the backup places. Without an *Encryption password* anyone who has the file can read them: set one for shares and S3. If you lose that password, the backup is lost. The passwords of the places are stored in clear text in the database, because Local-WoL needs them to connect.

**Restore.** With the file in `local-wol/backups`, over SSH:

```sh
docker exec -it local-wol python -m localwol.cli restore local-wol-20261224-030000.zip
docker restart local-wol
```

The file is checked first, and the password is asked if it is encrypted (`.zip.enc`). The data is replaced at the restart; the previous data is kept in `local-wol/before-restore-<date>`. On a new NAS, install the application, start it once, copy the file to that folder and do the same.

## How it behaves

- **Result**: *OK* if the host answers within the time limit or was already on, *KO* if it does not answer or sending fails, *Sent* if there is no online check and the result cannot be verified.
- **Privacy**: everyone sees only their own hosts, schedules and history. The application does not show them even to the administrator; whoever administers the NAS can however read the database file.
- **Schedules**: if the container is stopped at the scheduled time, the wake is recovered only within 5 minutes; otherwise it is recorded as missed in the history and notified on Telegram, even if the stop lasted several days (up to 31). A time that does not exist because of daylight saving (e.g. 02:30) runs one hour later.
- **Language and theme**: each user chooses them in *Account*. When automatic, they follow the browser and the device. The container log and the recovery commands are always in English.
- **Groups**: a user can put their own hosts in groups and wake them together. A schedule can wake several hosts and groups.
- **Longest wait**: each user sets it for their own hosts; if empty, `WAKE_TIMEOUT_SECONDS` applies.
- **CSV**: each user chooses the separator of the exported file in *Account*. Hosts whose MAC already exists are updated, and columns missing from the file keep their current value; if a line is wrong, nothing is imported.

## Variables

| Name | Default | Meaning |
|---|---|---|
| `PORT`, `BIND_ADDRESS` | `443`, `0.0.0.0` | Where the application listens |
| `HTTPS` | `true` | `false` only behind an HTTPS reverse proxy |
| `HTTP_REDIRECT_PORT` | off | Port that redirects from `http://` to `https://` |
| `TLS_NAMES` | empty | DNS names to include in the generated certificate |
| `TZ` | `UTC` | Time zone of the schedules |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | `local-admin`, generated | Used only at the first start: changing them later does not affect existing accounts |
| `REQUIRE_2FA` | `true` | If `false`, the TOTP code is optional |
| `COOKIE_SECURE` | `true` | Sign-in only over HTTPS |
| `TRUST_PROXY` | `false` | `true` only behind a reverse proxy, to read the client IP |
| `WAKE_TIMEOUT_SECONDS` | `180` | Longest wait for an answer, for the hosts that do not have their own |
| `SESSION_HOURS` | `12` | After how long you have to sign in again |
| `LOG_RETENTION_DAYS` | `365` | How long the history is kept |
| `WOL_INTERFACES` | all | Limits automatic sending, e.g. `qvs0,qvs1` |
| `PUID`, `PGID` | `1000` | User that owns the data |

## Maintenance

- **Update**: publish the new image, download it on the NAS and recreate the application. The data stays in the folder. After the update, check the version at the bottom of the page.
- **Update to 1.6.0**: the database is converted at the first start, and a copy of the previous one stays in `localwol.db.before-1.6.0`. To go back to 1.5.1, stop the application, delete `localwol.db-wal` and `localwol.db-shm` if present, rename that copy to `localwol.db` and use the previous image. What was changed after the update is lost.
- **Moving from WoL Panel 1.0.0**: delete the old application from Container Station, rename the data folder `wol-panel` to `local-wol` and create the new one. Users, hosts and history are kept. Users only have to sign in again.
- **Backup**: automatic, see section 6. The `local-wol` folder contains the HTTPS key, the Telegram token and the TOTP secrets in clear text: treat it as confidential.
- **Temporary password not visible, or administrator locked out** (lost password or phone): connect to the NAS over SSH and run

  ```sh
  docker exec local-wol python -m localwol.cli list-users
  docker exec local-wol python -m localwol.cli reset-user local-admin
  ```

  The first command lists the accounts. The second prints a new temporary password and removes 2FA, which is set up again at the next sign-in. An account created by a version earlier than 1.1.2 is called `admin`.
- **Starting from scratch** (users, hosts and history are lost): delete the application, empty the `local-wol` folder and create the application again.
- **Adding a language**: copy `localwol/it.py`, translate the texts and register the language in `localwol/i18n.py`. The tests report missing texts.
- **Tests**: `pip install -r requirements.txt pytest && python -m pytest`
