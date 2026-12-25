"""
Проверка подписей .wgt: пересчитываем дайджесты и проверяем RSA-подписи.
Если всё сходится — пакет корректен, и отказ часов означает требования к сертификату.
"""
import base64
import hashlib
import sys
import zipfile

from lxml import etree
from cryptography import x509 as cx509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

DSN = "http://www.w3.org/2000/09/xmldsig#"


def q(tag):
    return "{%s}%s" % (DSN, tag)


def check(wgt_path):
    z = zipfile.ZipFile(wgt_path)
    names = z.namelist()
    print("Файлы в пакете:", names)
    ok_all = True
    for sig_name in ("author-signature.xml", "signature1.xml"):
        if sig_name not in names:
            print("!! нет", sig_name)
            ok_all = False
            continue
        root = etree.fromstring(z.read(sig_name))
        si = root.find(q("SignedInfo"))
        key = None
        ki = root.find(q("KeyInfo"))
        certs = []
        for xc in ki.iter(q("X509Certificate")):
            der = base64.b64decode(xc.text)
            certs.append(cx509.load_der_x509_certificate(der))
        # публичный ключ берём из последнего сертификата (обычно сам сертификат подписанта)
        signer = certs[-1]
        pub = signer.public_key()

        print("\n== %s ==" % sig_name)
        for ref in si.findall(q("Reference")):
            uri = ref.get("URI")
            dv = ref.find(q("DigestValue")).text
            if uri == "#prop":
                print("  #prop digest: %s (константа)" % dv[:24])
                continue
            path = uri.replace("%2F", "/")
            try:
                data = z.read(path)
            except KeyError:
                print("  !! нет файла", path)
                ok_all = False
                continue
            calc = base64.b64encode(hashlib.sha512(data).digest()).decode()
            good = calc == dv
            ok_all = ok_all and good
            print("  %-28s %s" % (path, "OK" if good else "РАСХОЖДЕНИЕ"))

        sv = root.find(q("SignatureValue")).text
        signed = etree.tostring(si, method="c14n", exclusive=True)
        verified = False
        for c in certs:
            try:
                c.public_key().verify(base64.b64decode(sv), signed, padding.PKCS1v15(), hashes.SHA512())
                verified = True
                signer = c
                break
            except Exception:
                continue
        if verified:
            print("  RSA-подпись SignedInfo: OK (ключ %s)" % signer.subject.rfc4514_string())
        else:
            print("  RSA-подпись SignedInfo: ОШИБКА — ни один сертификат не подошёл")
            ok_all = False
        for c in certs:
            print("  сертификат:", c.subject.rfc4514_string(), "| подписан:", c.issuer.rfc4514_string())
    print("\nИТОГ:", "подписи корректны" if ok_all else "ЕСТЬ ПРОБЛЕМЫ")
    return ok_all


if __name__ == "__main__":
    check(sys.argv[1])
