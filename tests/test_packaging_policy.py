import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


class PackagingPolicyTests(unittest.TestCase):
    def test_unreviewed_distribution_is_explicitly_blocked(self):
        policy=json.loads((ROOT/'packaging/RELEASE_POLICY.json').read_text(encoding='utf-8'))
        self.assertFalse(policy['third_party_distribution_approved'])
        self.assertFalse(policy['riot_product_registration_verified'])
        script=(ROOT/'packaging/build.ps1').read_text(encoding='utf-8')
        self.assertIn("[string]$BuildType = 'ThirdPartyRelease'", script)
        self.assertIn("[ValidateSet('ThirdPartyRelease', 'LocalPersonal', 'LocalPersonalStableCandidate', 'LocalPersonalStable', 'LocalUpdate')]", script)
        release_branch, local_branch = script.split("if ($BuildType -eq 'ThirdPartyRelease') {", 1)[1].split(
            "} elseif ($BuildType -eq 'LocalUpdate') {", 1)
        self.assertIn('Check-ReleasePolicy.ps1', release_branch)
        self.assertIn('RELEASE_POLICY.json', release_branch)
        self.assertIn('não redistribuir a terceiros', local_branch.split('}', 1)[0])
        self.assertIn('BUILD_CHANNEL.txt', script)
        self.assertIn("$rcVersion = '0.22.0 RC1'", script)
        self.assertIn("$stableVersion = '1.3.1'", script)

    def test_packaging_preserves_sqlite_history_module_and_excludes_user_files(self):
        from packaging.build_portable import production_files

        script = (ROOT / 'packaging/build.ps1').read_text(encoding='utf-8')
        files = production_files()
        self.assertIn('production_files()', script)
        self.assertTrue({'history_store.py', 'overlay.py', 'overlay_worker.py', 'runtime/sqlite3.dll',
                         'runtime/_sqlite3.pyd'}.issubset(files))
        self.assertTrue({'history.json', 'history.sqlite3'}.isdisjoint(Path(name).name for name in files))
        self.assertNotIn('--no-overlay', script)

    def test_setup_blocks_upgrade_while_app_is_open_and_has_no_autostart(self):
        iss=(ROOT/'packaging/SetupCoach.iss').read_text(encoding='utf-8')
        build=(ROOT/'packaging/build.ps1').read_text(encoding='utf-8')
        self.assertIn('AppMutex=Local\\SetupCoach.Desktop',iss)
        self.assertIn('CheckForMutexes',iss)
        self.assertNotRegex(iss,r'(?im)^Run:.*(Run|Startup|autostart)')
        self.assertIn('Flags: unchecked',iss)
        self.assertIn('AppVersion={#PackageVersion}',iss)
        self.assertIn('VersionInfoVersion={#PackageFileVersion}',iss)
        self.assertIn('AppVersion={#PackageVersion}',iss)
        self.assertIn('VersionInfoVersion={#PackageFileVersion}',iss)
        self.assertIn("$personalBuildDefine = '/DPersonalBuild=1'",build)
        self.assertIn("$installDirectory = '{localappdata}\\Programs\\SetupCoach-RC1'",build)
        self.assertIn("$stablePersonalDefine = '/DStablePersonalBuild=1'",build)
        self.assertIn("$installDirectory = '{localappdata}\\Programs\\SetupCoach-0.22.0'",build)
        self.assertIn("$productName = 'Setup Coach 0.22.0 (Pessoal)'",build)
        self.assertIn("$startMenuGroup = 'Setup Coach 0.22.0 (Pessoal)'",build)
        self.assertIn("$personalBuildDefine = ''",build)
        self.assertIn("$installDirectory = '{localappdata}\\Programs\\SetupCoach'",build)
        self.assertIn('AppId={{70FC2A93-EE75-46ED-8C75-220000000001}',iss)
        self.assertIn('AppId={{F7B32957-7D3D-41E5-9D90-220000000022}',iss)
        self.assertIn('AppId={{C7391640-1DB0-4D85-A7EA-5C25C6430FA4}',iss)

    def test_main_installer_uses_somon_shortcuts_and_portal_icon(self):
        iss = (ROOT / 'packaging/SetupCoach.iss').read_text(encoding='utf-8')
        build = (ROOT / 'packaging/build.ps1').read_text(encoding='utf-8')
        self.assertIn('#define StartMenuGroup "SOMON"', iss)
        self.assertIn("$startMenuGroup = 'SOMON'", build)
        self.assertIn(r'Source: "{#StageDir}\web\icon.ico"; DestDir: "{app}\desktop"; DestName: "SOMON.ico"', iss)
        icons = iss.split('[Icons]', 1)[1].split('[Run]', 1)[0]
        self.assertEqual(icons.count(r'IconFilename: "{app}\desktop\SOMON.ico"'), 2)
        self.assertEqual(icons.count('AppUserModelID: "SetupPro.SetupCoach"'), 2)
        self.assertIn("WizardIsTaskSelected('desktopicon')", iss)
        self.assertIn('ShortcutTargets(OldPath, Launcher) and ShortcutTargets(NewPath, Launcher)', iss)

    def test_privacy_explanation_is_visible_in_setup_and_settings(self):
        iss=(ROOT/'packaging/SetupCoach.iss').read_text(encoding='utf-8')
        html=(ROOT/'web/index.html').read_text(encoding='utf-8')
        for phrase in ('Permissões e privacidade','não tem suporte oficial','não exige cadastro'):
            self.assertIn(phrase.lower(),html.lower())
        self.assertIn('não tem suporte oficial',iss.lower())

    def test_personal_release_channels_use_distinct_persistent_profiles(self):
        source=(ROOT/'desktop/CoachWindow.cs').read_text(encoding='utf-8')
        self.assertIn('CANAL: RC1 PESSOAL',source)
        self.assertIn('Environment.SpecialFolder.LocalApplicationData',source)
        self.assertIn('"SetupCoach-RC1"',source)
        self.assertIn('"SetupCoach-0.22.0"',source)
        self.assertIn('arguments += " --data-dir',source)
        script=(ROOT/'packaging/build.ps1').read_text(encoding='utf-8')
        self.assertIn('CANAL: ESTAVEL PESSOAL',script)
        self.assertIn('CANDIDATA-Pessoal-Windows-x64-Setup.exe',script)


if __name__=='__main__': unittest.main()
