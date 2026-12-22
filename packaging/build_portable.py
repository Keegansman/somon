"""Build and audit the portable Windows payload, without reading user preferences.

Usage: runtime/python.exe packaging/build_portable.py [--smoke]
Existing output is never removed or overwritten. Tests use --data-dir explicitly.
"""
import argparse
import ast
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MODULES = '''ai_knowledge ai_match_review ai_memory app_updater aram_balance aram_build_cache aram_build_source aram_builds_catalog aram_fun_builds
aram_hub build_cache build_evidence build_packages build_sanitizer build_source champion_assets coach
dashboard_history demo desktop_launcher draft_advisor draft_plans engine
friend_highlights game_assets history_backfill history_store item_assets items_hub
lcu_history_sync league_client legacy_import local_history local_scoreboard
mastery_cache match_details matchup_notes matchup_stats matchups notifications observed_matches
offline_builds offmeta_builds ollama_client opgg_build_parser otp_builds overlay overlay_layouts
overlay_worker patch_catalog patch_notes personal_configurations player_profiles
preparation profile_icons purchase_guide purchase_plans queue_status ranked_cache
ranked_emblems riot_api rune_recommendations scouting server situational_guidance somon_ai_client somon_score speech'''.split()
WEB = ['app.js', 'champion-profiles.json', 'icon.ico', 'icon.svg', 'index.html',
       'style.css', 'theme-init.js', 'assets/dashboard-sidebar.jpg', 'assets/sidebar-oled.jpg',
       'assets/sidebar-void.jpg', 'assets/sidebar-challenger.jpg', 'assets/sidebar-emerald.jpg']
DESKTOP = ['SetupCoach.exe', 'Microsoft.Web.WebView2.Core.dll',
           'Microsoft.Web.WebView2.WinForms.dll', 'WebView2Loader.dll']
KNOWLEDGE = {'knowledge/manifest.json', 'knowledge/README.md', 'knowledge/meta/rules.json',
             'knowledge/items/items.json', 'knowledge/runes/runes.json',
             *(f'knowledge/champions/{role}.json' for role in ('top', 'jungle', 'mid', 'adc', 'support'))}
REQUIRED = {'server.py', 'patch_catalog.py', 'lcu_history_sync.py', 'matchup_notes.py', 'INICIAR.bat',
            'somon_ai_client.py', 'ai_knowledge.py', 'ai_match_review.py', 'ai_memory.py', *KNOWLEDGE,
            'NOTICE.txt', 'README.md', 'CHANGELOG.md', 'certs/riotgames.pem', 'runtime/python.exe', 'runtime/pythonw.exe',
            'runtime/python314._pth', 'runtime/python314.zip', 'runtime/LICENSE.txt',
            *('web/' + name for name in WEB), *('desktop/' + name for name in DESKTOP)}
FORBIDDEN = {'.backups', '.dev-data', '.git', 'dist', 'tests', 'cloud', 'planejamento', '__pycache__',
             'qa', 'window-profile', 'webview-profile', 'settings.json', 'history.json',
             'history.sqlite3', 'active-session.json', 'riot-profiles.json', 'running.lock', 'matchup_notes.json',
             'ai_client.json', 'ai_memory.json'}
SECRET_PATTERNS = [re.compile(b'RGAPI-', re.I),
                   re.compile(rb'#token=[A-Za-z0-9_-]{20,}'),
                   re.compile(rb'["\']token["\']\s*:\s*["\'][A-Za-z0-9_-]{43}["\']')]


def safe_path(path):
    """Reject links/junctions before reads or writes; OneDrive files stay usable."""
    path = Path(path).absolute()
    for parent in (path, *path.parents):
        if parent.exists() or parent.is_symlink():
            info = parent.lstat()
            tag = getattr(info, 'st_reparse_tag', 0)
            cloud = tag & 0xFFFF0FFF == 0x9000001A
            if stat.S_ISLNK(info.st_mode) or (getattr(info, 'st_file_attributes', 0) & 0x400 and not cloud):
                raise ValueError('Link or junction refused: ' + str(parent))
    return path


