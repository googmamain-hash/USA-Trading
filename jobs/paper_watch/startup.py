"""Optional Windows sign-in launcher. No scheduled tasks, credentials, or elevation."""
from pathlib import Path
import os,sys
import ctypes
ROOT=Path(__file__).resolve().parent
MARKER=b'@rem USA Trading paper watch V13\r\n'

def folder():
    buf=ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None,7,None,0,buf)!=0 or not buf.value:
        raise OSError('Startup folder unavailable')
    return Path(buf.value)

def configure(directory,root,action):
    file=directory/'USA_Trading_Paper_V13.cmd'
    target=root/'Start.cmd'
    value=MARKER+('@call "'+str(target)+'"\r\n').encode('ascii')
    if file.exists() and file.read_bytes()!=value:
        raise FileExistsError('Existing launcher differs. No changes.')
    if action=='enable':
        if not target.is_file():raise FileNotFoundError(target)
        if not file.exists():
            with file.open('xb') as f:f.write(value)
    elif action=='disable':
        if file.exists():file.unlink()
    elif action!='status':raise ValueError(action)
    return file.exists()

if __name__=='__main__':
    if ROOT!=Path('C:/USA Trading/jobs/paper_watch'):
        raise SystemExit('Run from the installed copy only.')
    print('Start at sign-in enabled' if configure(folder(),ROOT,sys.argv[1]) else 'Start at sign-in disabled')
