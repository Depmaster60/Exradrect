"""Prepare/check native memory and GPU-info patches for this Chromium checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
try:
    from . import webrtc_modes_patch as rtc_modes
except ImportError:
    import webrtc_modes_patch as rtc_modes
try:
    from .privacy_surface_patch import TARGETS as PRIVACY_TARGETS,SWITCHES as PRIVACY_SWITCHES,patch as patch_privacy
    from .identity_surface_patch import TARGETS as IDENTITY_TARGETS,SWITCHES as IDENTITY_SWITCHES,patch as patch_identity
    from .canvas_surface_patch import TARGETS as CANVAS_TARGETS,SWITCHES as CANVAS_SWITCHES,patch as patch_canvas
    from .webrtc_surface_patch import TARGETS as WEBRTC_TARGETS,SWITCHES as WEBRTC_SWITCHES,patch as patch_webrtc
except ImportError:
    from privacy_surface_patch import TARGETS as PRIVACY_TARGETS,SWITCHES as PRIVACY_SWITCHES,patch as patch_privacy
    from identity_surface_patch import TARGETS as IDENTITY_TARGETS,SWITCHES as IDENTITY_SWITCHES,patch as patch_identity
    from canvas_surface_patch import TARGETS as CANVAS_TARGETS,SWITCHES as CANVAS_SWITCHES,patch as patch_canvas
    from webrtc_surface_patch import TARGETS as WEBRTC_TARGETS,SWITCHES as WEBRTC_SWITCHES,patch as patch_webrtc

PROJECT=Path(__file__).resolve().parents[1]
STAGED=PROJECT/'tools'/'native-patches'
MARKER='// Exradrect native persona v1'
SWITCHES=('exradrect-device-memory','exradrect-webgl-vendor','exradrect-webgl-renderer',
          'exradrect-webgpu-vendor','exradrect-webgpu-architecture','exradrect-webgpu-description',*PRIVACY_SWITCHES,*IDENTITY_SWITCHES,*CANVAS_SWITCHES,*WEBRTC_SWITCHES,*rtc_modes.SWITCHES)
MEMORY='third_party/blink/common/device_memory/approximated_device_memory.cc'
WEBGL='third_party/blink/renderer/modules/webgl/webgl_rendering_context_base.cc'
WEBGPU='third_party/blink/renderer/modules/webgpu/gpu_adapter_info.cc'
PROPAGATE='content/browser/renderer_host/render_process_host_impl.cc'
TARGETS=(MEMORY,WEBGL,WEBGPU,PROPAGATE,*PRIVACY_TARGETS,*IDENTITY_TARGETS,*CANVAS_TARGETS,*WEBRTC_TARGETS,*rtc_modes.TARGETS)


def digest(data):return hashlib.sha256(data).hexdigest()


def replace_once(source,before,after):
    if source.count(before)!=1:raise ValueError('Chromium source anchor changed; refusing to patch.')
    return source.replace(before,after,1)


def patch_source(relative,source):
    if relative in CANVAS_TARGETS:return patch_canvas(relative,source,replace_once)
    if relative in WEBRTC_TARGETS:
        source=patch_webrtc(relative,source,replace_once)
        return rtc_modes.patch(relative,source,replace_once) if relative in (rtc_modes.RTC,rtc_modes.FACTORY) else source
    if relative in rtc_modes.TARGETS:return rtc_modes.patch(relative,source,replace_once)
    if relative in IDENTITY_TARGETS:return patch_identity(relative,source,replace_once)
    if relative in PRIVACY_TARGETS:return patch_privacy(relative,source,replace_once)
    if MARKER in source:return source
    if relative==MEMORY:
        source=replace_once(source,'#include "base/byte_size.h"',
            '#include "base/byte_size.h"\n#include "base/command_line.h"\n#include "base/strings/string_number_conversions.h"')
        before='float ApproximatedDeviceMemory::GetApproximatedDeviceMemory() {\n'
        after=before+'''  // Exradrect native persona v1
  if (base::CommandLine::InitializedForCurrentProcess()) {
    int requested = 0;
    if (base::StringToInt(base::CommandLine::ForCurrentProcess()->GetSwitchValueASCII(
            "exradrect-device-memory"), &requested) &&
        (requested == 2 || requested == 4 || requested == 8 ||
         requested == 16 || requested == 32)) {
      return static_cast<float>(requested);
    }
  }
'''
        return replace_once(source,before,after)
    if relative==WEBGL:
        source=replace_once(source,'#include "base/metrics/histogram_macros.h"',
            '#include "base/command_line.h"\n#include "base/metrics/histogram_macros.h"')
        for constant,flag in [('GL_RENDERER','exradrect-webgl-renderer'),('GL_VENDOR','exradrect-webgl-vendor')]:
            before='''        return WebGLAny(script_state,
                        String(ContextGL()->GetString('''+constant+''')));'''
            after='''        // Exradrect native persona v1
        const auto requested = base::CommandLine::ForCurrentProcess()
                                   ->GetSwitchValueASCII("'''+flag+'''");
        if (!requested.empty() && requested.size() <= 512) {
          return WebGLAny(script_state, String::FromUtf8(requested));
        }
'''+before
            source=replace_once(source,before,after)
        return source
    if relative==WEBGPU:
        source=replace_once(source,'#include "third_party/blink/renderer/modules/webgpu/gpu_memory_heap_info.h"',
            '#include "base/command_line.h"\n#include "third_party/blink/renderer/modules/webgpu/gpu_memory_heap_info.h"')
        return replace_once(source,'      power_preference_(power_preference) {}','''      power_preference_(power_preference) {
  // Exradrect native persona v1
  const auto* command_line = base::CommandLine::ForCurrentProcess();
  if (!command_line->HasSwitch("exradrect-webgpu-vendor")) {
    return;
  }
  const auto override_string = [command_line](const char* name, String& field) {
    if (!command_line->HasSwitch(name)) {
      return;
    }
    const auto requested = command_line->GetSwitchValueASCII(name);
    if (requested.size() <= 512) {
      field = String::FromUtf8(requested);
    }
  };
  override_string("exradrect-webgpu-vendor", vendor_);
  override_string("exradrect-webgpu-architecture", architecture_);
  override_string("exradrect-webgpu-description", description_);
  device_ = String();
  driver_ = String();
}''')
    if relative==PROPAGATE:
        before='''    const base::CommandLine& browser_cmd,
    base::CommandLine* renderer_cmd) {
  // Propagate the following switches'''
        after='''    const base::CommandLine& browser_cmd,
    base::CommandLine* renderer_cmd) {
  // Exradrect native persona v1
  static const char* const kExradrectPersonaSwitches[] = {
'''+''.join('      "'+flag+'",\n' for flag in SWITCHES)+'''  };
  renderer_cmd->CopySwitchesFrom(browser_cmd, kExradrectPersonaSwitches);
  // Propagate the following switches'''
        return replace_once(source,before,after)
    raise ValueError('Unexpected target file.')


def atomic_write(path,data):
    fd,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)


def prepare(root):
    old={}
    manifest_path=STAGED/'manifest.json'
    if manifest_path.exists():
        previous=json.loads(manifest_path.read_text())
        if previous.get('format')!=1 or previous.get('marker')!=MARKER:raise ValueError('Invalid previous manifest')
        old={row['path']:row for row in previous['files']}
    rows=[]
    for relative in TARGETS:
        target=root/relative;before=target.read_bytes()
        accepted=[]
        source=before.decode('utf-8').replace('\r\n','\n')
        if MARKER in source:
            row=old.get(relative,{})
            if digest(before) not in [row.get('after_sha256'),*row.get('accepted_before_sha256',[])]:raise ValueError('Unknown local native patch: '+relative)
            accepted=[digest(before)]
            before=target.with_name(target.name+'.exradrect-native-original').read_bytes()
            if digest(before)!=row.get('before_sha256'):raise ValueError('Original backup checksum differs: '+relative)
            source=before.decode('utf-8').replace('\r\n','\n')
        after=patch_source(relative,source).encode('utf-8')
        staged=STAGED/'files'/relative;staged.parent.mkdir(parents=True,exist_ok=True)
        atomic_write(staged,after)
        rows.append({'path':relative,'before_sha256':digest(before),'after_sha256':digest(after),
                     'accepted_before_sha256':accepted})
    manifest={'format':1,'marker':MARKER,'chromium_version':(root/'chrome'/'VERSION').read_text(),'files':rows}
    STAGED.mkdir(parents=True,exist_ok=True);atomic_write(STAGED/'manifest.json',json.dumps(manifest,indent=2).encode())
    print('Prepared native patches in project. Checkout not modified.')


def install(root,apply=False):
    manifest=json.loads((STAGED/'manifest.json').read_text())
    if manifest.get('format')!=1 or manifest.get('marker')!=MARKER:raise ValueError('Invalid staged manifest.')
    paths=[row['path'] for row in manifest['files']]
    if len(paths)!=len(TARGETS) or set(paths)!=set(TARGETS):raise ValueError('Staged manifest must contain each expected target exactly once.')
    if (root/'chrome'/'VERSION').read_text()!=manifest['chromium_version']:raise ValueError('Chromium version differs from staged patch.')
    targets=[]
    for row in manifest['files']:
        relative=row['path']
        if relative not in TARGETS:raise ValueError('Unexpected patch target.')
        target=root/relative
        if target.resolve().is_relative_to(root) is False:raise ValueError('Patch escaped checkout.')
        current=target.read_bytes();candidate=(STAGED/'files'/relative).read_bytes()
        if digest(candidate)!=row['after_sha256']:raise ValueError('Staged source checksum differs.')
        if digest(current)==row['after_sha256']:continue
        if digest(current) not in [row['before_sha256'],*row.get('accepted_before_sha256',[])]:raise ValueError('Local Chromium changes conflict with patch: '+relative)
        backup=target.with_name(target.name+'.exradrect-native-original')
        if backup.exists():
            if digest(backup.read_bytes())!=row['before_sha256']:raise ValueError('Conflicting original backup: '+relative)
        elif digest(current)!=row['before_sha256']:raise ValueError('Missing original backup: '+relative)
        targets.append((target,backup,current,candidate))
    print('Validated staged source and checkout:',len(targets),'files to change')
    if not apply:
        print('Read-only check. --apply installs sources; rebuilding and runtime verification are still required.');return
    written=[]
    try:
        for target,backup,current,candidate in targets:
            if not backup.exists():
                with backup.open('xb') as stream:stream.write(current)
            atomic_write(target,candidate);written.append((target,current))
    except Exception:
        for target,current in reversed(written):atomic_write(target,current)
        raise
    print('Native source patch installed. Original files backed up. Rebuild chrome; no capability registered yet.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--src',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src')
    parser.add_argument('--prepare',action='store_true');parser.add_argument('--apply',action='store_true')
    args=parser.parse_args();root=args.src.resolve()
    if args.prepare and args.apply:raise ValueError('Prepare and apply are separate operations.')
    if args.prepare:prepare(root)
    else:install(root,args.apply)


if __name__=='__main__':main()
