"""Accept native CPU/UA metadata only after two six-context real browser audits."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exradrect.archives import atomic_write
from exradrect.native_persona import REGISTRATION,hashes,register_verified
from tools.verify_contexts import verify as audit


def verify(core,headed=False):
    before=hashes(core);cases=[]
    for platform,cpu in [('Windows 10',4),('Windows 11',8)]:
        case=audit(core,headed,candidate_core=True,platform=platform,cpu=cpu)
        cases.append(case)
        if case['status']!='pass':
            return {'format':1,'status':'mismatch','capabilities':[],'cases':cases,
                    'error':'Native identity audit failed; no identity capabilities registered'}
    after=hashes(core)
    if before!=after:raise ValueError('Core changed during acceptance')
    return {'format':1,'status':'pass','core':str(core.resolve()),'files':after,'time':time.time(),
            'capabilities':['cpu_native','identity_native'],'cases':cases,
            'scope':'Windows 10/11 CPU and UA metadata, six local contexts; HTTP hints absent in reference are unverified; no external anti-fraud/CAPTCHA acceptance'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe')
    parser.add_argument('--headed',action='store_true');parser.add_argument('--register',action='store_true')
    parser.add_argument('--report',type=Path,default=REGISTRATION.parent/'outputs'/'identity-acceptance-latest.json')
    args=parser.parse_args()
    try:report=verify(args.browser,args.headed)
    except (OSError,RuntimeError,ValueError,KeyError) as error:
        report={'format':1,'status':'blocked','capabilities':[],'error':str(error),'diagnostics':getattr(error,'diagnostics',{})}
    args.report.parent.mkdir(parents=True,exist_ok=True)
    atomic_write(args.report,json.dumps(report,ensure_ascii=False,indent=2).encode())
    if args.register and report['status']=='pass':
        # Registration stays compact; detailed observations remain in outputs.
        compact={key:value for key,value in report.items() if key!='cases'}
        compact['report']=str(args.report);register_verified(compact,'native_identity')
    print(json.dumps({key:report.get(key) for key in ('status','capabilities','error','scope')},ensure_ascii=False,indent=2))
    if report['status']!='pass':raise SystemExit(1)


if __name__=='__main__':main()
