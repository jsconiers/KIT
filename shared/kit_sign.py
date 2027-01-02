"""kit_sign: sign a file with any certificate, and check a signature, for Kit's release zips (1.8.32).

A signature is a detached CMS (PKCS #7) signature in DER, FILE.sig beside FILE, with the signer's certificate inside,
so it can be checked anywhere openssl or Windows' own SignedCms runs. Any certificate that can sign will do: one
your organization issues, a code-signing certificate you bought, or a self-signed one you made; what makes it trusted
is the check, not the certificate's maker.

Signing, from wherever the certificate is kept (the key and any password never leave it, and are never printed,
logged, or put on a command line):
  pem:CERT.pem,KEY.pem        a certificate and its private key as PEM files; a key with a passphrase takes it from
                              the environment variable the pass option names
  p12:FILE.p12                a PKCS #12 file (.p12, .pfx); its password from an environment variable, or on a Mac
                              from a Keychain item (by name: KIT_SIGN_PASS_KEYCHAIN), read only when signing
  keychain:NAME               a signing identity in the macOS Keychain, by its certificate's name
                              (`security cms -S -T -N NAME`); macOS asks before the key is used
  windows:THUMBPRINT          a certificate in Windows' certificate store (CurrentUser\\My, then LocalMachine\\My),
                              by its SHA-1 thumbprint, through PowerShell's SignedCms

Checking: the signature must match the file, and the signer must be one you trust: its certificate's SHA-256
fingerprint pinned in RELEASE_SIGNERS (comma-separated; `kit-sign fingerprint` prints it), or a certificate chain
to a CA bundle you name (RELEASE_CA). A good signature from a signer neither names is "signed, but by someone you
haven't said you trust", which isn't enough. openssl does the check (verify only, with -noverify, when the trust
comes from the pinned fingerprint); on Windows without openssl, PowerShell's SignedCms does it.
"""
import base64
import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

TIMEOUT = 120


class SignError(Exception):
    pass


def norm_fp(fp):
    """A SHA-256 fingerprint as 64 lowercase hex characters (colons, spaces, and a "sha256:" prefix dropped)."""
    h = re.sub(r"(?i)^sha-?256[:=]\s*|[^0-9a-f]", "", (fp or "").lower())
    return h if len(h) == 64 else ""


def pins(text):
    return [p for p in (norm_fp(x) for x in re.split(r"[,;\s]+", text or "") if x.strip()) if p]


def openssl():
    exe = os.environ.get("KIT_OPENSSL") or shutil.which("openssl")
    if not exe:
        for cand in ("/opt/homebrew/bin/openssl", "/usr/local/bin/openssl", "/usr/bin/openssl",
                     r"C:\Program Files\Git\usr\bin\openssl.exe", r"C:\Program Files\OpenSSL-Win64\bin\openssl.exe"):
            if os.path.exists(cand):
                return cand
    return exe


