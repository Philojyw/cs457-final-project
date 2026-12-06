# TriviaNet - CS 457 Final Project

TriviaNet is a two-player terminal trivia game based on *A Song of Ice and Fire*. The application uses an authoritative server and non-blocking TCP I/O multiplexing with Python `selectors`.

The application supports concurrent player connections, answer validation, score tracking, sudden-death rounds, and stateful reconnection following unexpected client disconnections.

## Requirements

- Python 3.x
- Python standard library only
- Two client terminals and one server terminal
- Cisco Modeling Labs (CML) for multi-subnet deployment and network impairment testing
- Wireshark for packet capture analysis
- Unix like operating system

## Local Quick Start

Start the server:

```bash
python3 server.py -p 8080
```

In two separate terminals, start two clients:

```bash
python3 client.py -i localhost -p 8080
```

Enter a unique player alias on each client. The game begins once both players have connected.

## CML Deployment

The application was deployed using a single Cisco IOS router connecting three separate IPv4 subnets.

| Node | IP Address | Default Gateway | Address Assignment |
|---|---|---|---|
| ML-Client1 | 192.168.10.2/24 | 192.168.10.1 | DHCP |
| ML-Client2 | 192.168.11.2/24 | 192.168.11.1 | DHCP |
| ML-Server | 192.168.20.100/24 | 192.168.20.1 | Static |

The router provides inter-subnet routing, DHCP, DNS, and external network access through NAT.

The game server is accessible through the configured DNS hostname `server.Leman.edu`.

Start the server on ML-Server:

```bash
python3 server.py -p 8080
```

Start the client application on both client nodes:

```bash
python3 client.py -i server.Leman.edu -p 8080
```

The CML topology can be imported using `sprint_4_topology.yaml`.

## CLI Arguments

| Argument | Application | Description |
|---|---|---|
| `-i` | Client | Server IPv4 address or DNS hostname |
| `-p` | Client and Server | TCP port number |
| `-h` | Client and Server | Displays command-line help |

Both applications validate ports in the range `1024-65535`. The client resolves hostnames using `socket.gethostbyname()` and handles DNS failures.

## Application Protocol

All TriviaNet messages use:

- TCP (`AF_INET`, `SOCK_STREAM`)
- UTF-8 encoded JSON payloads
- A four-byte unsigned big-endian length prefix (`!I`)

The length prefix provides application-level message boundaries within the TCP byte stream.

The server maintains authoritative game state, including player scores, submitted answers, question progression, and sudden-death status.

## Concurrency Model

The server uses Python `selectors` and non-blocking sockets to manage multiple client connections within a single event loop.

Each connection maintains its own communication buffers and session information. Shared game state is modified sequentially, avoiding the need for mutex locks between server-side client handlers.

The client uses a separate thread to handle terminal input while continuing to receive incoming network messages.

## Stateful Reconnection

If a player unexpectedly disconnects during an active match, the server preserves the game state for a 60-second grace period and notifies the remaining player.

To reconnect, restart the client using the same server hostname, port, and player alias:

```bash
python3 client.py -i server.Leman.edu -p 8080
```

The client uses its locally stored session token to identify its existing session. After successful validation, the server attaches the new connection to the existing player session and sends a `STATE_RESUME` message.

The current question, scores, submitted answers, and game progression are preserved.

If the grace period expires while the opponent remains connected, the disconnected player forfeits the match.

## Network Degradation Testing

During Sprint 5, artificial latency, jitter, and packet loss were introduced on the link between the router and game server.

Wireshark captures were used to analyze:

- TCP retransmissions
- Duplicate acknowledgments
- Out-of-order segments
- Acknowledgment delays and retransmission timeouts
- Stateful reconnection message exchanges

Testing demonstrated successful gameplay and stateful reconnection under degraded network conditions.

## Project Documentation

| File | Description |
|---|---|
| `client.py` | Client application implementation |
| `server.py` | Authoritative server implementation |
| `sprint_0_sow.md` | Statement of Work |
| `sprint_1_protocol.md` | Application protocol specification |
| `sprint_1_fsm.md` | Finite state machine specification |
| `sprint_2_concurrency.md` | Server concurrency architecture |
| `sprint_4_topology.yaml` | Exported CML topology |
| `sprint_4_network_report.md` | Network configuration and verification report |
| `sprint_4_dns_lookup.pcap` | DNS packet capture |
| `sprint_5_report.md` | Network impairment testing, reconnection analysis, and project retrospective |
| `sprint_5_degraded_network.pcap` | Degraded network gameplay packet capture |

## Video Walkthrough

The final project video demonstrates:

- CML network architecture and packet flow
- DHCP and DNS configuration
- Custom application protocol
- Wireshark network degradation analysis
- Concurrent multiplayer gameplay
- Stateful disconnect and reconnect recovery

**Video:** [Sprint 5 Video Walkthrough](sprint_5_video_walkthrough.mp4)

## Known Limitations

- The server currently supports one two-player match at a time.
- Game state is stored in memory and does not survive server restarts.
- Silent network failures may not be detected immediately by TCP.
- Application traffic is not encrypted.

Potential future improvements include multiple concurrent game rooms, application-level heartbeat messages, persistent game state, and TLS encryption.