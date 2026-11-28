"""Portable dependency paths for both Chromium and V8 protocol generators."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src'


def apply(root=ROOT):
    for folder in ('v8/third_party/inspector_protocol','third_party/inspector_protocol'):
        for name in ('code_generator.py','concatenate_protocols.py'):
            path=root/folder/name;source=path.read_text(encoding='utf-8')
            marker='# Exradrect: relative forward-slash Make paths preserve spaces.'
            if marker in source:continue
            if '" ".join(sorted(source_set))' in source:
                before='" ".join(sorted(source_set))'
                after=r'''" ".join(sorted(os.path.relpath(p).replace('\\', '/').replace(' ', '\\ ') for p in source_set))'''
            elif '" ".join(deps)' in source:
                before='" ".join(deps)'
                after=r'''" ".join(p.replace('\\', '/').replace(' ', '\\ ') for p in deps)'''
            else:raise ValueError('Inspector depfile anchor changed: '+str(path))
            if source.count(before)!=1:raise ValueError('Ambiguous inspector depfile writer')
            backup=path.with_name(path.name+'.exradrect-spaces-original')
            if not backup.exists():backup.write_bytes(path.read_bytes())
            source=source.replace('  if deps_filename:', '  '+marker+'\n  if deps_filename:',1).replace(before,after,1)
            path.write_text(source,encoding='utf-8')
    print('Chromium and V8 inspector depfile paths fixed.')


if __name__=='__main__':apply()
