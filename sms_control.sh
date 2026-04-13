#!/bin/bash
# SMS Monitor Control Script

SERVICE_NAME="sms-monitor"

case "$1" in
    "install")
        echo "Installing SMS Monitor systemd service..."
        
        # Check if running as root
        if [ "$EUID" -ne 0 ]; then
            echo "Please run as root: sudo $0 install"
            exit 1
        fi
        
        # Check if uv is available at the known location
        UV_PATH="/root/.local/bin/uv"
        if [ ! -f "$UV_PATH" ]; then
            echo "Error: uv not found at $UV_PATH"
            echo "Please ensure uv is installed at this location"
            exit 1
        fi
        
        echo "Found uv at: $UV_PATH"
        
        # Check if sms_monitor.py exists
        if [ ! -f "/root/sms_monitor/sms_monitor.py" ]; then
            echo "Error: sms_monitor.py not found in /root/sms_monitor/"
            exit 1
        fi
        
        # Create the service file with correct uv path
        cat > /etc/systemd/system/${SERVICE_NAME}.service << 'EOF'
[Unit]
Description=SMS to Telegram Monitor
After=network.target multi-user.target
Wants=network.target

[Service]
Type=simple
User=root
Group=root
WorkingDirectory=/root/sms_monitor
Environment=PATH=/root/.local/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/root/.local/bin/uv run sms_monitor.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

# Security settings
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/root/sms_monitor

# Resource limits
MemoryLimit=256M
CPUQuota=50%

[Install]
WantedBy=multi-user.target
EOF
        
        # Reload systemd and enable service
        systemctl daemon-reload
        systemctl enable ${SERVICE_NAME}
        
        echo "SMS Monitor service installed and enabled for auto-start"
        echo "Use: $0 start|stop|restart|status|logs"
        ;;
        
    "start")
        echo "Starting SMS Monitor..."
        systemctl start ${SERVICE_NAME}
        echo "Service started. Check status with: $0 status"
        ;;
        
    "stop")
        echo "Stopping SMS Monitor..."
        systemctl stop ${SERVICE_NAME}
        echo "Service stopped."
        ;;
        
    "restart")
        echo "Restarting SMS Monitor..."
        systemctl restart ${SERVICE_NAME}
        echo "Service restarted."
        ;;
        
    "status")
        echo "SMS Monitor Service Status:"
        echo "=========================="
        systemctl status ${SERVICE_NAME} --no-pager
        ;;
        
    "logs")
        echo "SMS Monitor Logs (press Ctrl+C to exit):"
        echo "========================================"
        journalctl -u ${SERVICE_NAME} -f
        ;;
        
    "logs-today")
        echo "Today's SMS Monitor Logs:"
        echo "========================"
        journalctl -u ${SERVICE_NAME} --since today --no-pager
        ;;
        
    "logs-last")
        echo "Last 50 SMS Monitor Log Lines:"
        echo "=============================="
        journalctl -u ${SERVICE_NAME} --lines 50 --no-pager
        ;;
        
    "enable")
        echo "Enabling SMS Monitor auto-start..."
        systemctl enable ${SERVICE_NAME}
        echo "Auto-start enabled."
        ;;
        
    "disable")
        echo "Disabling SMS Monitor auto-start..."
        systemctl disable ${SERVICE_NAME}
        echo "Auto-start disabled."
        ;;
        
    "uninstall")
        if [ "$EUID" -ne 0 ]; then
            echo "Please run as root: sudo $0 uninstall"
            exit 1
        fi
        
        echo "Uninstalling SMS Monitor service..."
        systemctl stop ${SERVICE_NAME} 2>/dev/null
        systemctl disable ${SERVICE_NAME} 2>/dev/null
        rm -f /etc/systemd/system/${SERVICE_NAME}.service
        systemctl daemon-reload
        echo "Service uninstalled."
        ;;
        
    *)
        echo "SMS Monitor Control Script"
        echo "========================="
        echo "Usage: $0 {command}"
        echo ""
        echo "Installation:"
        echo "  install       Install systemd service (requires root)"
        echo "  uninstall     Remove systemd service (requires root)"
        echo ""
        echo "Service Control:"
        echo "  start         Start the service"
        echo "  stop          Stop the service"
        echo "  restart       Restart the service"
        echo "  status        Show service status"
        echo "  enable        Enable auto-start on boot"
        echo "  disable       Disable auto-start on boot"
        echo ""
        echo "Logs:"
        echo "  logs          Follow live logs (Ctrl+C to exit)"
        echo "  logs-today    Show today's logs"
        echo "  logs-last     Show last 50 log lines"
        echo ""
        echo "Examples:"
        echo "  sudo $0 install    # Install service"
        echo "  $0 start           # Start monitoring"
        echo "  $0 logs            # Watch logs"
        echo "  $0 status          # Check if running"
        ;;
esac
