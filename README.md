# SMS to Telegram Monitor

Forwards incoming SMS from a USB GSM modem to a Telegram chat. Built for environments where Telegram is blocked — supports SOCKS5 proxy. Runs as a systemd service.

## Requirements

- `gammu` — modem communication
- `uv` — Python environment manager (`/root/.local/bin/uv`)
- Telegram bot token and chat ID

## Setup

```bash
# Install gammu
sudo apt-get install gammu

# Install Python dependencies
cd /root/sms_monitor
/root/.local/bin/uv sync

# Configure
cp .env.example .env
nano .env

# Install and start service
sudo ./sms_control.sh install
./sms_control.sh start
```

## Service management

```bash
./sms_control.sh start|stop|restart|status|logs
sudo ./sms_control.sh install|uninstall
```

## Troubleshooting

```bash
gammu identify          # check modem connection
./sms_control.sh logs   # live log stream
sudo ./usb_reset.sh     # manual modem reset
```
