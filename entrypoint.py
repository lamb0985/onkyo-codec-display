"""Prepare only OCD's configuration files, set umask, and drop privileges."""
import os
import sys
import stat
from pathlib import Path

FILES = ("config.json", "inputs.json", "mappings.json", "auth.json", "mappings-pre-0.2.3.json", "mappings-pre-0.2.4.json", "inputs-pre-0.2.3.json")

def runtime_config(env):
    uid = int(env.get("PUID", "1000"))
    gid = int(env.get("PGID", "100"))
    mask_text = env.get("UMASK", "002")
    if not (1 <= uid <= 2147483647 and 1 <= gid <= 2147483647):
        raise ValueError("PUID and PGID must be positive non-root IDs")
    if not 1 <= len(mask_text) <= 4 or any(c not in "01234567" for c in mask_text):
        raise ValueError("UMASK must be octal, for example 002")
    mask = int(mask_text, 8)
    if mask > 0o777:
        raise ValueError("UMASK exceeds 0777")
    return uid, gid, mask

def main():
    uid,gid,mask=runtime_config(os.environ)
    os.umask(mask)
    directory=Path(os.getenv("CONFIG_DIR","/config"))
    directory.mkdir(parents=True,exist_ok=True)
    if not directory.is_dir() or directory.is_symlink():
        raise RuntimeError("Config path must be a real directory")
    for name in FILES:
        file=directory/name
        if file.is_symlink() or (file.exists() and not stat.S_ISREG(file.stat().st_mode)):
            raise RuntimeError("Config files must be regular files: "+name)
    if os.geteuid()==0:
        os.chown(directory,uid,gid)
        for name in FILES:
            file=directory/name
            if file.exists():
                os.chown(file,uid,gid,follow_symlinks=False)
                if name=="auth.json":os.chmod(file,0o600)
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)
    elif (os.geteuid(),os.getegid())!=(uid,gid):
        raise RuntimeError("Container user differs from PUID/PGID; align the runtime user with those variables")
    print(f"OCD running with UID={os.geteuid()} GID={os.getegid()} UMASK={mask:03o}",flush=True)
    os.execv(sys.executable,[sys.executable,"-u","/app/app.py"])

if __name__=="__main__":main()

