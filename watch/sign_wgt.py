"""
Подпись Tizen-пакета (.wgt) без Tizen Studio.

Формат: в корне zip лежат author-signature.xml (подпись автора) и signature1.xml
(подпись дистрибьютора Tizen). Обе — XML-DSIG, exclusive-c14n, RSA-SHA512.

Используются ключи из официального пакета Samsung certificate-generator:
  - приватный ключ Tizen Developers CA  -> им подписывается наш author-сертификат
  - tizen-distributor-signer.p12         -> подпись дистрибьютора (public-уровень привилегий)

Запуск:  python sign_wgt.py <папка-с-приложением> <выходной.wgt>
"""
import base64
import datetime
import hashlib
import os
import sys
import zipfile
from urllib.parse import quote

from lxml import etree
from cryptography import x509 as cx509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

BASE = os.path.dirname(os.path.abspath(__file__))
CERTGEN = r"D:\dev\tizen-studio\data\tools\certificate-generator\certificates"
CA_KEY_PEM = os.path.join(CERTGEN, "developer", "tizen-developer-ca-privatekey.pem")
CA_CERT = os.path.join(CERTGEN, "developer", "tizen-developer-ca.cer")
DIST_P12 = os.path.join(CERTGEN, "distributor", "tizen-distributor-signer.p12")
CA_PASSWORD = b"tizencertificatefordevelopercaroqkfwk"
DIST_PASSWORD = b"tizenpkcs12passfordsigner"

# Дистрибьюторские цепочки из SDK: modern (Tizen Studio, до 2032) и legacy (тестовая).
DIST_CHAINS = {
    "public": os.path.join(CERTGEN, "distributor", "sdk-public", "tizen-distributor-signer-new.p12"),
    "partner": os.path.join(CERTGEN, "distributor", "sdk-partner", "tizen-distributor-signer-new.p12"),
    "platform": os.path.join(CERTGEN, "distributor", "sdk-platform", "tizen-distributor-signer-new.p12"),
    "legacy": os.path.join(CERTGEN, "distributor", "tizen-distributor-signer.p12"),
}
DIST_DEFAULT = "public"

AUTHOR_P12 = os.path.join(BASE, "author.p12")
AUTHOR_P12_PASSWORD = b"gearsync2026"

DSN = "http://www.w3.org/2000/09/xmldsig#"
DSP = "http://www.w3.org/2009/xmldsig-properties"

# DigestValue для ссылки "#prop": структурная константа, одинаковая для всех пакетов.
PROP_DIGEST = {
    "AuthorSignature": "aXbSAVgmAz0GsBUeZ1UmNDRrxkWhDUVGb45dZcNRq429wX3X+x6kaXT3NdNDTSNVTU+ypkysPMGvQY10fG1EWQ==",
    "DistributorSignature": "/r5npk2VVA46QFJnejgONBEh4BWtjrtu9x/IFeLksjWyGmB/cMWKSJWQl7aU3YRQRZ3AesG8gF7qGyvKX9Snig==",
}


def q(tag, ns=DSN):
    return "{%s}%s" % (ns, tag)


def b64(der):
    return base64.b64encode(der).decode()


def dig(data):
    return base64.b64encode(hashlib.sha512(data).digest()).decode()


def make_object(sid, role):
    obj = etree.Element(q("Object"), Id="prop")
    sps = etree.SubElement(obj, q("SignatureProperties"), nsmap={"dsp": DSP})
    for pid, elem, uri in (
        ("profile", "Profile", "http://www.tizen.org/ns/widgets-digsig#profile"),
        ("role", "Role", "http://www.tizen.org/ns/widgets-digsig#role-" + role),
    ):
        sp = etree.SubElement(sps, q("SignatureProperty"), Id=pid, Target="#" + sid)
        etree.SubElement(sp, q(elem, DSP), URI=uri)
    sp3 = etree.SubElement(sps, q("SignatureProperty"), Id="identifier", Target="#" + sid)
    etree.SubElement(sp3, q("Identifier", DSP))
    return obj


