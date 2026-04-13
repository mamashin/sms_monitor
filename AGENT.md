# Agent Context — SMS to Telegram Monitor

This document provides context for LLMs working on this codebase.

## What this is

A Python daemon that polls a USB GSM modem for incoming SMS and forwards them to a Telegram chat. Designed specifically for **old, low-end USB GSM modems** (tested on ZTE MF190) that don't support push notifications — polling via `gammu` is the only reliable option.

The modem has very limited SMS storage (~50 messages). If it fills up, new SMS are silently dropped. The daemon clears processed messages from modem memory after confirmed delivery.

## Architecture

Single-file script (`sms_monitor.py`). No frameworks, no async — straightforward polling loop.

```
startup
  └── check modem health
  └── load sent-IDs database (sent_sms.json)
  └── read all SMS from modem
  └── forward unseen SMS to Telegram
  └── save sent-IDs database
  └── cleanup modem memory (only if at least one send succeeded)

main loop (every CHECK_INTERVAL seconds)
  └── check modem health (reset USB if unresponsive)
  └── read all SMS from modem
  └── forward unseen SMS to Telegram (2s delay between each)
  └── save sent-IDs database
  └── cleanup modem memory (only if at least one send succeeded)
```

## Key design decisions

**`gammu geteachsms` instead of `getsms`**
`geteachsms` automatically assembles multi-part SMS into a single message. `getsms` returns raw parts. Always use `geteachsms`.

**MD5-based SMS identity**
SMS are identified by `MD5(location|sender|sent_time|text[:100])[:16]`. This is stable across restarts. The `location` field (slot number on modem) is included — same text from same sender at same time in different slots = different ID. The database (`sent_sms.json`) stores only these hashes.

**Cleanup is conditional**
`cleanup_sent_sms()` (which runs `gammu deleteallsms 1` and `deleteallsms 3`) is called only after at least one SMS was successfully confirmed by Telegram (`ok: true` in response). If all sends fail (e.g. network issue, wrong token), the modem is NOT cleared — messages will be retried next cycle.

**Delivery confirmation**
A message ID is added to the sent database only when Telegram returns HTTP 200 with `ok: true`. HTTP errors, timeouts, and `ok: false` responses leave the message in "pending" state — it will be retried on the next cycle.

**Anti-flood delay**
`time.sleep(2)` after each successful send. Telegram rate limit is ~30 msg/sec per bot, but on startup there can be a backlog of accumulated SMS — the delay prevents bursts.

**SOCKS5 proxy**
Passed directly to `requests` as `proxies={"http": PROXY_URL, "https": PROXY_URL}`. Uses `socks5h://` scheme — hostname resolution happens at the proxy, not locally. Required in environments where Telegram API (`api.telegram.org`) is blocked. Configured via `PROXY_URL` in `.env`.

**SSL verification disabled**
`verify=False` in all requests calls. This is intentional — the daemon may run on old systems with outdated CA bundles. Not a security concern since the sensitive direction is modem→Telegram, not the other way.

**Modem health check and USB reset**
Each cycle calls `gammu identify` to verify the modem responds. After `MAX_FAILED_CHECKS` consecutive failures, the script toggles `/sys/bus/usb/devices/*/authorized` (0→1) to reset the USB device. This recovers frozen modems without requiring a full system reboot. Vendor/product IDs are hardcoded for ZTE MF190 (`19d2:0016`) — change if using a different modem.

## Configuration

All settings in `.env` (never committed to git):

| Variable | Required | Default | Description |
|---|---|---|---|
| `TELEGRAM_BOT_TOKEN` | yes | — | Bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | yes | — | Target chat/group ID |
| `PROXY_URL` | no | empty | Full SOCKS5 URL: `socks5h://user:pass@host:port` |
| `CHECK_INTERVAL` | no | 30 | Poll interval in seconds |
| `DELETE_AFTER_SEND` | no | true | Clear modem memory after delivery |
| `MODEM_HEALTH_CHECK` | no | true | Enable auto-reset on modem hang |
| `MODEM_TIMEOUT` | no | 60 | Timeout for gammu commands (seconds) |
| `MAX_FAILED_CHECKS` | no | 3 | Failed health checks before USB reset |

## Data files

| File | Purpose |
|---|---|
| `sent_sms.json` | List of MD5 IDs of delivered messages (dedup database) |
| `sms_status.json` | Detailed per-message delivery records (sender, time, status, attempts) |
| `sms_monitor.log` | Application log (also goes to systemd journal) |

All three are excluded from git via `.gitignore`.

## Dependencies

| Package | Why |
|---|---|
| `requests[socks]` | HTTP client + PySocks for SOCKS5 proxy support |
| `urllib3` | SSL warning suppression, IPv4 enforcement |
| `python-dotenv` | Loading `.env` file |

## Gotchas

- `gammu deleteallsms` deletes **all** SMS in a folder, not individual ones. There is no reliable way to delete by location index — folder index ≠ location. This is why batch deletion is used.
- The modem may briefly disappear from `/dev/ttyUSB*` after a USB reset. The 5-second sleep after toggling `authorized` exists for this reason.
- `sent_sms.json` grows indefinitely. It is never pruned. This is intentional — pruning risks re-sending old messages if the modem somehow retains them.
- `main.py` in the project root is a stub from `uv init` — it is not used.
