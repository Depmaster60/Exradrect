"""Check staged C++ with the existing compiler/headers without writing into checkout."""
import argparse
import ctypes
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
try:
    from .native_persona_patch import STAGED,TARGETS,install
except ImportError:
    from native_persona_patch import STAGED,TARGETS,install

NINJA={
    TARGETS[0]:'obj/third_party/blink/common/common.ninja',
    TARGETS[1]:'obj/third_party/blink/renderer/modules/webgl/webgl.ninja',
    TARGETS[2]:'obj/third_party/blink/renderer/modules/webgpu/webgpu.ninja',
    TARGETS[3]:'obj/content/browser/browser.ninja',
    TARGETS[4]:'obj/third_party/blink/renderer/modules/speech/speech.ninja',
    TARGETS[5]:'obj/third_party/blink/renderer/modules/webaudio/webaudio.ninja',
    TARGETS[6]:'obj/third_party/blink/renderer/platform/platform.ninja',
    TARGETS[7]:'obj/third_party/blink/renderer/modules/font_access/font_access.ninja',
    TARGETS[8]:'obj/third_party/blink/renderer/core/core.ninja',
    TARGETS[9]:'obj/components/embedder_support/user_agent.ninja',
    TARGETS[10]:'obj/third_party/blink/renderer/platform/platform.ninja',
    TARGETS[11]:'obj/third_party/blink/renderer/platform/platform.ninja',
    TARGETS[12]:'obj/third_party/blink/renderer/modules/canvas/canvas.ninja',
    TARGETS[13]:'obj/third_party/blink/renderer/core/core.ninja',
    TARGETS[14]:'obj/services/network/network_service.ninja',
    TARGETS[15]:'obj/services/network/network_service.ninja',
    TARGETS[16]:'obj/content/browser/browser.ninja',
    TARGETS[17]:'obj/third_party/blink/renderer/modules/peerconnection/peerconnection.ninja',
    TARGETS[18]:'obj/third_party/blink/renderer/modules/peerconnection/peerconnection.ninja',
}

for rtc_relative in TARGETS[19:]:
    NINJA[rtc_relative]="obj/third_party/blink/renderer/modules/peerconnection/peerconnection.ninja"


def split_windows(text):
    count=ctypes.c_int();shell=ctypes.WinDLL('shell32',use_last_error=True)
    shell.CommandLineToArgvW.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_int)];shell.CommandLineToArgvW.restype=ctypes.POINTER(ctypes.c_wchar_p)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.LocalFree.argtypes=[ctypes.c_void_p]
    argv=shell.CommandLineToArgvW('compiler '+text,ctypes.byref(count))
    if not argv:raise OSError('Cannot parse compiler flags')
    try:return [argv[index] for index in range(1,count.value)]
    finally:kernel.LocalFree(argv)


def write_overlay(root,path,overrides=None):
    overrides=overrides or {}
    roots=[{'type':'file','name':(root/relative).as_posix(),
            'external-contents':Path(overrides.get(relative,STAGED/'files'/relative)).as_posix()} for relative in TARGETS]
    path.write_text(json.dumps({'version':0,'case-sensitive':False,'use-external-names':False,'roots':roots},indent=2),encoding='utf-8')


def flags(out,relative,overlay=None):
    source=(out/NINJA[relative]).read_text()
    values=dict(re.findall(r'^(\w+) = (.*)$',source,re.M))
    rule=(out/'toolchain.ninja').read_text().split('rule cxx\n',1)[1].split('\n',2)[1]
    system=' '.join(re.findall(r'"-imsvc[^\n"]+"',rule))
    text=' '.join([system,*[values.get(name,'') for name in ('defines','include_dirs','cflags','cflags_cc','module_deps')]])
    text=text.replace('$:',':').replace('$ ',' ').replace('$$','$')
    if '$' in text:raise ValueError('Unsupported Ninja expansion')
    arguments=split_windows(text)
    # VFS preserves the original Chromium path for path-sensitive compiler
    # plugins, while reading only staged contents and writing no checkout files.
    if overlay:arguments=['-vfsoverlay',str(overlay),*arguments]
    else:arguments=['/I'+str(STAGED/'files'),*arguments]
    arguments=[arg for arg in arguments if not arg.startswith(('-fcrash-diagnostics-dir=','/Fd','/Fo')) and arg not in ('/FS','/Zi','/Z7')]
    return [*arguments,'-fmodule-name='+values.get('cc_module_name','').replace('$:',':')+'_Private',
            '/Zs','/TP','/nologo','-fno-crash-diagnostics',
            str(Path('../..')/relative).replace('\\','/') if overlay else str(STAGED/'files'/relative)]