def production_files(root=ROOT):
    files = {name + '.py' for name in MODULES} | KNOWLEDGE
    for name in MODULES:
        tree = ast.parse((root / (name + '.py')).read_text(encoding='utf-8-sig'))
        for node in ast.walk(tree):
            imports = [a.name.split('.')[0] for a in node.names] if isinstance(node, ast.Import) else (
                [node.module.split('.')[0]] if isinstance(node, ast.ImportFrom) and node.module else [])
            for dependency in imports:
                if (root / (dependency + '.py')).is_file() and dependency not in MODULES:
                    raise ValueError('Production import missing from allowlist: ' + dependency)
    files.update(['INICIAR.bat', 'ABRIR_APP.bat', 'notifier.ps1', 'speaker.ps1',
                  'NOTICE.txt', 'README.md', 'CHANGELOG.md', 'somon_changelog.json', 'champion_combos.json', 'certs/riotgames.pem'])
    files.update('web/' + name for name in WEB)
    # Reuse the established embedded-runtime inventory, never recursively copy runtime/.
    build = (root / 'packaging/build.ps1').read_text(encoding='utf-8-sig')
    runtime = re.search(r'\$runtimeFiles\s*=\s*@\((.*?)\)', build, re.S)
    if not runtime:
        raise ValueError('Embedded runtime allowlist missing')
    files.update('runtime/' + name for name in re.findall(r"'([^']+)'", runtime[1]))
    # Only active public data consumed at runtime, not historical QA/export folders.
    offline = root / 'offline-data'
    pointer = (offline / 'current.txt').read_text(encoding='utf-8').strip()
    if not re.fullmatch(r'[A-Za-z0-9_.-]+\.json', pointer) or '..' in pointer:
        raise ValueError('Unsafe offline pointer')
    files.update('offline-data/' + name for name in [pointer, 'current.txt', 'draft-plans.json',
                                                    'matchup-sources.json', 'demo-matchups-26.22.json',
                                                    'draft-meta-16.23.json', 'build-rules.json'])
    package = json.loads((offline / 'build-patches/current.json').read_text(encoding='utf-8'))
    if not re.fullmatch(r'builds-[0-9.]+-[0-9a-f]{16}\.json', package['file']):
        raise ValueError('Unsafe editorial pointer')
    files.update('offline-data/build-patches/' + name for name in [package['file'], 'current.json',
                 'item-details-26.22.json', 'champion-cards-p15.json', 'flexible-builds.json',
                 'purchase-comparisons.json', 'metadata-v1.0-candidato/evidence-binding.json',
                 'metadata-v1.0-candidato/EVIDENCIAS_820_v1_0_CANDIDATO.json'])
    tree = ast.parse((root / 'situational_guidance.py').read_text(encoding='utf-8'))
    hashes = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == 'M10B2_HASHES' for target in node.targets))
    files.update('offline-data/build-patches/metadata-m10b2/' + name for name in hashes)
    files.update('desktop/' + name for name in DESKTOP if name != 'SetupCoach.exe')
    files.update('desktop/licenses/' + name for name in ['LICENSE.txt', 'NOTICE.txt'])
    return sorted(files)


def inspect_file(relative, raw):
    path = PurePosixPath(relative)
    if (path.is_absolute() or '..' in path.parts or '\\' in relative or ':' in relative
            or any(part.lower() in FORBIDDEN for part in path.parts)
            or (path.parts and path.parts[0].lower() == 'knowledge' and relative not in KNOWLEDGE)
            or path.suffix.lower() in {'.pyc', '.log', '.sqlite', '.sqlite3', '.tmp', '.bak'}
            or path.name.lower().endswith(('.sqlite3-wal', '.sqlite3-shm'))):
        raise ValueError('Forbidden package path: ' + relative)
    if any(pattern.search(raw) for pattern in SECRET_PATTERNS):
        raise ValueError('Credential/session pattern detected in: ' + relative)


