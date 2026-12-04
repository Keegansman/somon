"""Current release metadata must agree without renaming legacy user-data folders."""
import ast
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.3.1'


class ReleaseVersionTests(unittest.TestCase):
    def test_server_ui_and_riot_client_identify_current_version(self):
        tree = ast.parse((ROOT / 'server.py').read_text(encoding='utf-8'))
        value = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == 'VERSION' for target in node.targets))
        self.assertEqual(value, VERSION)
        html = (ROOT / 'web/index.html').read_text(encoding='utf-8')
        self.assertRegex(html, rf'id="app-version"[^>]*>v{re.escape(VERSION)}</button>')
        self.assertIn(f'id="somon-changelog-version">v{VERSION}</span>', html)
        self.assertIn(f'app.version || "{VERSION}"', (ROOT / 'web/app.js').read_text(encoding='utf-8'))
        self.assertIn(f"'SetupCoach/{VERSION}'", (ROOT / 'riot_api.py').read_text(encoding='utf-8'))

    def test_native_and_installer_version_keep_identity(self):
        native = (ROOT / 'desktop/CoachWindow.cs').read_text(encoding='utf-8')
        for value in [f'AssemblyVersion("{VERSION}.0")', f'AssemblyFileVersion("{VERSION}.0")',
                      f'AssemblyInformationalVersion("{VERSION}")', 'AssemblyTitle("SOMON")',
                      'AssemblyProduct("SOMON")']:
            self.assertIn(value, native)
        self.assertIn('isolatedProfile = "SetupCoach-0.22.0"', native)
        installer = (ROOT / 'packaging/SetupCoach.iss').read_text(encoding='utf-8')
        for value in [f'#define PackageVersion "{VERSION}"', f'#define PackageFileVersion "{VERSION}.0"',
                      f'#define PackageFileName "SetupCoach-{VERSION}-Windows-x64-Setup"',
                      '#define ProductName "SOMON"', r'SetupIconFile={#StageDir}\web\icon.ico',
                      'AppId={{C7391640-1DB0-4D85-A7EA-5C25C6430FA4}',
                      "{localappdata}\\SetupCoach\\running.lock"]:
            self.assertIn(value, installer)

    def test_release_documentation_covers_every_area(self):
        changelog = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertEqual(next(line for line in changelog.splitlines() if line.startswith('## [')),
                         f'## [{VERSION}] — 2026-12-04')
        app_changelog = json.loads((ROOT / 'somon_changelog.json').read_text(encoding='utf-8'))
        release = app_changelog['releases'][0]
        self.assertEqual(release['version'], VERSION)
        self.assertIn(f'## [{VERSION}] — {release["date"]}', changelog)
        for note in release['added'] + release['changed']:
            self.assertIn(f'- {note}', changelog)
        self.assertIn('## [1.3.0]', changelog)
        self.assertIn('## [1.0.0]', changelog)
        for area in ['Dashboard & Perfil', 'Durante a Partida & Draft Inteligente', 'Campeões & Build Path',
                     'Histórico Completo', 'Coach In-Game v2 & Notch Overlay',
                     'Configurações & Primeiro Acesso', 'Segurança & Privacidade']:
            self.assertIn('### ' + area, changelog)
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn(f'# SOMON · v{VERSION}', readme)
        self.assertIn(f'SetupCoach-{VERSION}-Windows-x64-Setup.exe', readme)
        self.assertIn('%LOCALAPPDATA%\\SetupCoach', readme)
        self.assertIn('sem vínculo ou endosso', readme)
        self.assertIn('173 campeões', readme)


if __name__ == '__main__':
    unittest.main()
