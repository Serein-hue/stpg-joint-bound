"""Portable build/run entry for the current shared pair/strong/joint solver on Linux."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def build(a):
    source=ROOT/'code/current';out=a.output.resolve();out.parent.mkdir(parents=True,exist_ok=True)
    info=json.loads(subprocess.check_output([str(a.python),'-c',
        'import sysconfig,json;print(json.dumps({k:sysconfig.get_config_var(k) for k in ("INCLUDEPY","LIBDIR","LDLIBRARY")}))'],text=True))
    library=info['LDLIBRARY'];match=re.match(r'lib(python[^.]+\.\d+)',library)
    if not match:raise RuntimeError('Cannot derive Python shared-library link name: '+library)
    upstream=a.upstream.resolve();boost=a.boost.resolve()
    # Reuse the archived verifier for the exact required upstream file contents.
    sys.path.insert(0,str(ROOT/'code/reproduction-v1'));import replay
    replay.verify_upstream(upstream,boost)
    files=[source/n for n in ('search_runner.cpp','Astar_search.cpp','heuristic_observed.cpp')]
    files += [upstream/'src'/n for n in replay.AUTHOR_FILES]
    command=[a.compiler,'-O2','-std=c++17','-I'+str(source),'-I'+str(upstream/'inc'),'-I'+str(boost),
             '-I'+info['INCLUDEPY']]+list(map(str,files))+['-o',str(out),'-L'+info['LIBDIR'],
             '-Wl,-rpath,'+info['LIBDIR'],'-Wl,--export-dynamic','-l'+match.group(1),'-ldl','-lm','-lpthread','-lutil']
    subprocess.run(command,check=True)
    out.with_suffix('.build.json').write_text(json.dumps(dict(command=command,python=str(a.python)),indent=2),encoding='utf-8')

def run(a):
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    for key in ('INDEXED_PAIR_ONLY','STRONG_PAIR','ROOT_PROFILE_PATH','TRACE_INDEXED_BOUNDS','HYBRID_CAPTURE'):
        env.pop(key,None)
    settings=json.loads((ROOT/'code/reproduction-v1/protocol.json').read_text())['batches']['bound']
    env.update(settings['common_env']);env.update(settings['modes']['joint'])
    env['STRONG_PAIR_MODULE']=str(ROOT/'code/current')
    if a.mode=='pair':env['INDEXED_PAIR_ONLY']='1'
    if a.mode=='strong':
        if not a.python_home or not a.site:raise ValueError('Strong mode requires --python-home and --site for matching SciPy environment')
        env.update(STRONG_PAIR='1',PYTHONHOME=str(a.python_home.resolve()),STRONG_PAIR_SITE=str(a.site.resolve()))
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
    cmd=['taskset','-c',str(a.cpu),str(a.binary.resolve()),str(a.path.resolve()),str(a.snapshot.resolve()),str(a.seconds)]
    import resource
    def limits():resource.setrlimit(resource.RLIMIT_AS,(8*2**30,8*2**30))
    with (out/'stdout.txt').open('wb') as stdout,(out/'stderr.txt').open('wb') as stderr:
        p=subprocess.Popen(cmd,cwd=out,env=env,stdout=stdout,stderr=stderr,preexec_fn=limits)
        try:code=p.wait(timeout=a.seconds)
        except subprocess.TimeoutExpired:p.kill();p.wait();code=124
    print(json.dumps(dict(exit=code,output=str(out))),flush=True)
    sys.exit(code)

def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='action',required=True)
    p=sub.add_parser('build');p.add_argument('--upstream',type=Path,required=True);p.add_argument('--boost',type=Path,required=True)
    p.add_argument('--python',type=Path,default=Path(sys.executable));p.add_argument('--compiler',default='g++');p.add_argument('--output',type=Path,required=True)
    p=sub.add_parser('run');p.add_argument('--binary',type=Path,required=True);p.add_argument('--path',type=Path,required=True)
    p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--mode',choices=['pair','strong','joint'],required=True);p.add_argument('--cpu',type=int,default=0)
    p.add_argument('--seconds',type=int,default=16);p.add_argument('--python-home',type=Path);p.add_argument('--site',type=Path)
    a=parser.parse_args();globals()[a.action](a)

if __name__=='__main__':main()