def make_sig(sid, role, key, certs, refs):
    obj = make_object(sid, role)
    root = etree.Element(q("Signature"), Id=sid, nsmap={None: DSN})
    si = etree.SubElement(root, q("SignedInfo"))
    etree.SubElement(si, q("CanonicalizationMethod"),
                     Algorithm="http://www.w3.org/2001/10/xml-exc-c14n#")
    etree.SubElement(si, q("SignatureMethod"),
                     Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha512")
    for uri, data in refs:
        r = etree.SubElement(si, q("Reference"), URI=uri)
        etree.SubElement(r, q("DigestMethod"), Algorithm="http://www.w3.org/2001/04/xmlenc#sha512")
        dv = etree.SubElement(r, q("DigestValue"))
        dv.text = dig(data)
    rp = etree.SubElement(si, q("Reference"), URI="#prop")
    etree.SubElement(rp, q("Transforms"))
    etree.SubElement(rp[0], q("Transform"), Algorithm="http://www.w3.org/2006/12/xml-c14n11")
    etree.SubElement(rp, q("DigestMethod"), Algorithm="http://www.w3.org/2001/04/xmlenc#sha512")
    dvp = etree.SubElement(rp, q("DigestValue"))
    dvp.text = PROP_DIGEST[sid]
    sv = etree.SubElement(root, q("SignatureValue"))
    ki = etree.SubElement(root, q("KeyInfo"))
    xd = etree.SubElement(ki, q("X509Data"))
    for c in certs:
        xe = etree.SubElement(xd, q("X509Certificate"))
        xe.text = b64(c.public_bytes(serialization.Encoding.DER))
    root.append(obj)
    signature = key.sign(
        etree.tostring(si, method="c14n", exclusive=True),
        padding.PKCS1v15(),
        hashes.SHA512(),
    )
    sv.text = base64.b64encode(signature).decode()
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def ensure_author_keystore():
    """Author-сертификат, подписанный ключом Tizen Developers CA."""
    if os.path.exists(AUTHOR_P12):
        key, cert, chain = pkcs12.load_key_and_certificates(
            open(AUTHOR_P12, "rb").read(), AUTHOR_P12_PASSWORD)
        if key is not None and cert is not None:
            return key, cert

    ca_key = serialization.load_pem_private_key(open(CA_KEY_PEM, "rb").read(), CA_PASSWORD)
    ca_cert = cx509.load_pem_x509_certificate(open(CA_CERT, "rb").read())

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = cx509.Name([
        cx509.NameAttribute(NameOID.COMMON_NAME, "Pasha GearBridge Author"),
        cx509.NameAttribute(NameOID.ORGANIZATION_NAME, "Personal"),
        cx509.NameAttribute(NameOID.COUNTRY_NAME, "RU"),
    ])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        cx509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(cx509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(cx509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(cx509.KeyUsage(
            digital_signature=True, content_commitment=False, key_encipherment=False,
            data_encipherment=False, key_agreement=False, key_cert_sign=False,
            crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(cx509.ExtendedKeyUsage([ExtendedKeyUsageOID.CODE_SIGNING]), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    with open(AUTHOR_P12, "wb") as f:
        f.write(pkcs12.serialize_key_and_certificates(
            b"gearsync-author", key, cert, None,
            serialization.BestAvailableEncryption(AUTHOR_P12_PASSWORD)))
    return key, cert


def collect(app_dir):
    files = {}
    for root, _dirs, names in os.walk(app_dir):
        for n in names:
            p = os.path.join(root, n)
            rel = os.path.relpath(p, app_dir).replace("\\", "/")
            if rel in ("author-signature.xml", "signature1.xml", "metadata"):
                continue
            files[rel] = open(p, "rb").read()
    return files


def build(app_dir, out_wgt, chain=DIST_DEFAULT):
    akey, acert = ensure_author_keystore()
    ca_cert = cx509.load_pem_x509_certificate(open(CA_CERT, "rb").read())
    dist_p12 = DIST_CHAINS.get(chain, DIST_CHAINS[DIST_DEFAULT])
    dkey, dcert, dchain = pkcs12.load_key_and_certificates(
        open(dist_p12, "rb").read(), DIST_PASSWORD)

    files = collect(app_dir)
    if "config.xml" not in files:
        raise SystemExit("В папке нет config.xml: " + app_dir)
    ordered = sorted(files)
    refs = [(quote(p, safe=""), files[p]) for p in ordered]

    asig = make_sig("AuthorSignature", "author", akey, [acert, ca_cert], refs)
    dsig = make_sig("DistributorSignature", "distributor", dkey,
                    [dcert] + list(dchain or []), [("author-signature.xml", asig)] + refs)

    os.makedirs(os.path.dirname(os.path.abspath(out_wgt)), exist_ok=True)
    with zipfile.ZipFile(out_wgt, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("author-signature.xml", asig)
        for p in ordered:
            z.writestr(p, files[p])
        z.writestr("signature1.xml", dsig)

    print("Подписан пакет: %s (%d байт)" % (out_wgt, os.path.getsize(out_wgt)))
    print("Дистрибьюторская цепочка: %s (%s)" % (chain, dcert.subject.rfc4514_string()))
    print("Файлов в пакете: %d + 2 подписи" % len(ordered))
    for p in ordered:
        print("   ", p)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("Использование: python sign_wgt.py <папка приложения> <out.wgt> [public|partner|platform|legacy]")
    build(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else DIST_DEFAULT)
