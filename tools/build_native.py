"""Build and test native macOS/Linux packages on their respective OS runners."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
WORK=ROOT/'.build/native';OUT=ROOT/'dist/native'
NAME='The Ascension Advanced Chess'

def run(*args,env=None):
    subprocess.run([str(a) for a in args],cwd=ROOT,check=True,env=env,timeout=600)

def digest(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def build():
    assert sys.platform in ('darwin','linux'),'Build on the target OS'
    WORK.mkdir(parents=True,exist_ok=True);OUT.mkdir(parents=True,exist_ok=True)
    source=WORK/'source';source.mkdir(exist_ok=True)
    shutil.copy2(ROOT/'advanced_chess.pyw',source/'native_game.py')
    for name in ('native_entry.py','native_smoke.py'):
        shutil.copy2(ROOT/'tools'/name,source/name)
    ui=(ROOT/'verification/verify_upgrade.py').read_text(encoding='utf-8').replace('import frozen_app as frozen','import native_test_context as frozen').replace('from frozen_app import','from native_test_context import')
    (source/'native_ui_checks.py').write_text(ui,encoding='utf-8')
    args=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--noupx','--name',NAME,
          '--distpath',WORK/'dist','--workpath',WORK/'work','--specpath',WORK,
          '--paths',ROOT,'--paths',source,'--hidden-import','native_ui_checks',
          '--add-data',str(ROOT/'data')+os.pathsep+'data',source/'native_entry.py']
    if sys.platform=='darwin':
        from tools.make_app_icon import generate_macos
        mac_icon=generate_macos(WORK/'Ivory King.icns')
        args[3:3]=['--windowed','--icon',mac_icon,'--osx-bundle-identifier','biz.theascension.advancedchess']
        spec_args=[];skip=False
        for argument in args[3:]:
            if skip:skip=False;continue
            if argument in ('--distpath','--workpath'):skip=True;continue
            if argument in ('--noconfirm','--clean'):continue
            spec_args.append(argument)
        run(sys.executable,'-m','PyInstaller.utils.cliutils.makespec',*spec_args)
        spec=WORK/(NAME+'.spec')
        text=spec.read_text(encoding='utf-8')
        needle="bundle_identifier='biz.theascension.advancedchess',"
        assert needle in text
        text=text.replace(needle,needle+"\n    version='1.1.2',\n    info_plist={'CFBundleVersion':'1.1.2','NSHumanReadableCopyright':'© 2026 The Ascension'},")
        spec.write_text(text,encoding='utf-8')
        run(sys.executable,'-m','PyInstaller','--noconfirm','--clean','--distpath',WORK/'dist','--workpath',WORK/'work',spec)
    else:
        run(*args)
    # A genuine compiled external UCI fixture checks executable permissions/cwd.
    run(sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onefile','--name','Resource UCI Fixture',
        '--distpath',WORK/'fixture-dist','--workpath',WORK/'fixture-work','--specpath',WORK,ROOT/'tests/fixtures/resource_uci_engine.py')
    fixture=WORK/'Resource Engine with spaces Ω';fixture.mkdir(exist_ok=True)
    engine=fixture/'Resource UCI Fixture';shutil.copy2(WORK/'fixture-dist/Resource UCI Fixture',engine)
    engine.chmod(0o755);(fixture/'engine.cfg').write_text('resource-folder-ok',encoding='utf-8')
    bundle=WORK/'dist'/(NAME+'.app' if sys.platform=='darwin' else NAME)
    executable=bundle/('Contents/MacOS/'+NAME if sys.platform=='darwin' else NAME)
    if sys.platform=='darwin':
        import plistlib
        metadata=plistlib.loads((bundle/'Contents/Info.plist').read_bytes())
        assert metadata['CFBundleShortVersionString']==metadata['CFBundleVersion']=='1.1.2'
        assert metadata['NSHumanReadableCopyright']=='© 2026 The Ascension'
        icon_name=metadata['CFBundleIconFile']
        bundled_icon=bundle/'Contents/Resources'/icon_name
        assert bundled_icon.is_file() and digest(bundled_icon)==digest(mac_icon)
        run('codesign','--verify','--deep','--strict',bundle)
    reportdir=WORK/'checks'
    env=dict(os.environ,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy',PYGAME_HIDE_SUPPORT_PROMPT='1')
    run(executable,'--native-report',reportdir,'--engine-fixture',engine,env=env)
    run(executable,'--native-report',reportdir,'--restart-check',env=env)
    window_env=dict(env,SDL_VIDEODRIVER='cocoa' if sys.platform=='darwin' else 'x11')
    window_command=[executable,'--native-report',reportdir,'--native-window-check']
    if sys.platform=='linux':
        if not shutil.which('xvfb-run'):
            raise RuntimeError('xvfb-run is required for the Linux native-window check')
        window_command=['xvfb-run','-a',*window_command]
    run(*window_command,env=window_env)
    report=json.loads((reportdir/'report.json').read_text(encoding='utf-8'))
    assert report['status']=='passed'
    assert json.loads((reportdir/'restart.json').read_text(encoding='utf-8'))['status']=='passed'
    arch=platform.machine().lower().replace('x86_64','x64').replace('aarch64','arm64')
    label=('macos-'+arch+'-unsigned-preview') if sys.platform=='darwin' else 'linux-'+arch
    prefix='the-ascension-advanced-chess-v1.1.2-'+label
    package=WORK/prefix;package.mkdir(exist_ok=True)
    shutil.copytree(bundle,package/bundle.name if sys.platform=='darwin' else package,symlinks=True,dirs_exist_ok=True)
    for name in ('LICENSE','COPYRIGHT.txt','THIRD_PARTY_NOTICES.md','ENGINE_GUIDE.md','DISTRIBUTING.md','BUILDING.md','NATIVE_BUILDING.md'):
        shutil.copy2(ROOT/name,package/name)
    if sys.platform=='darwin':
        shutil.copy2(ROOT/'MACOS_ICON_BUILDING.md',package/'MACOS_ICON_BUILDING.md')
    shutil.copytree(ROOT/'LICENSES',package/'LICENSES',dirs_exist_ok=True)
    system_packages={}
    if sys.platform=='linux':
        for library in (bundle/'_internal').glob('*.so*'):
            if not library.is_file():continue
            candidates=list(Path('/usr/lib/x86_64-linux-gnu').glob(library.name))+list(Path('/lib/x86_64-linux-gnu').glob(library.name))
            for original in candidates:
                if digest(original)!=digest(library):continue
                query=subprocess.run(['dpkg-query','-S',str(original)],capture_output=True,text=True)
                if query.returncode:continue
                owner=query.stdout.split(': ',1)[0]
                fields=subprocess.check_output(['dpkg-query','-W','-f=${source:Package}\t${source:Version}\t${Version}',owner],text=True).split('\t')
                system_packages[owner]={'source_package':fields[0],'source_version':fields[1],'binary_version':fields[2]}
                notice=Path('/usr/share/doc')/owner.split(':')[0]/'copyright'
                if notice.is_file():
                    dest=package/'LICENSES/system-packages'/owner/'copyright';dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(notice,dest)
                break
    (package/'engines').mkdir(exist_ok=True)
    shutil.copy2(ROOT/'engines/README.txt',package/'engines/README.txt')
    instructions=f'''{NAME} v1.1.2 — {label}\n© 2026 The Ascension\n\n'''
    if sys.platform=='darwin':
        instructions+='Unsigned preview: no Apple Developer ID signature or notarization.\nTested on a GitHub macOS runner; physical Mac/Gatekeeper approval is not certified.\nKeep this folder together. Open the .app to play.\nSettings: ~/Library/Application Support/The Ascension Advanced Chess/settings.json\n'
    else:
        instructions+='Linux x64 portable build. Run ./"The Ascension Advanced Chess"\nBuilt/tested on Ubuntu 22.04. Other distributions/desktop combinations need verification.\nSettings: $XDG_CONFIG_HOME/the-ascension-advanced-chess/settings.json (default ~/.config).\n'
    instructions+='\nUse a trusted native UCI engine for this OS/CPU; Windows .exe files do not run here.\nNo external chess engine or personal settings are included.\n'
    if sys.platform=='darwin':
        instructions+='Complete corresponding source is supplied in TWO archives on this release:\n1. the-ascension-advanced-chess-v1.1.2-source.zip (full source/dependency base)\n2. the-ascension-advanced-chess-v1.1.2-macos-icon-source-update.zip (matching Mac source update)\nSee MACOS_ICON_BUILDING.md for exact hashes and how to reconstruct the source.\nRetain both archives when redistributing.\n'
    else:
        instructions+='Complete corresponding source: the-ascension-advanced-chess-v1.1.2-native-source.zip\n'
    instructions+='https://github.com/th3asc3n/the-ascension-advanced-chess/releases/tag/v1.1.2\nGPL-3.0-or-later; see LICENSE, LICENSES and accompanying corresponding source.\n'
    (package/'README.txt').write_text(instructions,encoding='utf-8')
    if sys.platform=='darwin':
        artifact=OUT/(prefix+'.zip')
        run('ditto','-c','-k','--sequesterRsrc','--keepParent',package,artifact)
    else:
        artifact=OUT/(prefix+'.tar.gz')
        with tarfile.open(artifact,'w:gz') as archive:archive.add(package,arcname=package.name)
    import pygame,ssl,sqlite3
    libraries=[{'path':p.relative_to(bundle).as_posix(),'sha256':digest(p)} for p in bundle.rglob('*') if p.is_file() and ('.so' in p.name or p.suffix=='.dylib')]
    inventory={'status':'passed','platform':sys.platform,'architecture':arch,'application':NAME+' v1.1.2',
               'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
               'artifact':artifact.name,'sha256':digest(artifact),'bytes':artifact.stat().st_size,
               'python':sys.version,'openssl':ssl.OPENSSL_VERSION,'sqlite':sqlite3.sqlite_version,
               'pygame':pygame.version.ver,'sdl':pygame.get_sdl_version(),'sdl_image':pygame.image.get_sdl_image_version(),
               'sdl_ttf':pygame.font.get_sdl_ttf_version(),'sdl_mixer':pygame.mixer.get_sdl_mixer_version(),
               'packages':{n:importlib.metadata.version(n) for n in ('pygame-ce','chess','pyinstaller')},
               'runtime_libraries':libraries,'system_packages':system_packages,'native_checks':report['checks'],
               'native_window_check':json.loads((reportdir/'native-window.json').read_text(encoding='utf-8')),
               'personal_settings_or_engines_bundled':False}
    if sys.platform=='darwin':
        inventory['bundle_icon']={'name':icon_name,'sha256':digest(bundled_icon),'approved_artwork':'B - Ivory King',
                                  'iconutil_roundtrip':'passed','ad_hoc_signature_verified':True}
    (OUT/(prefix+'.json')).write_text(json.dumps(inventory,indent=2),encoding='utf-8')
    shutil.copytree(reportdir,OUT/(prefix+'-checks'),dirs_exist_ok=True,ignore=shutil.ignore_patterns('settings.json'))
    print(json.dumps({k:v for k,v in inventory.items() if k not in ('runtime_libraries','native_checks')},indent=2),flush=True)

if __name__=='__main__':build()
