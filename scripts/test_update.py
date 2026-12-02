#!/usr/bin/env python3
"""Exercise real Git pulls and DEB metadata; replace sudo/APT without installing."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class UpdateTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory(prefix='korey update test ')
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.remote=self.root/'official.git'
        self.author=self.root/'author'
        self.checkout=self.root/'ROS SDK'
        self.bin=self.root/'bin'; self.bin.mkdir()
        self.log=self.root/'apt.log'
        self.installed=self.root/'installed-version'
        self.arch=subprocess.check_output(['dpkg','--print-architecture'],text=True).strip()
        self.env=os.environ.copy()
        self.env.update(PATH=str(self.bin)+os.pathsep+self.env['PATH'],
                        UPDATE_TEST_LOG=str(self.log),UPDATE_TEST_INSTALLED=str(self.installed),
                        GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,GIT_TERMINAL_PROMPT='0')
        self.git('init','--bare',str(self.remote),cwd=self.root)
        self.author.mkdir()
        self.git('init',cwd=self.author)
        self.git('checkout','-b','main',cwd=self.author)
        self.git('config','user.name','Update Test',cwd=self.author)
        self.git('config','user.email','update-test@example.invalid',cwd=self.author)
        shutil.copyfile(Path(__file__).resolve().parents[1]/'update',self.author/'update')
        self.add_release('1.1.0')
        self.publish('initial')
        self.git('symbolic-ref','HEAD','refs/heads/main',cwd=self.remote)
        self.git('clone',str(self.remote),str(self.checkout),cwd=self.root)
        self.git('config','remote.origin.url','https://github.com/koreyname/CSV_SDK.git',cwd=self.checkout)
        self.git('config','url.'+str(self.remote)+'.insteadOf','https://github.com/koreyname/CSV_SDK.git',cwd=self.checkout)
        self.git('config','user.name','Update Test',cwd=self.checkout)
        self.git('config','user.email','update-test@example.invalid',cwd=self.checkout)
        self.wrapper('sudo', '''#!/bin/bash
if [[ ${1:-} == -v ]]; then exit 0; fi
exec "$@"
''')
        self.wrapper('apt-get', '''#!/bin/bash
printf '%s\\n' "$*" >> "$UPDATE_TEST_LOG"
if [[ $1 == install ]]; then
    if [[ ${UPDATE_TEST_APT_FAIL:-0} == 1 ]]; then exit 42; fi
    /usr/bin/dpkg-deb -f "${@: -1}" Version > "$UPDATE_TEST_INSTALLED"
fi
''')
        self.wrapper('dpkg-query', '''#!/bin/bash
if [[ -s $UPDATE_TEST_INSTALLED ]]; then
    printf 'install ok installed\\t%s' "$(cat "$UPDATE_TEST_INSTALLED")"
else
    exit 1
fi
''')

    def git(self,*args,cwd):
        result=subprocess.run(['git','-c','commit.gpgsign=false',*args],cwd=cwd,env=self.env,
                              capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        return result.stdout.strip()

    def wrapper(self,name,content):
        path=self.bin/name; path.write_text(content); path.chmod(0o755)

    def add_release(self,version,package_name='korey-3dgs',checksum=True):
        stage=self.root/('stage-'+version); (stage/'DEBIAN').mkdir(parents=True)
        (stage/'DEBIAN/control').write_text(
            'Package: '+package_name+'\nVersion: '+version+'\nArchitecture: '+self.arch+
            '\nMaintainer: Test <test@example.invalid>\nDescription: updater fixture\n')
        release=self.author/'packcing'; release.mkdir(exist_ok=True)
        deb=release/('korey-3dgs_'+version+'_'+self.arch+'.deb')
        subprocess.run(['dpkg-deb','--build',str(stage),str(deb)],capture_output=True,check=True,timeout=15)
        digest=hashlib.sha256(deb.read_bytes()).hexdigest() if checksum else '0'*64
        (release/'SHA256SUMS').write_text(digest+'  '+deb.name+'\n')
        return deb

    def publish(self,message):
        self.git('add','.',cwd=self.author)
        self.git('commit','-m',message,cwd=self.author)
        if not (self.author/'.git/config').read_text().count('[remote "origin"]'):
            self.git('remote','add','origin',str(self.remote),cwd=self.author)
        self.git('push','origin','main',cwd=self.author)

    def run_update(self,*args):
        return subprocess.run(['bash',str(self.checkout/'update'),*args],cwd=self.root,env=self.env,
                              capture_output=True,text=True,timeout=20)

    def assert_no_install(self,result):
        self.assertNotEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertFalse(self.log.exists(),self.log.read_text() if self.log.exists() else '')

    def test_pulls_latest_and_uses_debian_version_order(self):
        self.add_release('1.9.0'); self.add_release('1.10.0'); self.publish('new release')
        self.installed.write_text('1.1.0')
        result=self.run_update()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(self.installed.read_text().strip(),'1.10.0')
        self.assertIn('--reinstall',self.log.read_text())
        self.assertIn('1.10.0_'+self.arch+'.deb',self.log.read_text())

    def test_same_version_is_reinstalled(self):
        self.installed.write_text('1.1.0')
        result=self.run_update()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('install --yes --reinstall',self.log.read_text())

    def test_check_pulls_without_calling_apt(self):
        self.add_release('1.1.1'); self.publish('new release')
        result=self.run_update('--check')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('1.1.1',result.stdout)
        self.assertFalse(self.log.exists())
        self.assertTrue((self.checkout/'packcing'/('korey-3dgs_1.1.1_'+self.arch+'.deb')).exists())

    def test_checksum_mismatch_stops_installation(self):
        self.add_release('1.1.1',checksum=False); self.publish('invalid checksum')
        result=self.run_update(); self.assert_no_install(result)
        self.assertIn('校验失败',result.stderr)

    def test_latest_package_must_have_checksum(self):
        self.add_release('1.2.0'); self.add_release('1.1.1'); self.publish('missing latest checksum')
        result=self.run_update(); self.assert_no_install(result)
        self.assertIn('校验记录',result.stderr)

    def test_wrong_package_metadata_is_rejected(self):
        self.add_release('1.1.1',package_name='other-package'); self.publish('wrong package')
        result=self.run_update(); self.assert_no_install(result)
        self.assertIn('包名或架构',result.stderr)

    def test_dirty_local_configuration_is_preserved(self):
        (self.checkout/'local-settings.yaml').write_text('keep my configuration\n')
        result=self.run_update(); self.assert_no_install(result)
        self.assertIn('未提交',result.stderr)
        self.assertEqual((self.checkout/'local-settings.yaml').read_text(),'keep my configuration\n')

    def test_unofficial_origin_is_rejected(self):
        self.git('config','remote.origin.url','https://example.invalid/other.git',cwd=self.checkout)
        result=self.run_update(); self.assert_no_install(result)
        self.assertIn('不是官方仓库',result.stderr)

    def test_newer_installed_version_is_preserved(self):
        self.installed.write_text('2.0.0')
        result=self.run_update(); self.assert_no_install(result)
        self.assertEqual(self.installed.read_text(),'2.0.0')
        self.assertIn('降级',result.stderr)

    def test_local_commits_are_not_installed_as_official_release(self):
        (self.checkout/'local.txt').write_text('local commit')
        self.git('add','local.txt',cwd=self.checkout)
        self.git('commit','-m','local only',cwd=self.checkout)
        result=self.run_update(); self.assert_no_install(result)
        self.assertIn('尚未推送',result.stderr)

    def test_failed_pull_never_calls_apt(self):
        self.git('config','url.'+str(self.remote)+'.insteadOf','unused',cwd=self.checkout)
        self.git('config','url.'+str(self.root/'missing.git')+'.insteadOf',
                 'https://github.com/koreyname/CSV_SDK.git',cwd=self.checkout)
        result=self.run_update(); self.assert_no_install(result)
        self.assertIn('Git 拉取失败',result.stderr)

    def test_script_can_update_itself_without_reading_replacement_tail(self):
        (self.author/'update').write_text('echo SHOULD_NOT_RUN\n'+'# replacement\n'*1000+'exit 99\n')
        self.add_release('1.1.1'); self.publish('update script and package')
        result=self.run_update()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertNotIn('SHOULD_NOT_RUN',result.stdout)
        self.assertEqual(self.installed.read_text().strip(),'1.1.1')

    def test_installation_error_is_returned(self):
        self.env['UPDATE_TEST_APT_FAIL']='1'
        result=self.run_update()
        self.assertEqual(result.returncode,42,result.stdout+result.stderr)
        self.assertFalse(self.installed.exists())


if __name__=='__main__': unittest.main(verbosity=2)
