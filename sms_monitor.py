#!/usr/bin/env python3
"""
Simple SMS to Telegram Monitor
Minimal script to forward unread SMS to Telegram
"""

import json
import logging
import os
import subprocess
import time
import requests
from pathlib import Path
import urllib3
import hashlib
from dotenv import load_dotenv

# Load .env from project directory
SCRIPT_DIR = Path(__file__).parent.absolute()
load_dotenv(SCRIPT_DIR / ".env")

# Disable SSL warnings and force IPv4
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
requests.packages.urllib3.util.connection.HAS_IPV6 = False

# Configuration — loaded from .env
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
PROXY_URL = os.environ.get("PROXY_URL", "").strip() or None
CHECK_INTERVAL = int(os.environ.get("CHECK_INTERVAL", 30))
DELETE_AFTER_SEND = os.environ.get("DELETE_AFTER_SEND", "true").lower() == "true"
MODEM_HEALTH_CHECK = os.environ.get("MODEM_HEALTH_CHECK", "true").lower() == "true"
MODEM_TIMEOUT = int(os.environ.get("MODEM_TIMEOUT", 60))
MAX_FAILED_CHECKS = int(os.environ.get("MAX_FAILED_CHECKS", 3))

# Proxy for requests: passed as-is (socks5h://user:pass@host:port)
PROXIES = {"http": PROXY_URL, "https": PROXY_URL} if PROXY_URL else None

# Data files
SENT_SMS_FILE = SCRIPT_DIR / "sent_sms.json"
SMS_STATUS_FILE = SCRIPT_DIR / "sms_status.json"
LOG_FILE = SCRIPT_DIR / "sms_monitor.log"

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def run_gammu_command(cmd):
    """Execute gammu command and return output"""
    try:
        result = subprocess.run(
            ['gammu'] + cmd,
            capture_output=True,
            text=True,
            timeout=MODEM_TIMEOUT
        )
        if result.returncode == 0:
            return result.stdout
        else:
            logger.error(f"Gammu command failed: {result.stderr}")
            return None
    except subprocess.TimeoutExpired:
        logger.error(f"Gammu command timed out after {MODEM_TIMEOUT} seconds")
        return None
    except Exception as e:
        logger.error(f"Error running gammu command: {e}")
        return None


def parse_sms_output_for_all(output):
    """Parse gammu geteachsms output and return list of ALL SMS (both read and unread)"""
    if not output:
        return []
    
    sms_list = []
    current_sms = {}
    text_lines = []
    in_message = False
    
    for line in output.split('\n'):
        line = line.strip()
        
        # Skip summary line at the end
        if "SMS parts in" in line and "SMS sequences" in line:
            continue
            
        if line.startswith('Location '):
            # Save previous SMS (both read and unread)
            if in_message and current_sms.get('status') in ['UnRead', 'Read']:
                current_sms['text'] = ' '.join(text_lines).strip()
                if current_sms['text']:  # Only add if there's actual text
                    sms_list.append(current_sms)
            
            # Start new SMS
            current_sms = {'location': line.split(',')[0].replace('Location ', '')}
            text_lines = []
            in_message = True
            
        elif line.startswith('Sent'):
            current_sms['sent_time'] = line.split(':', 1)[1].strip()
            
        elif line.startswith('Remote number'):
            current_sms['sender'] = line.split(':', 1)[1].strip().strip('"')
            
        elif line.startswith('Status'):
            status = line.split(':', 1)[1].strip()
            current_sms['status'] = status
            
        elif (in_message and line and 
              not line.startswith(('Location', 'SMS message', 'SMSC number', 'Sent', 
                                 'Class', 'Coding', 'Remote number', 'Status', 
                                 'User Data Header', 'Text', 'Reading')) and
              "SMS parts in" not in line):
            text_lines.append(line)
    
    # Handle last SMS
    if in_message and current_sms.get('status') in ['UnRead', 'Read']:
        current_sms['text'] = ' '.join(text_lines).strip()
        if current_sms['text']:  # Only add if there's actual text
            sms_list.append(current_sms)
    
    return sms_list


def get_all_sms():
    """Get all SMS messages (read and unread) with proper multi-part handling"""
    output = run_gammu_command(['geteachsms'])
    if output:
        return parse_sms_output_for_all(output)
    return []