def run(cmd, env=None, stdin=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT, env=env,
                           input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise SignError(f"{pathlib.Path(cmd[0]).name} took more than {TIMEOUT}s")
    except OSError as e:
        raise SignError(f"{pathlib.Path(cmd[0]).name} didn't run ({e.strerror or type(e).__name__})")
    return r


def pem_certs(text):
    """The DER bytes of each certificate in PEM text."""
    out = []
    for m in re.finditer(r"-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----", text or "", re.S):
        out.append(base64.b64decode("".join(m.group(1).split())))
    return out


def fingerprint_der(der):
    return hashlib.sha256(der).hexdigest()


def keychain_password(name):
    """A password from a macOS Keychain item, by service name; never printed."""
    r = run(["/usr/bin/security", "find-generic-password", "-s", name, "-w"])
    if r.returncode != 0:
        raise SignError(f"no Keychain item named {name!r} (security find-generic-password -s NAME)")
    return r.stdout.rstrip("\n")


def secret_from(env_name=None, keychain_name=None):
    if env_name:
        v = os.environ.get(env_name)
        if v is None:
            raise SignError(f"the environment variable {env_name} isn't set")
        return v
    if keychain_name:
        return keychain_password(keychain_name)
    return None


def sign(path, out=None, how="", pass_env=None, pass_keychain=None):
    """Sign PATH with the certificate HOW names (pem:CERT,KEY | p12:FILE | keychain:NAME | windows:THUMBPRINT), writing
    the detached DER signature to OUT (PATH.sig). Returns OUT."""
    path = pathlib.Path(path)
    out = pathlib.Path(out) if out else path.with_name(path.name + ".sig")
    tmp_out = out.with_name(out.name + ".part")
    try:
        _sign(path, tmp_out, how, pass_env, pass_keychain)
        os.replace(tmp_out, out)
    except BaseException:
        if tmp_out.exists():                                 # a failed signing leaves nothing that looks like a signature (1.10.2)
            tmp_out.unlink()
        raise
    return out


def _sign(path, tmp_out, how, pass_env, pass_keychain):
    kind, _, arg = (how or "").partition(":")
    kind = kind.strip().lower()
    if not arg:
        raise SignError("say how to sign: pem:CERT.pem,KEY.pem, p12:FILE.p12, keychain:NAME, or windows:THUMBPRINT")
    if kind in ("pem", "p12"):
        ossl = openssl()
        if not ossl:
            raise SignError("openssl isn't installed, so a PEM or PKCS #12 certificate can't sign here")
        secret = secret_from(pass_env, pass_keychain)
        env = dict(os.environ)
        work = tempfile.mkdtemp(prefix="kit-sign-")
        try:
            if kind == "pem":
                parts = [x.strip() for x in arg.split(",")]
                if len(parts) != 2:
                    raise SignError("pem: takes the certificate and the key: pem:CERT.pem,KEY.pem")
                cert, key = (os.path.expanduser(x) for x in parts)
            else:
                p12 = os.path.expanduser(arg)
                if not os.path.exists(p12):
                    raise SignError(f"no such file {p12}")
                # Unpack the PKCS #12 into a private temporary folder: the certificate, and the key encrypted again
                # with the same password, which reaches openssl through its environment, never its command line.
                cert, key = os.path.join(work, "cert.pem"), os.path.join(work, "key.pem")
                env["KIT_SIGN_PASS"] = secret or ""
                keep = ["-passout", "env:KIT_SIGN_PASS"] if secret else ["-nodes"]   # no password: none to keep
                for args in (["pkcs12", "-in", p12, "-clcerts", "-nokeys", "-out", cert, "-passin", "env:KIT_SIGN_PASS"],
                             ["pkcs12", "-in", p12, "-nocerts", "-out", key, "-passin", "env:KIT_SIGN_PASS"] + keep):
                    r = run([ossl] + args, env=env)
                    if r.returncode != 0 and "-legacy" not in args:
                        r = run([ossl] + args + ["-legacy"], env=env)   # an older .p12 under OpenSSL 3
                    if r.returncode != 0:
                        raise SignError("the PKCS #12 file couldn't be opened (wrong password, or not a .p12): "
                                        + _tail(r.stderr))
                os.chmod(key, 0o600)
                secret = secret or None
            for f in (cert, key):
                if not os.path.exists(f):
                    raise SignError(f"no such file {f}")
            cmd = [ossl, "smime", "-sign", "-binary", "-md", "sha256", "-in", str(path), "-signer", cert, "-inkey", key,
                   "-outform", "DER", "-out", str(tmp_out)]
            if secret is not None:
                env["KIT_SIGN_PASS"] = secret
                cmd += ["-passin", "env:KIT_SIGN_PASS"]
            r = run(cmd, env=env)
            if r.returncode != 0:
                raise SignError("openssl couldn't sign: " + _tail(r.stderr))
        finally:
            shutil.rmtree(work, ignore_errors=True)
    elif kind == "keychain":
        sec = os.environ.get("KIT_SIGN_SECURITY") or "/usr/bin/security"
        if not os.path.exists(sec) and not shutil.which(sec):
            raise SignError("keychain: signs on a Mac only (security isn't here)")
        r = run([sec, "cms", "-S", "-T", "-N", arg.strip(), "-i", str(path), "-o", str(tmp_out)])
        if r.returncode != 0:
            raise SignError(f"the Keychain couldn't sign with {arg.strip()!r}: " + _tail(r.stderr))
    elif kind == "windows":
        ps = os.environ.get("KIT_SIGN_POWERSHELL") or shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            raise SignError("windows: signs on Windows only (PowerShell isn't here)")
        thumb = re.sub(r"[^0-9A-Fa-f]", "", arg)
        if len(thumb) != 40:
            raise SignError("windows: takes the certificate's SHA-1 thumbprint (40 hex characters)")
        script = ("$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Security; "
                  f"$c = Get-ChildItem Cert:\\CurrentUser\\My\\{thumb}, Cert:\\LocalMachine\\My\\{thumb} "
                  "-ErrorAction SilentlyContinue | Select-Object -First 1; if (-not $c) { throw 'no such certificate' }; "
                  f"$b = [IO.File]::ReadAllBytes({_ps_lit(path)}); "
                  "$ci = New-Object Security.Cryptography.Pkcs.ContentInfo (,$b); "
                  "$cms = New-Object Security.Cryptography.Pkcs.SignedCms $ci, $true; "
                  "$s = New-Object Security.Cryptography.Pkcs.CmsSigner $c; "
                  "$s.DigestAlgorithm = New-Object Security.Cryptography.Oid '2.16.840.1.101.3.4.2.1'; "
                  "$s.IncludeOption = [Security.Cryptography.X509Certificates.X509IncludeOption]::EndCertOnly; "
                  "$cms.ComputeSignature($s, $false); "
                  f"[IO.File]::WriteAllBytes({_ps_lit(tmp_out)}, $cms.Encode())")
        r = run([ps, "-NoProfile", "-NonInteractive", "-Command", script])
        if r.returncode != 0:
            raise SignError("Windows couldn't sign: " + _tail(r.stderr or r.stdout))
    else:
        raise SignError(f"unknown way to sign {kind!r}: pem, p12, keychain, or windows")
    if not tmp_out.exists() or tmp_out.stat().st_size == 0:
        raise SignError("no signature was written")


def _ps_lit(p):
    return "'" + str(p).replace("'", "''") + "'"


def _tail(s, n=200):
    lines = [ln for ln in (s or "").strip().splitlines() if ln.strip()]
    return (lines[-1] if lines else "no message")[:n]


def signer_info(sig):
    """(subject, SHA-256 fingerprint) of the signer certificate inside a signature, from openssl; or (None, None)."""
    ossl = openssl()
    if not ossl:
        return None, None
    r = run([ossl, "pkcs7", "-inform", "DER", "-in", str(sig), "-print_certs"])
    if r.returncode != 0:
        return None, None
    certs = pem_certs(r.stdout)
    subj = re.search(r"(?m)^subject=\s*(.+)$", r.stdout)
    return (subj.group(1).strip() if subj else None), (fingerprint_der(certs[0]) if certs else None)


def verify(path, sig=None, signers=(), ca=None):
    """{"ok", "signed", "trusted", "fingerprint", "subject", "why"} for PATH and its signature (PATH.sig)."""
    path = pathlib.Path(path)
    sig = pathlib.Path(sig) if sig else path.with_name(path.name + ".sig")
    res = {"ok": False, "signed": False, "trusted": False, "fingerprint": None, "subject": None, "why": "",
           "signature": str(sig)}
    if not sig.exists():
        res["why"] = f"no signature ({sig.name})"
        return res
    want = [p for p in (norm_fp(s) for s in signers) if p]
    ossl = openssl()
    if ossl:
        work = tempfile.mkdtemp(prefix="kit-verify-")
        try:
            signer_pem = os.path.join(work, "signer.pem")
            cmd = [ossl, "smime", "-verify", "-binary", "-inform", "DER", "-in", str(sig), "-content", str(path),
                   "-signer", signer_pem, "-out", os.devnull]
            cmd += (["-CAfile", str(ca), "-purpose", "any"] if ca else ["-noverify"])
            r = run(cmd)
            certs = pem_certs(pathlib.Path(signer_pem).read_text(encoding="utf-8") if os.path.exists(signer_pem) else "")
            if r.returncode != 0:
                res["why"] = ("the signature doesn't match the file, or its certificate isn't trusted by the CA bundle: "
                              + _tail(r.stderr)) if ca else "the signature doesn't match the file: " + _tail(r.stderr)
                return res
            res["signed"] = True
            if certs:
                res["fingerprint"] = fingerprint_der(certs[0])
            res["subject"], fp = signer_info(sig)
            res["fingerprint"] = res["fingerprint"] or fp
        finally:
            shutil.rmtree(work, ignore_errors=True)
    elif os.name == "nt" or os.environ.get("KIT_SIGN_POWERSHELL"):
        ps = os.environ.get("KIT_SIGN_POWERSHELL") or shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            res["why"] = "neither openssl nor PowerShell is here to check it"
            return res
        script = ("$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Security; "
                  f"$b = [IO.File]::ReadAllBytes({_ps_lit(path)}); "
                  "$ci = New-Object Security.Cryptography.Pkcs.ContentInfo (,$b); "
                  "$cms = New-Object Security.Cryptography.Pkcs.SignedCms $ci, $true; "
                  f"$cms.Decode([IO.File]::ReadAllBytes({_ps_lit(sig)})); $cms.CheckSignature($true); "
                  "$c = $cms.SignerInfos[0].Certificate; "
                  "$h = [Security.Cryptography.SHA256]::Create().ComputeHash($c.RawData); "
                  "'FP=' + (($h | ForEach-Object { $_.ToString('x2') }) -join ''); 'SUBJECT=' + $c.Subject")
        r = run([ps, "-NoProfile", "-NonInteractive", "-Command", script])
        if r.returncode != 0:
            res["why"] = "the signature doesn't match the file: " + _tail(r.stderr or r.stdout)
            return res
        res["signed"] = True
        m = re.search(r"FP=([0-9a-f]{64})", r.stdout)
        s = re.search(r"SUBJECT=(.*)", r.stdout)
        res["fingerprint"] = m.group(1) if m else None
        res["subject"] = s.group(1).strip() if s else None
        if ca:
            res["why"] = "a CA bundle can only be checked with openssl; pin the signer's fingerprint instead"
            return res
    else:
        res["why"] = "openssl isn't installed, so the signature can't be checked"
        return res
    if ca:
        res["trusted"] = True
        res["why"] = f"signed, and its certificate chains to {pathlib.Path(ca).name}"
    elif res["fingerprint"] and res["fingerprint"] in want:
        res["trusted"] = True
        res["why"] = "signed by a pinned signer (RELEASE_SIGNERS)"
    elif want:
        res["why"] = (f"signed, but by a certificate that isn't pinned (its SHA-256 is {res['fingerprint']}); "
                      "RELEASE_SIGNERS names others")
    else:
        res["why"] = ("signed, but nothing says whose signature to trust: pin the signer's fingerprint in "
                      f"RELEASE_SIGNERS (its SHA-256 is {res['fingerprint']}) or name a CA bundle in RELEASE_CA")
    res["ok"] = res["signed"] and res["trusted"]
    return res


def cert_fingerprint(path):
    """The SHA-256 fingerprint of a certificate (PEM or DER) or of the signer inside a signature."""
    data = pathlib.Path(path).read_bytes()
    text = data.decode("latin-1")
    certs = pem_certs(text)
    if certs:
        return fingerprint_der(certs[0])
    _subj, fp = signer_info(path)
    if fp:
        return fp
    if data[:1] == b"\x30":
        return fingerprint_der(data)       # a DER certificate
    raise SignError(f"{pathlib.Path(path).name} holds no certificate")


if __name__ == "__main__":
    print(__doc__)
    sys.exit(0)