def compiler_path_self_test(root,out,compiler):
    relative='third_party/blink/renderer/platform/graphics/image_data_buffer.cc'
    probes={
        'safe':'#include "base/containers/span.h"\nvoid ExradrectSpanProbe(base::span<unsigned char> bytes) { if (bytes.size() >= size_t{4}) { auto pixel = bytes.first(size_t{4}); (void)pixel; } }\n',
        'unsafe':'#include "base/containers/span.h"\nvoid ExradrectSpanProbe(unsigned char* bytes) { auto pixel = base::span<unsigned char>(bytes, size_t{4}); (void)pixel; }\n',
    }
    results={}
    with tempfile.TemporaryDirectory(prefix='compiler-self-test-',dir=STAGED) as temp:
        source=Path(temp)/'probe.cc';overlay=Path(temp)/'overlay.json'
        for name,code in probes.items():
            source.write_text(code,encoding='utf-8');write_overlay(root,overlay,{relative:source})
            command=[str(compiler),*flags(out,relative,overlay)]
            result=subprocess.run(command,cwd=out,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=60)
            diagnostics=result.stdout+result.stderr
            passed=result.returncode==0 if name=='safe' else result.returncode!=0 and 'unsafe buffer manipulation' in diagnostics
            results[name]={'exit_code':result.returncode,'expected_result_observed':passed,'diagnostics':diagnostics[-8000:]}
    path=STAGED.parent.parent/'outputs/native-compiler-self-test.json';path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(results,indent=2),encoding='utf-8')
    if not all(row['expected_result_observed'] for row in results.values()):raise ValueError('Compiler path self-test failed; refusing a misleading syntax PASS. Read '+str(path))
    print('PASS: compiler controls (safe span accepted, unsafe raw-pointer span rejected)',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--src',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src')
    parser.add_argument('--only',choices=TARGETS);parser.add_argument('--dry-run',action='store_true')
    parser.add_argument('--self-test-only',action='store_true')
    args=parser.parse_args();root=args.src.resolve();out=root/'out'/'Exradrect'
    install(root,False);compiler=root/'third_party'/'llvm-build'/'Release+Asserts'/'bin'/'clang-cl.exe'
    overlay=STAGED/'vfs-overlay.json';write_overlay(root,overlay)
    if not args.dry_run:compiler_path_self_test(root,out,compiler)
    if args.self_test_only:return
    checks=[]
    for relative in ([args.only] if args.only else TARGETS):
        command=[str(compiler),*flags(out,relative,overlay)]
        dry=subprocess.run([*command,'-###'],cwd=out,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
        output=dry.stdout+dry.stderr
        if dry.returncode or '"-fsyntax-only"' not in output or '"-o"' in output or '"-dependency-file"' in output:
            raise ValueError('Compiler dry run did not confirm output-free syntax check: '+output[-3000:])
        if args.dry_run:print('DRY RUN: syntax only, no output file:',relative,flush=True);continue
        started=time.time();result=subprocess.run(command,cwd=out,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=240)
        diagnostics=result.stdout+result.stderr
        invalid_paths='[unsafe-buffers]' in diagnostics and 'bad test against path' in diagnostics
        row={'source':relative,'exit_code':result.returncode or (1 if invalid_paths else 0),'seconds':round(time.time()-started,2),
             'logical_source_paths_verified':not invalid_paths,'diagnostics':diagnostics[-16000:]}
        checks.append(row);print(('PASS' if row['exit_code']==0 else 'FAIL')+': '+relative+' ('+str(row['seconds'])+'s)',flush=True)
        if row['exit_code']:print(row['diagnostics'],flush=True)
    if checks:
        path=STAGED.parent.parent/'outputs'/'native-syntax-latest.json';path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({'scope':'C++ syntax/semantic checks with original relative source paths via read-only VFS; no link/runtime verification','checks':checks},indent=2),encoding='utf-8')
        if any(row['exit_code'] for row in checks):raise SystemExit(1)


if __name__=='__main__':main()
