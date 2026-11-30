"""Current release metadata must agree without renaming legacy user-data folders."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseVersionTests(unittest.TestCase):
    def test_server_ui_and_riot_client_identify_current_version(self):
        tree = ast.parse((ROOT / 'server.py').read_text(encoding='utf-8'))
        value = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == 'VERSION' for target in node.targets))
        self.assertEqual(value, '1.2.0')
        self.assertIn('id="app-version">v1.2.0', (ROOT / 'web/index.html').read_text(encoding='utf-8'))
        self.assertIn('app.version || "1.2.0"', (ROOT / 'web/app.js').read_text(encoding='utf-8'))
        self.assertIn("'SetupCoach/1.2.0'", (ROOT / 'riot_api.py').read_text(encoding='utf-8'))

    def test_native_and_installer_version_keep_identity(self):
        native = (ROOT / 'desktop/CoachWindow.cs').read_text(encoding='utf-8')
        for value in ['AssemblyVersion("1.2.0.0")', 'AssemblyFileVersion("1.2.0.0")',
                      'AssemblyInformationalVersion("1.2.0")', 'AssemblyTitle("SOMON")',
                      'AssemblyProduct("SOMON")']:
            self.assertIn(value, native)
        self.assertIn('isolatedProfile = "SetupCoach-0.22.0"', native)
        installer = (ROOT / 'packaging/SetupCoach.iss').read_text(encoding='utf-8')
        for value in ['#define PackageVersion "1.2.0"', '#define PackageFileVersion "1.2.0.0"',
                      '#define PackageFileName "SetupCoach-1.2.0-Windows-x64-Setup"',
                      '#define ProductName "SOMON"', r'SetupIconFile={#StageDir}\web\icon.ico',
                      'AppId={{C7391640-1DB0-4D85-A7EA-5C25C6430FA4}',
                      "{localappdata}\\SetupCoach\\running.lock"]:
            self.assertIn(value, installer)

    def test_release_documentation_covers_every_area(self):
        changelog = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertIn('## [1.2.0]', changelog)
        self.assertIn('## [1.0.0]', changelog)
        for area in ['Dashboard & Perfil', 'Durante a Partida & Draft Inteligente', 'Campeões & Build Path',
                     'Histórico Completo', 'Coach In-Game v2 & Notch Overlay',
                     'Configurações & Primeiro Acesso', 'Segurança & Privacidade']:
            self.assertIn('### ' + area, changelog)
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('SetupCoach-1.2.0-Windows-x64-Setup.exe', readme)
        self.assertIn('%LOCALAPPDATA%\\SetupCoach', readme)
        self.assertIn('sem vínculo ou endosso', readme)
        self.assertIn('173 campeões', readme)


if __name__ == '__main__':
    unittest.main()