def send_telegram_message(text):
    """Send message to Telegram"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    data = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text
    }

    if PROXY_URL:
        logger.debug(f"Using proxy: {PROXY_URL}")

    try:
        response = requests.post(
            url,
            json=data,
            timeout=30,
            verify=False,
            proxies=PROXIES,
            headers={'Connection': 'close'}
        )
        if response.status_code == 200:
            result = response.json()
            if result.get("ok"):
                logger.info("Message sent to Telegram")
                return True
            else:
                logger.error(f"Telegram API error: {result}")
        else:
            logger.error(f"HTTP error: {response.status_code}")
    except Exception as e:
        logger.error(f"Error sending Telegram message: {e}")

    return False


def load_sent_sms():
    """Load sent SMS IDs from file"""
    try:
        if SENT_SMS_FILE.exists():
            with open(SENT_SMS_FILE, 'r') as f:
                return set(json.load(f))
    except Exception as e:
        logger.error(f"Error loading sent SMS file: {e}")
    return set()


def save_sent_sms(sent_ids):
    """Save sent SMS IDs to file"""
    try:
        with open(SENT_SMS_FILE, 'w') as f:
            json.dump(list(sent_ids), f)
    except Exception as e:
        logger.error(f"Error saving sent SMS file: {e}")


def load_sms_status():
    """Load SMS status database"""
    try:
        if SMS_STATUS_FILE.exists():
            with open(SMS_STATUS_FILE, 'r') as f:
                return json.load(f)
    except Exception as e:
        logger.error(f"Error loading SMS status file: {e}")
    return {}


def save_sms_status(status_db):
    """Save SMS status database"""
    try:
        with open(SMS_STATUS_FILE, 'w') as f:
            json.dump(status_db, f, indent=2)
    except Exception as e:
        logger.error(f"Error saving SMS status file: {e}")


def record_sms_status(sms, status, error_msg=None):
    """Record SMS delivery status"""
    status_db = load_sms_status()
    sms_id = generate_sms_id(sms)
    
    record = {
        "sender": sms.get('sender', 'Unknown'),
        "sent_time": sms.get('sent_time', 'Unknown'),
        "text": sms.get('text', '')[:100] + ("..." if len(sms.get('text', '')) > 100 else ""),
        "status": status,
        "timestamp": time.strftime('%Y-%m-%d %H:%M:%S'),
        "attempts": status_db.get(sms_id, {}).get("attempts", 0) + 1
    }
    
    if error_msg:
        record["error"] = error_msg
    
    status_db[sms_id] = record
    save_sms_status(status_db)
    
    return record


def format_sms_message(sms):
    """Format SMS for Telegram"""
    return f"""From: {sms.get('sender', 'Unknown')}
Time: {sms.get('sent_time', 'Unknown')}

{sms.get('text', '')}"""


def generate_sms_id(sms):
    """Generate unique ID for SMS - stable hash that doesn't change between runs"""
    # Use location, sender, sent_time and first 100 chars of text for stable ID
    location = sms.get('location', '')
    sender = sms.get('sender', '')
    text = sms.get('text', '')[:100]  # First 100 chars
    sent_time = sms.get('sent_time', '')
    
    # Create a stable hash using hashlib (not built-in hash())
    id_string = f"{location}|{sender}|{sent_time}|{text}"
    return hashlib.md5(id_string.encode('utf-8')).hexdigest()[:16]


def check_gammu_connection():
    """Check if gammu can connect to modem"""
    output = run_gammu_command(['identify'])
    return output is not None


def reset_usb_modem():
    """Reset USB modem by toggling authorized flag"""
    VENDOR_ID = "19d2"
    PRODUCT_ID = "0016"
    
    try:
        logger.warning("Attempting to reset USB modem...")
        
        # Find device path
        for dev_path in Path("/sys/bus/usb/devices/").glob("*"):
            vendor_file = dev_path / "idVendor"
            product_file = dev_path / "idProduct"
            
            if vendor_file.exists() and product_file.exists():
                vendor = vendor_file.read_text().strip()
                product = product_file.read_text().strip()
                
                if vendor == VENDOR_ID and product == PRODUCT_ID:
                    logger.info(f"Found ZTE modem at: {dev_path}")
                    
                    # Reset modem by toggling authorized
                    authorized_file = dev_path / "authorized"
                    if authorized_file.exists():
                        authorized_file.write_text("0\n")
                        time.sleep(2)
                        authorized_file.write_text("1\n")
                        time.sleep(5)  # Wait for modem to reinitialize
                        
                        logger.info("Modem reset completed")
                        return True
                    else:
                        logger.error("Authorized file not found")
                        return False
        
        logger.error("ZTE modem not found")
        return False
        
    except Exception as e:
        logger.error(f"Error resetting modem: {e}")
        return False


def check_modem_health():
    """Check if modem is responsive and reset if needed"""
    global modem_failed_checks
    
    if not MODEM_HEALTH_CHECK:
        return True
    
    if check_gammu_connection():
        # Modem is healthy, reset fail counter
        modem_failed_checks = 0
        return True
    else:
        # Modem not responding
        modem_failed_checks += 1
        logger.warning(f"Modem health check failed ({modem_failed_checks}/{MAX_FAILED_CHECKS})")
        
        if modem_failed_checks >= MAX_FAILED_CHECKS:
            logger.error(f"Modem failed {MAX_FAILED_CHECKS} checks, attempting reset...")
            
            if reset_usb_modem():
                logger.info("Modem reset successful, verifying connection...")
                time.sleep(3)
                
                if check_gammu_connection():
                    logger.info("Modem is back online")
                    modem_failed_checks = 0
                    return True
                else:
                    logger.error("Modem still not responding after reset")
                    return False
            else:
                logger.error("Modem reset failed")
                return False
        
        return False


