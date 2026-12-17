#!/usr/bin/env python3
"""Tests for signed releases with any certificate (1.8.32): kit-sign signs with a PEM certificate and key, a PKCS #12
file (its password from the environment, never printed), and a macOS Keychain identity (a stand-in for `security`);
verify trusts a pinned SHA-256 fingerprint or a CA chain and nothing else; a changed file fails; and kit-update
--zip checks a release zip's signature: a bad one always refuses, an unsigned or unpinned one only with
RELEASE_REQUIRE_SIGNATURE on. Throwaway certificates made with openssl in a temp folder.

  python3 tests/test_sign.py
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SIGN = REPO / "shared/bin/kit-sign"
UPDATE = REPO / "shared/bin/kit-update"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


OSSL = shutil.which("openssl")
if not OSSL:
    print("skip: openssl isn't installed")
    sys.exit(0)

T = pathlib.Path(tempfile.mkdtemp(prefix="kit-sign-"))
HOME = T / "home"
(HOME / "Claude/Agents/kit/.install/shared/morning").mkdir(parents=True)
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("RELEASE_", "KIT_SIGN"))}
ENV.update(HOME=str(HOME), USERPROFILE=str(HOME), KIT_DIR=str(HOME / "Claude/Agents/kit"), PYTHONUTF8="1")


def sh(*cmd, env=None):
    return subprocess.run(list(map(str, cmd)), capture_output=True, text=True, env=env or ENV, timeout=120)


def ks(*args, **extra):
    r = sh(sys.executable, SIGN, *args, env=dict(ENV, **extra))
    return r.returncode, r.stdout, r.stderr


try:
    # A self-signed signer, a CA with a signer under it, and a stranger.
    for name in ("me", "stranger"):
        sh(OSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", T / f"{name}.key", "-out", T / f"{name}.pem",
           "-subj", f"/CN=Kit {name}", "-days", "2")
    sh(OSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", T / "ca.key", "-out", T / "ca.pem",
       "-subj", "/CN=Kit Test CA", "-days", "2", "-addext", "basicConstraints=critical,CA:TRUE",
       "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    sh(OSSL, "req", "-newkey", "rsa:2048", "-nodes", "-keyout", T / "leaf.key", "-out", T / "leaf.csr",
       "-subj", "/CN=Kit Release Signer")
    sh(OSSL, "x509", "-req", "-in", T / "leaf.csr", "-CA", T / "ca.pem", "-CAkey", T / "ca.key", "-CAcreateserial",
       "-out", T / "leaf.pem", "-days", "2")
    secret = "correct horse " + "battery staple"
    sh(OSSL, "pkcs12", "-export", "-in", T / "me.pem", "-inkey", T / "me.key", "-out", T / "me.p12", "-passout",
       "env:P12PW", env=dict(ENV, P12PW=secret))

    f = T / "KIT-9.9.9-abc1234.zip"
    f.write_bytes(b"release bytes " * 100)
    code, out, err = ks("sign", f, "--with", f"pem:{T / 'me.pem'},{T / 'me.key'}")
    fp = ks("fingerprint", T / "me.pem")[1].strip()
    ok(code == 0 and (T / (f.name + ".sig")).exists() and fp in out and len(fp) == 64,
       "sign with a PEM certificate and key; it prints the fingerprint to pin", (out, err))
    ok(ks("fingerprint", T / (f.name + ".sig"))[1].strip() == fp, "the fingerprint of the signer inside a signature")
    code, out, err = ks("verify", f, "--signer", fp)
    ok(code == 0 and "trusted" in out and "pinned signer" in out, "a pinned signer is trusted", (out, err))
    code, out, err = ks("verify", f, "--signer", ":".join(fp[i:i + 2] for i in range(0, 64, 2)).upper())
    ok(code == 0, "a fingerprint with colons and capitals is the same pin", (out, err))
    code, out, err = ks("verify", f)
    ok(code == 1 and "nothing says whose signature to trust" in out, "a good signature from nobody pinned isn't enough",
       out)
    code, out, err = ks("verify", f, RELEASE_SIGNERS=fp)
    ok(code == 0, "RELEASE_SIGNERS pins it", (out, err))
    code, out, err = ks("verify", f, "--signer", ks("fingerprint", T / "stranger.pem")[1].strip())
    ok(code == 1 and "isn't pinned" in out, "another certificate's pin doesn't trust it", out)
    data = f.read_bytes()
    f.write_bytes(data + b"x")
    code, out, err = ks("verify", f, "--signer", fp)
    ok(code == 1 and "doesn't match the file" in out, "a changed file fails", out)
    f.write_bytes(data)

    g = T / "p12.zip"
    g.write_bytes(b"other release")
    code, out, err = ks("sign", g, "--with", f"p12:{T / 'me.p12'}", "--pass-env", "P12PW", P12PW=secret)
    ok(code == 0 and ks("verify", g, "--signer", fp)[0] == 0 and secret not in out + err,
       "sign with a PKCS #12 file, its password from the environment and never shown", (out, err))
    code, out, err = ks("sign", g, "--with", f"p12:{T / 'me.p12'}", "--pass-env", "P12PW", P12PW="wrong")
    ok(code == 1 and "couldn't be opened" in err and "wrong" not in err.split("couldn't be opened")[0],
       "a wrong password: refused, nothing printed of it", err)
    code, out, err = ks("sign", g, "--with", f"p12:{T / 'me.p12'}", "--pass-env", "NOT_SET_VAR")
    ok(code == 1 and "NOT_SET_VAR isn't set" in err, "a password variable that isn't set: says so", err)

    # The CA route: a leaf certificate under a CA bundle you name.
    h = T / "ca.zip"
    h.write_bytes(b"ca release")
    ks("sign", h, "--with", f"pem:{T / 'leaf.pem'},{T / 'leaf.key'}")
    code, out, err = ks("verify", h, "--ca", T / "ca.pem")
    ok(code == 0 and "chains to ca.pem" in out, "a certificate that chains to the CA bundle is trusted", (out, err))
    code, out, err = ks("verify", f, "--ca", T / "ca.pem")
    ok(code == 1, "one that doesn't chain to it isn't", (out, err))

    # A macOS Keychain identity, through a stand-in for `security` that signs with openssl.
    fake = T / "security"
    fake.write_text(f"""#!/bin/sh
