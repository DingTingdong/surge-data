"""Seal private strategy summaries for inclusion only in the encrypted page."""
import base64
import json
import os
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

LABEL = b"strategy-snapshot-v1"
MARKER = "/*STRATEGY_PREVIEW*/"


def embed(html, password):
    public = Path("data/strategy-public.pem")
    wrapped = Path("data/strategy-recipient.bin")
    payload = Path("strategy.sealed")
    if not wrapped.exists():
        if public.exists() or payload.exists():
            raise ValueError("Missing strategy recipient")
        private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        salt, nonce = os.urandom(16), os.urandom(12)
        key = Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(password.encode())
        raw = private.private_bytes(serialization.Encoding.DER,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption())
        wrapped.write_bytes(salt + nonce + AESGCM(key).encrypt(nonce, raw, LABEL))
        public.write_bytes(private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    if not payload.exists():
        return html
    if html.count(MARKER) != 1:
        raise ValueError("Strategy slot missing")
    snapshot = read_sealed(payload, password)
    if not snapshot.get("cards") or len(snapshot.get("notes", [])) != 3:
        raise ValueError("Incomplete strategy snapshot")
    encoded = json.dumps(snapshot, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    return html.replace(MARKER, "loadSnapshot(" + encoded + ");")


def read_sealed(payload, password):
    """Open an application snapshot with the existing site recipient."""
    blob = Path("data/strategy-recipient.bin").read_bytes()
    key = Scrypt(salt=blob[:16], length=32, n=2**17, r=8, p=1).derive(password.encode())
    raw = AESGCM(key).decrypt(blob[16:28], blob[28:], LABEL)
    private = serialization.load_der_private_key(raw, password=None)
    packet = base64.b64decode(payload.read_text().strip(), validate=True)
    session = private.decrypt(packet[:384], padding.OAEP(
        mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=LABEL))
    clear = AESGCM(session).decrypt(packet[384:396], packet[396:], LABEL)
    return json.loads(clear)
