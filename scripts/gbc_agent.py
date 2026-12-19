#!/usr/bin/env python3
"""Portable project and cross-agent workflow helper for GBC Agent DevKit."""
import argparse, datetime as dt, json, os, pathlib, shutil, subprocess, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]

def run(cmd, cwd=None, check=True):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check)

def init_project(name, destination):
    dest = pathlib.Path(destination).expanduser().resolve() / name
    if dest.exists() and any(dest.iterdir()): raise SystemExit(f"Refusing to overwrite non-empty directory: {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / 'templates/project', dest, dirs_exist_ok=True)
    for file in dest.rglob('*'):
        if file.is_file() and file.suffix.lower() in ('.md', '.txt'):
            file.write_text(file.read_text().replace('{{PROJECT_NAME}}', name))
    (dest / '.gitignore').write_text('.venv/\n__pycache__/\n*.o\n*.gb\n*.gbc\nartifacts/\nbuild/\n.DS_Store\n')
    print(dest)

def doctor(project):
    checks=[]
    for exe in ('git','make'):
        checks.append({'check':exe,'ok':shutil.which(exe) is not None,'path':shutil.which(exe)})
    gbdk=os.environ.get('GBDK_HOME')
    checks.append({'check':'GBDK_HOME','ok':bool(gbdk and pathlib.Path(gbdk).exists()),'value':gbdk})
    try:
        import pyboy; checks.append({'check':'PyBoy','ok':True,'version':getattr(pyboy,'__version__','installed')})
    except Exception as e: checks.append({'check':'PyBoy','ok':False,'detail':str(e)})
    try:
        import mcp; checks.append({'check':'MCP SDK','ok':True})
    except Exception as e: checks.append({'check':'MCP SDK','ok':False,'detail':str(e)})
    required=['AGENTS.md','SKILL.md','PROJECT_STATE.md','HANDOFF.md']
    checks.append({'check':'project files','ok':all((project/x).exists() for x in required),'missing':[x for x in required if not (project/x).exists()]})
    print(json.dumps(checks,indent=2)); return 0 if all(x['ok'] for x in checks) else 1

def handoff(project, agent, summary):
    now=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    state=project/'PROJECT_STATE.md'; hand=project/'HANDOFF.md'
    if not state.exists(): raise SystemExit('PROJECT_STATE.md missing; initialize project first')
    old=hand.read_text() if hand.exists() else '# Agent Handoff\n'
    block=f"\n## Latest handoff — {now}\n\n- Last agent: {agent}\n- Summary: {summary}\n- Git HEAD: {git_head(project)}\n- Working tree: {git_status(project)}\n- Build/test claims: only record commands actually run; see PROJECT_STATE.md.\n\n### Next agent checklist\n- Read AGENTS.md and SKILL.md.\n- Read PROJECT_STATE.md, then this file.\n- Inspect `git status` and recent commits before editing.\n- Run `gbc-agent doctor`, build and tests as appropriate.\n- Preserve documented design decisions unless explicitly approved.\n"
    hand.write_text(old.rstrip()+ '\n'+block)
    print(f'Updated {hand}')

def git_head(p):
    r=run(['git','rev-parse','--short','HEAD'],p,False); return r.stdout.strip() if r.returncode==0 else 'not a git repository'
def git_status(p):
    r=run(['git','status','--short'],p,False); return 'clean' if r.returncode==0 and not r.stdout.strip() else (r.stdout.strip() or 'not a git repository')
def checkpoint(p, message):
    if not (p/'.git').exists(): raise SystemExit('No Git repository. Run git init first.')
    run(['git','add','-A'],p)
    r=run(['git','diff','--cached','--quiet'],p,False)
    if r.returncode==0: print('No changes to checkpoint.'); return
    r=run(['git','commit','-m',message],p,False)
    if r.returncode: print(r.stderr,file=sys.stderr); raise SystemExit(r.returncode)
    print(r.stdout)

def main():
    ap=argparse.ArgumentParser(prog='gbc-agent',description='Cross-agent GBC project workflow')
    sub=ap.add_subparsers(dest='cmd',required=True)
    x=sub.add_parser('init'); x.add_argument('name'); x.add_argument('--destination',default='.')
    for cmd in ('doctor','resume'):
        x=sub.add_parser(cmd); x.add_argument('--project',default='.')
    x=sub.add_parser('handoff'); x.add_argument('--project',default='.'); x.add_argument('--agent',required=True); x.add_argument('--summary',required=True)
    x=sub.add_parser('checkpoint'); x.add_argument('--project',default='.'); x.add_argument('-m','--message',default='chore: checkpoint before agent handoff')
    a=ap.parse_args()
    if a.cmd=='init': init_project(a.name,a.destination); return
    p=pathlib.Path(a.project).expanduser().resolve()
    if a.cmd=='doctor': return doctor(p)
    if a.cmd=='handoff': handoff(p,a.agent,a.summary); return
    if a.cmd=='checkpoint': checkpoint(p,a.message); return
    if a.cmd=='resume':
        for f in ('AGENTS.md','SKILL.md','PROJECT_STATE.md','HANDOFF.md'):
            q=p/f; print(f'\n===== {f} =====\n'+(q.read_text() if q.exists() else '[MISSING]'))
        print('\n===== GIT =====\nHEAD:',git_head(p),'\nSTATUS:\n',git_status(p))
if __name__=='__main__': main()