printf '%s\\n' "$@" > {T / 'security-args.txt'}
in=""; out=""
while [ $# -gt 0 ]; do case "$1" in -i) in="$2"; shift;; -o) out="$2"; shift;; esac; shift; done
exec {OSSL} smime -sign -binary -md sha256 -in "$in" -signer {T / 'me.pem'} -inkey {T / 'me.key'} -outform DER -out "$out"
""")
    fake.chmod(0o755)
    k = T / "kc.zip"
    k.write_bytes(b"keychain release")
    code, out, err = ks("sign", k, "--with", "keychain:Kit Release Signer", KIT_SIGN_SECURITY=str(fake))
    args = (T / "security-args.txt").read_text().split("\n") if (T / "security-args.txt").exists() else []
    ok(code == 0 and args[:5] == ["cms", "-S", "-T", "-N", "Kit Release Signer"] and ks("verify", k, "--signer", fp)[0] == 0,
       "a Keychain identity signs detached (security cms -S -T -N NAME)", (out, err, args))
    code, out, err = ks("sign", k, "--with", "carrier-pigeon:x")
    ok(code == 1 and "unknown way to sign" in err, "an unknown way to sign is refused", err)

    # kit-update --zip and the signature beside it.
    def release_zip(path):
        files = {"VERSION": "9.9.9\n", "CHANGELOG.md": "# Changelog\n\n## [9.9.9] - 2027-01-01\n- x\n",
                 "install.sh": "#!/bin/sh\n", "install.ps1": "\n", "platform/mac/install.sh": "#!/bin/sh\n",
                 "platform/windows/install.ps1": "\n", "kit/KIT.md": "# Kit\n", "shared/kit_setup.py": "\n"}
        with zipfile.ZipFile(path, "w") as z:
            for n, d in files.items():
                z.writestr(f"KIT-9.9.9/{n}", d)
            z.comment = b"a" * 40
        return path
    z = release_zip(T / "KIT-9.9.9-aaaaaaa.zip")

    def upd(*args, **extra):
        r = sh(sys.executable, UPDATE, "--zip", z, *args, env=dict(ENV, **extra))
        return r.returncode, r.stdout + r.stderr
    code, out = upd()
    ok(code == 0 and "Signature: none" in out, "unsigned, nothing required: it says so and goes on", out)
    code, out = upd(RELEASE_REQUIRE_SIGNATURE="on")
    ok(code == 1 and "refused: no signature" in out, "unsigned with RELEASE_REQUIRE_SIGNATURE on: refused", out)
    ks("sign", z, "--with", f"pem:{T / 'me.pem'},{T / 'me.key'}")
    code, out = upd(RELEASE_SIGNERS=fp, RELEASE_REQUIRE_SIGNATURE="on")
    ok(code == 0 and "Signature: trusted" in out, "signed by a pinned signer: trusted", out)
    code, out = upd(RELEASE_REQUIRE_SIGNATURE="on")
    ok(code == 1 and "nothing says whose signature to trust" in out, "signed by nobody pinned, required: refused", out)
    code, out = upd()
    ok(code == 0 and "Signature: signed, but nothing says" in out, "signed by nobody pinned, not required: a warning", out)
    sigdata = (T / (z.name + ".sig")).read_bytes()
    (T / (z.name + ".sig")).write_bytes(sigdata[:-40] + bytes(40))
    code, out = upd(RELEASE_SIGNERS=fp)
    ok(code == 1 and "the signature check failed" in out, "a damaged signature always refuses", out)
    (T / (z.name + ".sig")).write_bytes(sigdata)
    code, out = upd("--sig", T / "nowhere.sig")
    ok(code == 1 and "no signature file" in out, "--sig naming a file that isn't there: refused", out)
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nsigned release tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