def delete_sms_from_modem(location):
    """Delete specific SMS from modem by location - NOT USED, see cleanup_sent_sms"""
    # This function is complex because location != index in folder
    # We use cleanup_sent_sms() after each batch instead
    return True


def cleanup_sent_sms():
    """Delete all processed SMS from modem folders after sending to Telegram"""
    if not DELETE_AFTER_SEND:
        return
    
    try:
        logger.info("Cleaning up sent SMS from modem...")
        
        # Delete all from Phone Inbox (folder 3) - most common
        subprocess.run(
            ['gammu', 'deleteallsms', '3'],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        # Delete all from SIM Inbox (folder 1) if any
        subprocess.run(
            ['gammu', 'deleteallsms', '1'],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        logger.info("Cleanup completed")
        
    except Exception as e:
        logger.error(f"Error during cleanup: {e}")


def initialize_data_files():
    """Initialize data files and directories"""
    try:
        # Ensure script directory exists (should already exist)
        SCRIPT_DIR.mkdir(exist_ok=True)
        
        # Create empty files if they don't exist
        if not SENT_SMS_FILE.exists():
            with open(SENT_SMS_FILE, 'w') as f:
                json.dump([], f)
            logger.info(f"Created sent SMS file: {SENT_SMS_FILE}")
        
        if not SMS_STATUS_FILE.exists():
            with open(SMS_STATUS_FILE, 'w') as f:
                json.dump({}, f)
            logger.info(f"Created SMS status file: {SMS_STATUS_FILE}")
        
        # Log file will be created automatically by logging handler
        logger.info(f"Data files location: {SCRIPT_DIR}")
        logger.info(f"Log file: {LOG_FILE}")
        
    except Exception as e:
        logger.error(f"Error initializing data files: {e}")


def main():
    """Main monitoring loop"""
    global modem_failed_checks
    modem_failed_checks = 0
    
    if PROXY_URL:
        logger.info(f"Proxy enabled: {PROXY_URL}")
    else:
        logger.info("Proxy disabled, direct connection")
    
    # Initialize data files
    initialize_data_files()
    
    # Check gammu connection
    if not check_modem_health():
        logger.error("Cannot connect to gammu after health check")
        return
    
    logger.info(f"Starting SMS monitor (data directory: {SCRIPT_DIR})")
    
    # Load existing sent SMS database
    sent_sms_ids = load_sent_sms()
    logger.info(f"Loaded {len(sent_sms_ids)} previously sent SMS IDs")
    
    # Initial check: get ALL SMS (read and unread) and send any not in database
    logger.info("Performing initial check of all SMS...")
    all_sms = get_all_sms()
    logger.info(f"Found {len(all_sms)} total SMS on device")
    
    initial_sent_count = 0
    for sms in all_sms:
        sms_id = generate_sms_id(sms)

        if sms_id not in sent_sms_ids:
            message = format_sms_message(sms)

            if send_telegram_message(message):
                sent_sms_ids.add(sms_id)
                record_sms_status(sms, "delivered")
                logger.info(f"Sent historical SMS from {sms.get('sender', 'Unknown')}")
                initial_sent_count += 1
                time.sleep(2)  # Anti-flood: delay between sends
            else:
                record_sms_status(sms, "failed", "Telegram delivery failed")
                logger.error(f"Failed to send historical SMS from {sms.get('sender', 'Unknown')}")

    save_sent_sms(sent_sms_ids)
    logger.info("Initial check completed")

    # Cleanup only if at least one SMS was successfully sent
    if DELETE_AFTER_SEND and initial_sent_count > 0:
        cleanup_sent_sms()
    
    # Start monitoring loop for new SMS
    logger.info("Starting continuous monitoring for new SMS...")
    
    while True:
        try:
            # Check modem health before processing
            if not check_modem_health():
                logger.error("Modem health check failed, skipping this cycle")
                time.sleep(CHECK_INTERVAL)
                continue
            
            # Get ALL SMS (some modems mark new SMS as "Read" immediately)
            current_sms = get_all_sms()
            new_sms_count = 0
            
            for sms in current_sms:
                sms_id = generate_sms_id(sms)
                
                if sms_id not in sent_sms_ids:
                    message = format_sms_message(sms)

                    if send_telegram_message(message):
                        sent_sms_ids.add(sms_id)
                        record_sms_status(sms, "delivered")
                        logger.info(f"Sent new SMS from {sms.get('sender', 'Unknown')}")
                        new_sms_count += 1
                        time.sleep(2)  # Anti-flood: delay between sends
                    else:
                        record_sms_status(sms, "failed", "Telegram delivery failed")
                        logger.error(f"Failed to send new SMS from {sms.get('sender', 'Unknown')}")
            
            # Save updated database only if there were new SMS
            if new_sms_count > 0:
                save_sent_sms(sent_sms_ids)
                logger.info(f"Processed {new_sms_count} new SMS")
                
                # Cleanup all sent SMS from modem after processing batch
                cleanup_sent_sms()
            
        except KeyboardInterrupt:
            logger.info("SMS monitor stopped")
            break
        except Exception as e:
            logger.error(f"Error in monitoring loop: {e}")
        
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
