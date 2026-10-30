"""
4Dlabs daily check-in bot (BNB Chain).
Run once per day (see Task Scheduler steps). Each run sends ONE check-in
transaction. If you've already checked in, the call would revert, so the
script skips it and sends nothing (no gas wasted).
"""
import os
import random
import sys
import time
import requests
from dotenv import load_dotenv
from web3 import Web3

load_dotenv()

RPC_URL = os.getenv("RPC_URL", "https://bsc-dataseed.binance.org/")
PRIVATE_KEY = os.getenv("PRIVATE_KEY")
CONTRACT = "0x654612a216517bdbba8356ff9462944ac5165fdc"
CALLDATA = os.getenv("CALLDATA")  # raw "Input Data" hex from a past check-in
TG_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")  # optional
TG_CHAT = os.getenv("TELEGRAM_CHAT_ID")  # optional
WA_TOKEN = os.getenv("WHATSAPP_TOKEN")  # optional (Meta Cloud API)
WA_PHONE_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
WA_TO = os.getenv("WHATSAPP_TO")  # your number, digits only, e.g. 2348012345678
WA_TEMPLATE = os.getenv("WHATSAPP_TEMPLATE")  # approved template name (1 variable)


def whatsapp(msg: str) -> None:
    if not (WA_TOKEN and WA_PHONE_ID and WA_TO):
        return
    if WA_TEMPLATE:
        body = {
            "messaging_product": "whatsapp",
            "to": WA_TO,
            "type": "template",
            "template": {
                "name": WA_TEMPLATE,
                "language": {"code": "en"},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": msg[:900]}],
                    }
                ],
            },
        }
    else:
        # Plain text only works if you messaged the business number in the last 24h
        body = {
            "messaging_product": "whatsapp",
            "to": WA_TO,
            "type": "text",
            "text": {"body": msg},
        }
    try:
        r = requests.post(
            f"https://graph.facebook.com/v21.0/{WA_PHONE_ID}/messages",
            headers={"Authorization": f"Bearer {WA_TOKEN}"},
            json=body,
            timeout=15,
        )
        if r.status_code >= 300:
            print("WhatsApp notify failed:", r.text)
    except Exception as e:
        print("WhatsApp notify failed:", e)


def notify(msg: str) -> None:
    print(msg)
    whatsapp(msg)
    if TG_TOKEN and TG_CHAT:
        try:
            requests.post(
                f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                data={"chat_id": TG_CHAT, "text": msg},
                timeout=15,
            )
        except Exception as e:
            print("Telegram notify failed:", e)


def main() -> None:
    if not PRIVATE_KEY or not CALLDATA:
        sys.exit("Fill in PRIVATE_KEY and CALLDATA in your .env file first.")

    # Wait a random time so check-ins don't land at the same minute every day
    max_delay = int(os.getenv("RANDOM_DELAY_MINUTES", "0"))
    if max_delay > 0:
        wait = random.randint(0, max_delay * 60)
        print(f"Waiting {wait // 60} min {wait % 60} s before checking in...")
        time.sleep(wait)

    w3 = Web3(Web3.HTTPProvider(RPC_URL))
    if not w3.is_connected():
        notify("Check-in failed: cannot reach BNB Chain RPC.")
        return

    acct = w3.eth.account.from_key(PRIVATE_KEY)
    to = Web3.to_checksum_address(CONTRACT)

    tx = {
        "from": acct.address,
        "to": to,
        "value": 0,
        "data": CALLDATA,
        "chainId": 56,
    }

    # Dry run: reverts if already checked in / countdown not finished
    try:
        gas = w3.eth.estimate_gas(tx)
    except Exception as e:
        notify(f"Check-in skipped (probably already done or not ready yet): {e}")
        return

    tx["gas"] = int(gas * 1.2)
    tx["gasPrice"] = w3.eth.gas_price
    tx["nonce"] = w3.eth.get_transaction_count(acct.address)

    signed = acct.sign_transaction(tx)
    raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
    tx_hash = w3.eth.send_raw_transaction(raw)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)

    if receipt.status == 1:
        notify(f"4Dlabs check-in done. Tx: https://bscscan.com/tx/{tx_hash.hex()}")
    else:
        notify(f"4Dlabs check-in transaction failed. Tx: https://bscscan.com/tx/{tx_hash.hex()}")


if __name__ == "__main__":
    main()
