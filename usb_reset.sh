#!/bin/bash
# USB modem reset script for ZTE modem

VENDOR_ID="19d2"
PRODUCT_ID="0016"

# Find device path
for dev in /sys/bus/usb/devices/*; do
    if [ -f "$dev/idVendor" ] && [ -f "$dev/idProduct" ]; then
        vendor=$(cat "$dev/idVendor")
        product=$(cat "$dev/idProduct")
        
        if [ "$vendor" = "$VENDOR_ID" ] && [ "$product" = "$PRODUCT_ID" ]; then
            echo "Found ZTE modem at: $dev"
            
            # Method 1: Using authorized
            echo "Resetting modem..."
            echo 0 > "$dev/authorized"
            sleep 2
            echo 1 > "$dev/authorized"
            
            echo "Modem reset completed"
            exit 0
        fi
    fi
done

echo "ZTE modem not found"
exit 1