def audit_folder(folder, expected=None):
    folder = safe_path(folder)
    hashes = {}
    for path in sorted(folder.rglob('*')):
        safe_path(path)
        relative = path.relative_to(folder).as_posix()
        if path.is_dir():
            if any(part.lower() in FORBIDDEN for part in PurePosixPath(relative).parts):
                raise ValueError('Forbidden directory: ' + relative)
            continue
        raw = path.read_bytes()
        inspect_file(relative, raw)
        hashes[relative] = hashlib.sha256(raw).hexdigest()
    if not REQUIRED.issubset(hashes):
        raise ValueError('Missing essential files: ' + ', '.join(sorted(REQUIRED - hashes.keys())))
    if expected is not None and set(hashes) != set(expected):
        raise ValueError('Unexpected/missing package files')
    batch = (folder / 'INICIAR.bat').read_bytes()
    if b'\r\n' not in batch or b'\n' in batch.replace(b'\r\n', b''):
        raise ValueError('INICIAR.bat must preserve CRLF')
    if b'..' not in (folder / 'runtime/python314._pth').read_bytes().splitlines():
        raise ValueError('Embedded runtime parent path missing')
    manifest = folder / 'MANIFEST_SHA256.txt'
    if manifest.exists():
        recorded = {}
        for line in manifest.read_text(encoding='utf-8').splitlines():
            digest, name = line.split('  ', 1)
            if name in recorded or not re.fullmatch(r'[0-9a-f]{64}', digest):
                raise ValueError('Invalid manifest entry')
            recorded[name] = digest
        if recorded != {name: digest for name, digest in hashes.items() if name != manifest.name}:
            raise ValueError('Package manifest mismatch')
    return hashes


def audit_zip(archive, expected):
    found = {}
    with zipfile.ZipFile(safe_path(archive)) as bundle:
        for entry in bundle.infolist():
            if not entry.filename.startswith('SetupCoach-Local/') or entry.is_dir():
                raise ValueError('Invalid ZIP root or directory entry')
            relative = entry.filename[len('SetupCoach-Local/'):]
            if relative in found or stat.S_ISLNK(entry.external_attr >> 16) or entry.file_size > 64 * 1024 * 1024:
                raise ValueError('Duplicate/link ZIP entry')
            raw = bundle.read(entry)
            inspect_file(relative, raw)
            found[relative] = hashlib.sha256(raw).hexdigest()
    if found != expected:
        raise ValueError('ZIP and audited folder differ')
    return {'files': len(found), 'privacy_audit': 'passed', 'zip_matches_folder': True}


def build(root=ROOT):
    root = safe_path(root)
    destination = safe_path(root / 'dist/SetupCoach-Local')
    archive = safe_path(root / 'dist/SetupCoach-Local.zip')
    if destination.exists() or archive.exists():
        raise ValueError('Output exists; move it aside first. No output was deleted or overwritten.')
    files = production_files(root)
    destination.mkdir(parents=True)
    for relative in files:
        source = safe_path(root / relative)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    compiler = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    command = [str(safe_path(compiler)), '/nologo', '/target:winexe', '/platform:x64',
               '/out:' + str(destination / 'desktop/SetupCoach.exe'),
               '/win32icon:' + str(root / 'web/icon.ico'), '/reference:System.Windows.Forms.dll',
               '/reference:System.Drawing.dll', '/reference:System.Net.Http.dll',
               *('/reference:' + str(destination / 'desktop' / name) for name in DESKTOP[1:3]),
               str(safe_path(root / 'desktop/CoachWindow.cs'))]
    subprocess.run(command, check=True, capture_output=True, timeout=90)
    # No personal-channel marker: the portable launcher uses the normal first-access flow.
    expected = set(files) | {'desktop/SetupCoach.exe', 'PRIMEIRO_ACESSO.txt'}
    (destination / 'PRIMEIRO_ACESSO.txt').write_text(
        'SOMON 1.7.0 - Windows 10/11 x64\n\n'
        'Extraia todo o ZIP antes de abrir INICIAR.bat. Requer WebView2 Evergreen e .NET Framework 4.6.2+.\n'
        'Primeiro acesso: abra o LoL e faca login. A tela de boas-vindas detecta a conta pelo cliente.\n'
        'Tambem e possivel informar Riot ID manualmente ou explorar a Demonstracao.\n'
        'Contas existentes entram no Dashboard. Dados ficam em %LOCALAPPDATA%\\SetupCoach.\n\n'
        'Para testar sem alterar sua conta, use uma pasta temporaria NOVA e vazia.\n'
        'No Prompt de Comando (cmd):\n'
        '.\\INICIAR.bat --data-dir "%TEMP%\\SetupCoach-PrimeiroAcesso-146"\n'
        'Ao terminar, encerre pelo painel antes de remover apenas essa pasta temporaria.\n'
        'Licencas e fontes: NOTICE.txt, runtime/LICENSE.txt e desktop/licenses/.\n', encoding='utf-8')
    hashes = audit_folder(destination, expected)
    (destination / 'MANIFEST_SHA256.txt').write_text(''.join(f'{digest}  {name}\n' for name, digest in sorted(hashes.items())), encoding='utf-8')
    expected.add('MANIFEST_SHA256.txt')
    hashes = audit_folder(destination, expected)
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for relative in sorted(hashes):
            entry = zipfile.ZipInfo('SetupCoach-Local/' + relative, date_time=(2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry, (destination / relative).read_bytes())
    result = audit_zip(archive, hashes)
    return {**result, 'folder': str(destination), 'zip': str(archive),
            'folder_bytes': sum((destination / name).stat().st_size for name in hashes),
            'zip_bytes': archive.stat().st_size, 'zip_sha256': hashlib.sha256(archive.read_bytes()).hexdigest()}


def smoke(folder):
    """Run the exact packaged runtime, keeping tokens and identities out of output."""
    folder = safe_path(folder)
    report = {}
    with tempfile.TemporaryDirectory(prefix='setupcoach-first-access-') as directory:
        data = Path(directory)
        if any(data.iterdir()):
            raise ValueError('First-access directory must start empty')
        process = subprocess.Popen([str(folder / 'runtime/python.exe'), '-B', str(folder / 'server.py'),
            '--data-dir', directory, '--port', '0', '--no-browser', '--no-voice',
            '--no-notifications', '--no-overlay'], cwd=folder, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        session = None
        def request(path, body=None, authenticated=True):
            address = urlsplit(session['origin'])
            if address.hostname != '127.0.0.1':
                raise ValueError('Smoke server must use loopback')
            connection = http.client.HTTPConnection(address.hostname, address.port, timeout=5)
            headers = {'Origin': session['origin']}
            if authenticated:
                headers['X-Setup-Token'] = session['token']
            if body is not None:
                headers['Content-Type'] = 'application/json'
            try:
                connection.request('POST' if body is not None else 'GET', path,
                                   json.dumps(body) if body is not None else None, headers)
                response = connection.getresponse()
                raw = response.read()
                value = json.loads(raw) if 'application/json' in response.getheader('Content-Type', '') else raw
                return response.status, value
            finally:
                connection.close()
        try:
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline and process.poll() is None:
                path = data / 'active-session.json'
                if path.exists():
                    session = json.loads(path.read_text(encoding='utf-8'))
                    break
                time.sleep(.1)
            if not session or not re.fullmatch(r'[A-Za-z0-9_-]{43}', session.get('token', '')):
                raise ValueError('Packaged server did not publish a valid session')
            code, identity = request('/api/session')
            tree = ast.parse((folder / 'server.py').read_text(encoding='utf-8-sig'))
            version = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                           and any(isinstance(target, ast.Name) and target.id == 'VERSION' for target in node.targets))
            if (code != 200 or identity.get('app', {}).get('version') != version
                    or request('/api/patch/status', authenticated=False)[0] != 401):
                raise ValueError('Session authentication smoke failed')
            code, state = request('/api/state')
            if code != 200 or state.get('app', {}).get('mode') != 'live':
                raise ValueError('First access must wait for the real client, not start Demo')
            code, accounts = request('/api/riot-profiles')
            if code != 200 or not isinstance(accounts.get('profiles'), list):
                raise ValueError('New-user account endpoint unavailable')
            code, lcu = request('/api/lcu/current-account')
            if code != 200 or type(lcu.get('connected')) is not bool:
                raise ValueError('LCU endpoint smoke failed')
            # A live LCU can connect the first account before our first HTTP read.
            # Accept only the exact client identity, never preinstalled user data.
            initial_profiles = accounts['profiles']
            if initial_profiles:
                identity = (lcu.get('game_name', '') + '#' + lcu.get('tag_line', '')).casefold()
                if (not lcu['connected'] or len(initial_profiles) != 1
                        or initial_profiles[0].get('riot_id', '').casefold() != identity
                        or initial_profiles[0].get('region') != lcu.get('region')):
                    raise ValueError('Unexpected account in isolated first-access data')
            elif accounts.get('main_id') or accounts.get('selected_id'):
                raise ValueError('Empty account state has an unexpected selection')
            code, patch = request('/api/patch/status')
            if code != 200 or not {'local_patch', 'latest_patch', 'editorial_patch', 'updating', 'error'}.issubset(patch):
                raise ValueError('Patch endpoint smoke failed')
            for path in ['/', '/app.js', '/style.css', '/champion-profiles.json', '/assets/dashboard-sidebar.jpg']:
                if request(path)[0] != 200:
                    raise ValueError('Essential packaged static missing: ' + path)
            code, editorial = request('/api/preparation/catalog?view=editorial')
            if code != 200 or not editorial.get('editorial', {}).get('builds'):
                raise ValueError('Editorial catalog absent in packaged runtime')
            report = {'loopback': True, 'authenticated_session': True, 'initial_directory_empty': True,
                      'accounts_at_first_read': len(initial_profiles), 'lcu_autodetected': bool(initial_profiles),
                      'initial_mode': 'live', 'version': version,
                      'lcu_endpoint': 'passed', 'patch_endpoint': 'passed',
                      'essential_statics': 'passed', 'editorial_builds': len(editorial['editorial']['builds'])}
        finally:
            if process.poll() is None and session:
                try:
                    request('/api/action', {'action': 'shutdown'})
                    process.wait(timeout=12)
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    process.terminate()
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
            error = process.stderr.read() if process.stderr else b''
            if process.stderr:
                process.stderr.close()
            if process.returncode != 0:
                # Do not echo a process dump: it may contain an ephemeral session URL.
                raise ValueError('Packaged process did not exit cleanly; code=' + str(process.returncode))
        report['process_exit'] = process.returncode
    report['temporary_data_removed'] = not data.exists()
    # Running the portable Python with -B leaves the audited package unchanged.
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args()
    if args.audit_only:
        folder = ROOT / 'dist/SetupCoach-Local'
        result = audit_zip(ROOT / 'dist/SetupCoach-Local.zip', audit_folder(folder))
    else:
        result = build()
    if args.smoke:
        result['smoke'] = smoke(ROOT / 'dist/SetupCoach-Local')
        audit_zip(ROOT / 'dist/SetupCoach-Local.zip', audit_folder(ROOT / 'dist/SetupCoach-Local'))
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
